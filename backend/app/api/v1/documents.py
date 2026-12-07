import json
from datetime import datetime
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from ...core.deps import get_current_user_optional, require_admin, require_super_admin
from ...core.security import decode_token, password_stamp_matches, sign_content_token, verify_content_token
from ...db import get_db
from ...models import (
    STATUS_ARCHIVED, STATUS_DRAFT, STATUS_PUBLISHED, STATUS_TRASHED,
    Document, DocumentVersion, Tag, User,
)
from ...services.audit import record_audit
from ...services.docx import extract_pdf_text, extract_text
from ...services.onlyoffice_convert import content_url, convert_file
from ...storage.backend import storage

router = APIRouter(prefix="/documents", tags=["documents"])

# 支持 Word(.docx) 与 PDF：docx 作在线编辑源文件，PDF 作只读查看/发布。
ALLOWED_EXT = {"pdf", "docx"}


def _extract_summary(raw: bytes, ext: str) -> str:
    """按扩展名校验文件头并返回摘要文本（前 200 字）。"""
    if ext == "pdf":
        if not raw[:5].startswith(b"%PDF-"):
            raise HTTPException(400, "不是有效的 PDF 文件")
        return extract_pdf_text(raw)[:200]
    if not raw[:2].startswith(b"PK"):
        raise HTTPException(400, "不是有效的 Word 文件")
    return extract_text(raw)[:200]


def _parse_tag_ids(raw: str | None) -> list[int]:
    """解析标签 ID：兼容 JSON 数组（存储）与逗号分隔字符串（表单）。"""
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
    return [int(p) for p in s.split(",") if p.strip().isdigit()]


def _valid_tag_ids(db: Session, tag_ids) -> list[int]:
    """校验标签 ID，仅保留数据库中真实存在的 Tag。"""
    if isinstance(tag_ids, str):
        wanted = _parse_tag_ids(tag_ids)
    else:
        wanted = [int(x) for x in (tag_ids or []) if isinstance(x, int) or str(x).isdigit()]
    if not wanted:
        return []
    return [t.id for t in db.execute(select(Tag).where(Tag.id.in_(wanted))).scalars().all()]


def _doc_out(d: Document) -> dict:
    return {
        "id": d.id, "title": d.title, "ext": d.ext, "current_version": d.current_version,
        "published_version_no": d.published_version_no, "status": d.status, "size": d.size,
        "summary": d.summary, "folder_id": d.folder_id, "tag_ids": _parse_tag_ids(d.tag_ids),
        "created_at": d.created_at.isoformat(), "updated_at": d.updated_at.isoformat(),
        "owner_name": d.owner.display_name if d.owner else "",
    }


def _ver_out(v: DocumentVersion) -> dict:
    return {
        "id": v.id, "version_no": v.version_no, "file_size": v.file_size,
        "created_at": v.created_at.isoformat(),
        "operator_name": v.operator.display_name if v.operator else "",
    }


def _allocate_version(db: Session, doc: Document) -> int:
    """原子分配下一个版本号，避免并发回滚/回调产生重复版本。"""
    db.refresh(doc, with_for_update=True)
    return doc.current_version + 1


@router.get("")
def list_documents(
    q: str = "", ext: str = "", folder_id: int | None = None, status: str = "",
    tag_id: int | None = None,
    user: User | None = Depends(get_current_user_optional),
    db: Session = Depends(get_db),
):
    admin = user is not None and user.role in ("admin", "super_admin")
    stmt = select(Document)
    if admin:
        stmt = stmt.where(Document.status != STATUS_TRASHED)
    else:
        stmt = stmt.where(Document.status == STATUS_PUBLISHED)
    if ext:
        stmt = stmt.where(Document.ext == ext)
    if folder_id:
        stmt = stmt.where(Document.folder_id == folder_id)
    if status and admin:
        stmt = stmt.where(Document.status == status)
    stmt = stmt.order_by(Document.updated_at.desc())
    rows = db.execute(stmt).scalars().all()
    if tag_id:
        rows = [r for r in rows if tag_id in _parse_tag_ids(r.tag_ids)]
    if q:
        ql = q.lower()
        rows = [r for r in rows if ql in r.title.lower() or ql in (r.summary or "").lower()]
    return [_doc_out(r) for r in rows]


@router.get("/tags")
def list_document_tags(user: User | None = Depends(get_current_user_optional), db: Session = Depends(get_db)):
    """聚合可见文档使用的标签，供用户端分类导航（标签与图片共用 Tag 池）。"""
    admin = user is not None and user.role in ("admin", "super_admin")
    stmt = select(Document)
    if admin:
        stmt = stmt.where(Document.status != STATUS_TRASHED)
    else:
        stmt = stmt.where(Document.status == STATUS_PUBLISHED)
    rows = db.execute(stmt).scalars().all()
    counter: dict[int, int] = {}
    for r in rows:
        for tid in _parse_tag_ids(r.tag_ids):
            counter[tid] = counter.get(tid, 0) + 1
    if not counter:
        return []
    tag_rows = db.execute(select(Tag).where(Tag.id.in_(list(counter.keys())))).scalars().all()
    by_id = {t.id: t for t in tag_rows}
    return [{"id": tid, "name": by_id[tid].name, "color": by_id[tid].color, "count": counter[tid]}
            for tid in sorted(counter, key=lambda x: -counter[x]) if tid in by_id]


@router.get("/trash")
def list_trash(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    rows = db.execute(select(Document).where(Document.status == STATUS_TRASHED)
                      .order_by(Document.updated_at.desc())).scalars().all()
    return [_doc_out(r) for r in rows]


@router.get("/folders")
def list_folders(user: User | None = Depends(get_current_user_optional), db: Session = Depends(get_db)):
    from ...models import Folder
    rows = db.execute(select(Folder).order_by(Folder.sort_order, Folder.id)).scalars().all()
    return [{"id": f.id, "name": f.name, "sort_order": f.sort_order} for f in rows]


@router.post("/folders")
def create_folder(body: dict, admin: User = Depends(require_admin),
                  db: Session = Depends(get_db), request: Request = None):
    from ...models import Folder
    name = (body.get("name") or "").strip()
    if not name:
        raise HTTPException(400, "分类名称不能为空")
    f = Folder(name=name, sort_order=0)
    db.add(f)
    db.flush()
    record_audit(db, admin, "create", "folder", f.id, name, ip=request.client.host if request else "")
    db.commit()
    return {"id": f.id, "name": f.name, "sort_order": f.sort_order}


@router.post("")
def upload_document(
    file: UploadFile = File(...),
    folder_id: int | None = Form(default=None),
    tag_ids: str = Form(default=""),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
    request: Request = None,
):
    filename = file.filename or "未命名"
    if "." in filename:
        name, ext = filename.rsplit(".", 1)
    else:
        name, ext = filename, "pdf"
    ext = ext.lower()
    if ext not in ALLOWED_EXT:
        raise HTTPException(400, "仅支持 Word(.docx) 或 PDF 格式")
    raw = file.file.read()
    if len(raw) > 100 * 1024 * 1024:
        raise HTTPException(400, "文件超过 100MB 上限")
    summary = _extract_summary(raw, ext)

    if folder_id is not None:
        from ...models import Folder
        if db.get(Folder, folder_id) is None:
            raise HTTPException(400, "指定的分类不存在")

    doc = Document(
        title=name, ext=ext, folder_id=folder_id, current_version=1,
        status=STATUS_DRAFT, size=len(raw), owner_id=admin.id, summary="",
        tag_ids=json.dumps(_valid_tag_ids(db, tag_ids)),
    )
    db.add(doc)
    db.flush()

    storage.save(f"documents/{doc.id}/original.{ext}", raw)
    storage.save(f"documents/{doc.id}/versions/v1.{ext}", raw)
    db.add(DocumentVersion(document_id=doc.id, version_no=1,
                          file_path=f"documents/{doc.id}/versions/v1.{ext}",
                          file_size=len(raw), operator_id=admin.id))

    doc.summary = summary

    record_audit(db, admin, "upload", "document", doc.id, f"{name}.{ext}",
                 detail={"size": len(raw)}, ip=request.client.host if request else "")
    db.commit()
    return _doc_out(doc)


@router.post("/{doc_id}/replace")
def replace_document(
    doc_id: int,
    file: UploadFile = File(...),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
    request: Request = None,
):
    """替换文档内容：上传新文件生成新版本，标题/分类保持不变。"""
    doc = db.get(Document, doc_id)
    if doc is None or doc.status == STATUS_TRASHED:
        raise HTTPException(404, "文档不存在")
    filename = file.filename or "未命名"
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else "pdf"
    if ext not in ALLOWED_EXT:
        raise HTTPException(400, "仅支持 Word(.docx) 或 PDF 格式")
    raw = file.file.read()
    if len(raw) > 100 * 1024 * 1024:
        raise HTTPException(400, "文件超过 100MB 上限")
    summary = _extract_summary(raw, ext)

    new_no = _allocate_version(db, doc)
    storage.save(f"documents/{doc_id}/versions/v{new_no}.{ext}", raw)
    db.add(DocumentVersion(document_id=doc_id, version_no=new_no,
                          file_path=f"documents/{doc_id}/versions/v{new_no}.{ext}",
                          file_size=len(raw), operator_id=admin.id))
    doc.ext = ext
    doc.current_version = new_no
    doc.size = len(raw)
    doc.summary = summary
    # 已发布文档替换后自动发布新版本，保持用户端看到最新内容。
    if doc.status == STATUS_PUBLISHED:
        doc.published_version_no = new_no
    doc.updated_at = datetime.now()
    record_audit(db, admin, "replace", "document", doc_id, f"{doc.title}.{doc.ext}",
                 detail={"version": new_no}, ip=request.client.host if request else "")
    db.commit()
    return _doc_out(doc)


@router.get("/{doc_id}/versions")
def list_versions(doc_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    doc = db.get(Document, doc_id)
    if doc is None:
        raise HTTPException(404, "文档不存在")
    rows = db.execute(
        select(DocumentVersion).where(DocumentVersion.document_id == doc_id)
        .order_by(DocumentVersion.version_no.desc())
    ).scalars().all()
    return [_ver_out(v) for v in rows]


@router.get("/{doc_id}/download")
def download_document(
    doc_id: int,
    version: int | None = None,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
    request: Request = None,
):
    doc = db.get(Document, doc_id)
    if doc is None or doc.status == STATUS_TRASHED:
        raise HTTPException(404, "文档不存在")
    if version is None:
        version = doc.current_version
    v = db.execute(
        select(DocumentVersion).where(
            DocumentVersion.document_id == doc_id, DocumentVersion.version_no == version
        )
    ).scalar_one_or_none()
    if v is None:
        raise HTTPException(404, "版本不存在")
    record_audit(db, admin, "download", "document", doc_id, f"{doc.title}.{doc.ext}",
                 detail={"version": version}, ip=request.client.host if request else "")
    data = storage.read(v.file_path)
    fext = v.file_path.rsplit(".", 1)[-1] if "." in v.file_path else "docx"
    fname = f"{doc.title}-v{version}.{fext}"
    mime = "application/pdf" if fext == "pdf" else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    return Response(content=data, media_type=mime,
                    headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(fname)}"})


@router.get("/{doc_id}/preview")
def preview_document(doc_id: int, user: User | None = Depends(get_current_user_optional),
                     db: Session = Depends(get_db)):
    """公开只读预览：返回提取后的纯文本。管理员可预览任意非回收站版本。"""
    doc = db.get(Document, doc_id)
    if doc is None:
        raise HTTPException(404, "文档不存在")
    admin = user is not None and user.role in ("admin", "super_admin")
    if not admin and doc.status != STATUS_PUBLISHED:
        raise HTTPException(404, "文档不存在或未发布")
    # 普通用户只能看已发布版本；管理员默认预览当前工作版本。
    version = doc.current_version if admin else (doc.published_version_no or doc.current_version)
    # 查看格式优先 pdf 快照（编辑后自动生成的只读成品），无快照则用源格式
    view_ext = "pdf" if storage.exists(f"documents/{doc.id}/versions/v{version}.pdf") else doc.ext
    return {"id": doc.id, "title": doc.title, "ext": view_ext, "status": doc.status,
            "summary": doc.summary, "version": version,
            "updated_at": doc.updated_at.isoformat()}


@router.get("/{doc_id}/file")
def get_document_file(doc_id: int, token: str = "",
                      user: User | None = Depends(get_current_user_optional),
                      db: Session = Depends(get_db)):
    """公开只读文件流：返回已发布（或管理员当前）版本的原始文件，支持 Range 流式在线预览。

    iframe 直连不带 Authorization header，管理员通过 ?token= 传入登录令牌以识别身份。
    """
    doc = db.get(Document, doc_id)
    if doc is None:
        raise HTTPException(404, "文档不存在")
    if user is None and token:
        try:
            payload = decode_token(token)
            u = db.get(User, int(payload["sub"]))
            if u is not None and u.status == "active" and password_stamp_matches(payload, u.password_hash):
                user = u
        except Exception:
            pass
    admin = user is not None and user.role in ("admin", "super_admin")
    if not admin and doc.status != STATUS_PUBLISHED:
        raise HTTPException(404, "文档不存在或未发布")
    version = doc.current_version if admin else (doc.published_version_no or doc.current_version)
    v = db.execute(
        select(DocumentVersion).where(
            DocumentVersion.document_id == doc_id, DocumentVersion.version_no == version
        )
    ).scalar_one_or_none()
    if v is None:
        raise HTTPException(404, "文件不存在")
    # 查看优先 pdf 快照（编辑后自动生成的只读成品），无快照则回退到版本记录的源文件
    pdf_path = f"documents/{doc_id}/versions/v{version}.pdf"
    if storage.exists(pdf_path):
        try:
            path = storage.abspath(pdf_path)
        except FileNotFoundError:
            raise HTTPException(404, "文件不存在")
        return FileResponse(path, media_type="application/pdf", filename=f"{doc.title}.pdf",
                            content_disposition_type="inline")
    fext = v.file_path.rsplit(".", 1)[-1] if "." in v.file_path else "docx"
    mime = ("application/pdf" if fext == "pdf"
            else "application/vnd.openxmlformats-officedocument.wordprocessingml.document")
    try:
        path = storage.abspath(v.file_path)
    except FileNotFoundError:
        raise HTTPException(404, "文件不存在")
    return FileResponse(path, media_type=mime, filename=f"{doc.title}.{fext}",
                        content_disposition_type="inline")


@router.get("/{doc_id}/content")
def get_content(doc_id: int, token: str = "", version: int | None = None,
                db: Session = Depends(get_db)):
    """OnlyOffice 服务器拉取文件（短期 token，无需登录）。"""
    try:
        payload = verify_content_token(token)
    except Exception:
        raise HTTPException(403, "无效的访问令牌")
    if payload.get("doc_id") != doc_id:
        raise HTTPException(403, "令牌与文档不匹配")
    token_version = int(payload.get("version", 1))
    if version is not None and version != token_version:
        raise HTTPException(403, "版本与令牌不匹配")
    v = token_version
    doc = db.get(Document, doc_id)
    if doc is None or doc.status == STATUS_TRASHED:
        raise HTTPException(404, "文档不存在")
    if payload.get("access") == "published" and doc.status != STATUS_PUBLISHED:
        raise HTTPException(404, "文档不存在或未发布")
    # 指定格式时精确返回（编辑要 docx、转换源要指定格式）
    fmt = payload.get("fmt") or ""
    if fmt:
        if fmt not in ("docx", "pdf"):
            raise HTTPException(403, "不支持的格式")
        path = f"documents/{doc_id}/versions/v{v}.{fmt}"
        if not storage.exists(path):
            raise HTTPException(404, "文件不存在")
        mime = ("application/pdf" if fmt == "pdf"
                else "application/vnd.openxmlformats-officedocument.wordprocessingml.document")
        return Response(content=storage.read(path), media_type=mime)
    for ext in ("docx", "pdf"):
        path = f"documents/{doc_id}/versions/v{v}.{ext}"
        if storage.exists(path):
            mime = "application/pdf" if ext == "pdf" else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            return Response(content=storage.read(path), media_type=mime)
    raise HTTPException(404, "文件不存在")


@router.post("/{doc_id}/prepare-edit")
def prepare_edit(doc_id: int, admin: User = Depends(require_admin),
                 db: Session = Depends(get_db), request: Request = None):
    """确保文档存在可编辑的 docx 源：PDF 文档在此自动转为 docx（与 PDF 快照同版本并存）。

    转换依赖 OnlyOffice 服务在线；失败时返回 400，前端据此提示。
    """
    doc = db.get(Document, doc_id)
    if doc is None or doc.status == STATUS_TRASHED:
        raise HTTPException(404, "文档不存在")
    v = doc.current_version
    docx_path = f"documents/{doc_id}/versions/v{v}.docx"
    if storage.exists(docx_path):
        return {"ok": True, "editable": True, "ext": "docx", "version": v}
    pdf_path = f"documents/{doc_id}/versions/v{v}.pdf"
    if not storage.exists(pdf_path):
        raise HTTPException(400, "无可编辑的源文件")
    try:
        src_url = content_url(doc_id, v, "pdf")
        docx_bytes = convert_file(src_url, "pdf", "docx", f"{doc.title}.pdf")
    except Exception as e:
        raise HTTPException(400, f"转为可编辑格式失败，请确认 OnlyOffice 服务可用：{e}")
    storage.save(docx_path, docx_bytes)
    record_audit(db, admin, "edit", "document", doc_id, f"{doc.title}.{doc.ext}",
                 detail={"type": "convert_to_docx", "version": v},
                 ip=request.client.host if request else "")
    db.commit()
    return {"ok": True, "editable": True, "ext": "docx", "version": v}


@router.post("/{doc_id}/versions/{version_no}/rollback")
def rollback(doc_id: int, version_no: int, admin: User = Depends(require_admin),
             db: Session = Depends(get_db), request: Request = None):
    doc = db.get(Document, doc_id)
    if doc is None:
        raise HTTPException(404, "文档不存在")
    src = db.execute(
        select(DocumentVersion).where(
            DocumentVersion.document_id == doc_id, DocumentVersion.version_no == version_no
        )
    ).scalar_one_or_none()
    if src is None:
        raise HTTPException(404, "版本不存在")
    data = storage.read(src.file_path)
    fext = src.file_path.rsplit(".", 1)[-1] if "." in src.file_path else "docx"

    new_no = _allocate_version(db, doc)
    storage.save(f"documents/{doc_id}/versions/v{new_no}.{fext}", data)
    db.add(DocumentVersion(document_id=doc_id, version_no=new_no,
                          file_path=f"documents/{doc_id}/versions/v{new_no}.{fext}",
                          file_size=len(data), operator_id=admin.id))
    doc.current_version = new_no
    doc.updated_at = datetime.now()
    record_audit(db, admin, "rollback", "document", doc_id, f"{doc.title}.{doc.ext}",
                 detail={"from_version": version_no, "to_version": new_no},
                 ip=request.client.host if request else "")
    db.commit()
    return {"message": "已回滚（生成新版本）", "current_version": new_no}


@router.patch("/{doc_id}")
def update_document(doc_id: int, body: dict, admin: User = Depends(require_admin),
                    db: Session = Depends(get_db), request: Request = None):
    doc = db.get(Document, doc_id)
    if doc is None:
        raise HTTPException(404, "文档不存在")
    if "title" in body and body["title"].strip():
        doc.title = body["title"].strip()
    if "folder_id" in body:
        from ...models import Folder
        if body["folder_id"] is not None and db.get(Folder, body["folder_id"]) is None:
            raise HTTPException(400, "指定的分类不存在")
        doc.folder_id = body["folder_id"]
    if "summary" in body:
        doc.summary = (body["summary"] or "")[:500]
    if "tag_ids" in body:
        doc.tag_ids = json.dumps(_valid_tag_ids(db, body["tag_ids"]))
    doc.updated_at = datetime.now()
    record_audit(db, admin, "edit", "document", doc_id, f"{doc.title}.{doc.ext}",
                 detail={"type": "meta"}, ip=request.client.host if request else "")
    db.commit()
    return _doc_out(doc)


def _transition(doc: Document, action: str, admin: User, db: Session, request: Request) -> dict:
    if action == "publish":
        if doc.current_version < 1:
            raise HTTPException(400, "无可发布版本")
        doc.published_version_no = doc.current_version
        doc.status = STATUS_PUBLISHED
    elif action == "withdraw":
        doc.status = STATUS_DRAFT
    elif action == "archive":
        doc.status = STATUS_ARCHIVED
    elif action == "trash":
        doc.status = STATUS_TRASHED
    elif action == "restore":
        doc.status = STATUS_DRAFT
    else:
        raise HTTPException(400, "未知操作")
    doc.updated_at = datetime.now()
    record_audit(db, admin, action, "document", doc.id, f"{doc.title}.{doc.ext}",
                 ip=request.client.host if request else "")
    db.commit()
    return _doc_out(doc)


@router.post("/{doc_id}/publish")
def publish_document(doc_id: int, admin: User = Depends(require_admin),
                     db: Session = Depends(get_db), request: Request = None):
    doc = db.get(Document, doc_id)
    if doc is None:
        raise HTTPException(404, "文档不存在")
    return _transition(doc, "publish", admin, db, request)


@router.post("/{doc_id}/withdraw")
def withdraw_document(doc_id: int, admin: User = Depends(require_admin),
                      db: Session = Depends(get_db), request: Request = None):
    doc = db.get(Document, doc_id)
    if doc is None:
        raise HTTPException(404, "文档不存在")
    return _transition(doc, "withdraw", admin, db, request)


@router.post("/{doc_id}/archive")
def archive_document(doc_id: int, admin: User = Depends(require_admin),
                     db: Session = Depends(get_db), request: Request = None):
    doc = db.get(Document, doc_id)
    if doc is None:
        raise HTTPException(404, "文档不存在")
    return _transition(doc, "archive", admin, db, request)


@router.delete("/{doc_id}")
def trash_document(doc_id: int, admin: User = Depends(require_admin),
                   db: Session = Depends(get_db), request: Request = None):
    doc = db.get(Document, doc_id)
    if doc is None:
        raise HTTPException(404, "文档不存在")
    return _transition(doc, "trash", admin, db, request)


@router.post("/{doc_id}/restore")
def restore_document(doc_id: int, admin: User = Depends(require_admin),
                     db: Session = Depends(get_db), request: Request = None):
    doc = db.get(Document, doc_id)
    if doc is None:
        raise HTTPException(404, "文档不存在")
    return _transition(doc, "restore", admin, db, request)


@router.delete("/{doc_id}/permanent")
def permanent_delete(doc_id: int, admin: User = Depends(require_super_admin),
                     db: Session = Depends(get_db), request: Request = None):
    doc = db.get(Document, doc_id)
    if doc is None:
        raise HTTPException(404, "文档不存在")
    if doc.status != STATUS_TRASHED:
        raise HTTPException(400, "仅回收站中的内容可彻底删除")
    name = f"{doc.title}.{doc.ext}"
    record_audit(db, admin, "permanent_delete", "document", doc_id, name,
                 ip=request.client.host if request else "")
    # 收集需要清理的物理文件路径，数据库提交后再删除，失败不阻塞删除结果。
    rel_paths = {f"documents/{doc.id}/original.{doc.ext}"}
    for v in doc.versions:
        rel_paths.add(v.file_path)
    db.delete(doc)
    db.commit()
    for rel in rel_paths:
        try:
            storage.delete(rel)
        except Exception:
            pass
    return {"message": "已彻底删除"}
