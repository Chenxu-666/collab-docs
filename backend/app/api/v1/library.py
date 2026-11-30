import json
from datetime import datetime

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from ...core.deps import get_current_user_optional, require_admin
from ...db import get_db
from ...models import (
    STATUS_DRAFT, STATUS_PUBLISHED, STATUS_TRASHED,
    Album, Image, Tag, User,
)
from ...services.audit import record_audit
from ...storage.backend import storage

router = APIRouter(tags=["library"])

# 仅支持常见图片格式，单张 <= 20MB（需求明确 png / jpg / jpeg）。
ALLOWED_IMG = {"jpg", "jpeg", "png"}


def _parse_tag_ids(raw: str) -> list[int]:
    """解析标签 ID：兼容 JSON 数组（存储格式）与逗号分隔字符串（表单格式）。"""
    if not raw:
        return []
    s = raw.strip()
    if s.startswith("["):
        try:
            v = json.loads(s)
            if isinstance(v, list):
                return [int(x) for x in v if isinstance(x, int) or str(x).isdigit()]
        except Exception:
            return []
        return []
    ids = []
    for part in s.split(","):
        part = part.strip()
        if part.isdigit():
            ids.append(int(part))
    return ids


def _tag_out(t: Tag) -> dict:
    return {"id": t.id, "name": t.name, "color": t.color}


def _resolve_tags(db: Session, tag_ids_raw: str) -> list[dict]:
    ids = _parse_tag_ids(tag_ids_raw)
    if not ids:
        return []
    rows = db.execute(select(Tag).where(Tag.id.in_(ids))).scalars().all()
    by_id = {t.id: t for t in rows}
    return [_tag_out(by_id[i]) for i in ids if i in by_id]


def _img_out(i: Image, db: Session) -> dict:
    return {
        "id": i.id, "title": i.title, "album_id": i.album_id, "file_size": i.file_size,
        "description": i.description, "status": i.status,
        "tag_ids": _parse_tag_ids(i.tag_ids), "tags": _resolve_tags(db, i.tag_ids),
        "created_at": i.created_at.isoformat(),
        "uploader_name": i.uploader.display_name if i.uploader else "",
    }


@router.get("/albums")
def list_albums(user: User | None = Depends(get_current_user_optional), db: Session = Depends(get_db)):
    admin = user is not None and user.role in ("admin", "super_admin")
    rows = db.execute(select(Album).order_by(Album.sort_order, Album.id)).scalars().all()
    out = []
    for a in rows:
        # 用户端仅显示含已发布图片的相册
        if not admin:
            has_pub = db.execute(
                select(Image.id).where(Image.album_id == a.id, Image.status == STATUS_PUBLISHED).limit(1)
            ).scalar_one_or_none()
            if has_pub is None:
                continue
        out.append({"id": a.id, "name": a.name, "sort_order": a.sort_order})
    return out


@router.post("/albums")
def create_album(body: dict, admin: User = Depends(require_admin),
                 db: Session = Depends(get_db), request: Request = None):
    name = (body.get("name") or "").strip()
    if not name:
        raise HTTPException(400, "相册名称不能为空")
    a = Album(name=name, sort_order=0)
    db.add(a)
    db.flush()
    record_audit(db, admin, "create", "album", a.id, name, ip=request.client.host if request else "")
    db.commit()
    return {"id": a.id, "name": a.name, "sort_order": a.sort_order}


@router.patch("/albums/{album_id}")
def rename_album(album_id: int, body: dict, admin: User = Depends(require_admin),
                 db: Session = Depends(get_db), request: Request = None):
    a = db.get(Album, album_id)
    if a is None:
        raise HTTPException(404, "相册不存在")
    if (body.get("name") or "").strip():
        a.name = body["name"].strip()
    record_audit(db, admin, "edit", "album", a.id, a.name, ip=request.client.host if request else "")
    db.commit()
    return {"id": a.id, "name": a.name, "sort_order": a.sort_order}


@router.get("/tags")
def list_tags(user: User | None = Depends(get_current_user_optional), db: Session = Depends(get_db)):
    """列出全部自定义标签（公开，供上传时点击选择）。"""
    rows = db.execute(select(Tag).order_by(Tag.id)).scalars().all()
    return [_tag_out(t) for t in rows]


@router.post("/tags")
def create_tag(body: dict, admin: User = Depends(require_admin),
               db: Session = Depends(get_db), request: Request = None):
    name = (body.get("name") or "").strip()
    if not name:
        raise HTTPException(400, "标签名称不能为空")
    if len(name) > 50:
        raise HTTPException(400, "标签名称不超过 50 字")
    exists = db.execute(select(Tag).where(Tag.name == name)).scalar_one_or_none()
    if exists:
        raise HTTPException(409, "该标签已存在")
    t = Tag(name=name, color=(body.get("color") or "#3b82f6")[:20])
    db.add(t)
    db.flush()
    record_audit(db, admin, "create", "tag", t.id, name, ip=request.client.host if request else "")
    db.commit()
    return _tag_out(t)


@router.delete("/tags/{tag_id}")
def delete_tag(tag_id: int, admin: User = Depends(require_admin),
               db: Session = Depends(get_db), request: Request = None):
    t = db.get(Tag, tag_id)
    if t is None:
        raise HTTPException(404, "标签不存在")
    name = t.name
    record_audit(db, admin, "delete", "tag", tag_id, name, ip=request.client.host if request else "")
    db.delete(t)
    db.commit()
    return {"message": "已删除"}


@router.get("/images")
def list_images(album_id: int | None = None, status: str = "", tag_id: int | None = None,
                user: User | None = Depends(get_current_user_optional),
                db: Session = Depends(get_db)):
    admin = user is not None and user.role in ("admin", "super_admin")
    stmt = select(Image)
    if admin:
        stmt = stmt.where(Image.status != STATUS_TRASHED)
    else:
        stmt = stmt.where(Image.status == STATUS_PUBLISHED)
    if album_id:
        stmt = stmt.where(Image.album_id == album_id)
    if status and admin:
        stmt = stmt.where(Image.status == status)
    stmt = stmt.order_by(Image.sort_order, Image.created_at.desc())
    images = db.execute(stmt).scalars().all()
    if tag_id:
        images = [i for i in images if tag_id in _parse_tag_ids(i.tag_ids)]
    return [_img_out(i, db) for i in images]


@router.get("/images/trash")
def list_trash(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    rows = db.execute(select(Image).where(Image.status == STATUS_TRASHED)
                      .order_by(Image.updated_at.desc())).scalars().all()
    return [_img_out(i, db) for i in rows]


@router.post("/images")
async def upload_images(
    files: list[UploadFile] = File(...),
    album_id: int | None = Form(default=None),
    tag_ids: str = Form(default=""),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
    request: Request = None,
):
    created = []
    failed = []
    if album_id is not None and db.get(Album, album_id) is None:
        failed.append({"name": "", "reason": "指定的相册不存在"})
        return {"created": created, "failed": failed}
    # 校验并过滤有效标签 ID
    valid_tag_ids = []
    wanted = _parse_tag_ids(tag_ids)
    if wanted:
        valid_tag_ids = [t.id for t in db.execute(select(Tag).where(Tag.id.in_(wanted))).scalars().all()]
    for f in files:
        fn = f.filename or "未命名"
        title = fn.rsplit(".", 1)[0] if "." in fn else fn
        ext = fn.rsplit(".", 1)[-1].lower() if "." in fn else "png"
        if ext not in ALLOWED_IMG:
            failed.append({"name": fn, "reason": "仅支持 png / jpg / jpeg"})
            continue
        raw = await f.read()
        if len(raw) > 20 * 1024 * 1024:
            failed.append({"name": fn, "reason": "超过 20MB"})
            continue
        img = Image(title=title, album_id=album_id, file_path="", thumb_path="",
                    tag_ids=json.dumps(valid_tag_ids), file_size=len(raw),
                    uploaded_by=admin.id, status=STATUS_DRAFT)
        db.add(img)
        db.flush()
        storage.save(f"images/{img.id}/original.{ext}", raw)
        thumb_rel = storage.make_thumb(f"images/{img.id}/original.{ext}", f"images/{img.id}/thumb.webp")
        img.file_path = f"images/{img.id}/original.{ext}"
        img.thumb_path = thumb_rel
        record_audit(db, admin, "upload", "image", img.id, title,
                     ip=request.client.host if request else "")
        created.append(_img_out(img, db))
    db.commit()
    return {"created": created, "failed": failed}


@router.get("/images/{img_id}/thumb")
def get_thumb(img_id: int, user: User | None = Depends(get_current_user_optional),
              db: Session = Depends(get_db)):
    img = db.get(Image, img_id)
    if img is None:
        raise HTTPException(404, "图片不存在")
    admin = user is not None and user.role in ("admin", "super_admin")
    if not admin and img.status != STATUS_PUBLISHED:
        raise HTTPException(404, "图片不存在")
    rel = img.thumb_path or img.file_path
    data = storage.read(rel)
    ext = rel.rsplit(".", 1)[-1].lower()
    mime = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg",
            "webp": "image/webp"}.get(ext, "image/webp")
    return Response(content=data, media_type=mime)


@router.get("/images/{img_id}/file")
def get_file(img_id: int, user: User | None = Depends(get_current_user_optional),
             db: Session = Depends(get_db)):
    img = db.get(Image, img_id)
    if img is None:
        raise HTTPException(404, "图片不存在")
    admin = user is not None and user.role in ("admin", "super_admin")
    if not admin and img.status != STATUS_PUBLISHED:
        raise HTTPException(404, "图片不存在")
    data = storage.read(img.file_path)
    ext = img.file_path.rsplit(".", 1)[-1].lower()
    mime = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg",
            "webp": "image/webp"}.get(ext, "image/png")
    return Response(content=data, media_type=mime)


@router.patch("/images/{img_id}")
def update_image(img_id: int, body: dict, admin: User = Depends(require_admin),
                 db: Session = Depends(get_db), request: Request = None):
    img = db.get(Image, img_id)
    if img is None:
        raise HTTPException(404, "图片不存在")
    if "title" in body and body["title"].strip():
        img.title = body["title"].strip()
    if "description" in body:
        img.description = (body["description"] or "")[:500]
    if "album_id" in body:
        if body["album_id"] is not None and db.get(Album, body["album_id"]) is None:
            raise HTTPException(400, "指定的相册不存在")
        img.album_id = body["album_id"]
    if "tag_ids" in body:
        wanted = [int(x) for x in body["tag_ids"] if isinstance(x, int) or str(x).isdigit()]
        valid = [t.id for t in db.execute(select(Tag).where(Tag.id.in_(wanted))).scalars().all()] if wanted else []
        img.tag_ids = json.dumps(valid)
    if "sort_order" in body:
        img.sort_order = int(body["sort_order"])
    img.updated_at = datetime.now()
    record_audit(db, admin, "edit", "image", img_id, img.title,
                 ip=request.client.host if request else "")
    db.commit()
    return _img_out(img, db)


def _transition(img: Image, action: str, admin: User, db: Session, request: Request) -> dict:
    if action == "publish":
        img.status = STATUS_PUBLISHED
    elif action == "withdraw":
        img.status = STATUS_DRAFT
    elif action == "trash":
        img.status = STATUS_TRASHED
    elif action == "restore":
        img.status = STATUS_DRAFT
    else:
        raise HTTPException(400, "未知操作")
    img.updated_at = datetime.now()
    record_audit(db, admin, action, "image", img.id, img.title,
                 ip=request.client.host if request else "")
    db.commit()
    return _img_out(img, db)


@router.post("/images/{img_id}/publish")
def publish_image(img_id: int, admin: User = Depends(require_admin),
                  db: Session = Depends(get_db), request: Request = None):
    img = db.get(Image, img_id)
    if img is None:
        raise HTTPException(404, "图片不存在")
    return _transition(img, "publish", admin, db, request)


@router.post("/images/{img_id}/withdraw")
def withdraw_image(img_id: int, admin: User = Depends(require_admin),
                   db: Session = Depends(get_db), request: Request = None):
    img = db.get(Image, img_id)
    if img is None:
        raise HTTPException(404, "图片不存在")
    return _transition(img, "withdraw", admin, db, request)


@router.delete("/images/{img_id}")
def trash_image(img_id: int, admin: User = Depends(require_admin),
                db: Session = Depends(get_db), request: Request = None):
    img = db.get(Image, img_id)
    if img is None:
        raise HTTPException(404, "图片不存在")
    return _transition(img, "trash", admin, db, request)


@router.post("/images/{img_id}/restore")
def restore_image(img_id: int, admin: User = Depends(require_admin),
                  db: Session = Depends(get_db), request: Request = None):
    img = db.get(Image, img_id)
    if img is None:
        raise HTTPException(404, "图片不存在")
    return _transition(img, "restore", admin, db, request)


@router.delete("/images/{img_id}/permanent")
def permanent_delete(img_id: int, admin: User = Depends(require_admin),
                     db: Session = Depends(get_db), request: Request = None):
    img = db.get(Image, img_id)
    if img is None:
        raise HTTPException(404, "图片不存在")
    if img.status != STATUS_TRASHED:
        raise HTTPException(400, "仅回收站中的内容可彻底删除")
    name = img.title
    record_audit(db, admin, "permanent_delete", "image", img_id, name,
                 ip=request.client.host if request else "")
    rel_paths = {img.file_path, img.thumb_path}
    db.delete(img)
    db.commit()
    for rel in rel_paths:
        if rel:
            try:
                storage.delete(rel)
            except Exception:
                pass
    return {"message": "已彻底删除"}
