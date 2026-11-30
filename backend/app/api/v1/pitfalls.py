import json

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from ...core.deps import get_current_user_optional, require_admin
from ...db import get_db
from ...models import STATUS_ARCHIVED, STATUS_DRAFT, STATUS_PUBLISHED, STATUS_TRASHED, Pitfall, User
from ...services.audit import record_audit

router = APIRouter(prefix="/pitfalls", tags=["pitfalls"])

MAX_TAGS = 10
MAX_TAG_LEN = 20


def _tags(raw: str) -> list[str]:
    """解析 JSON 数组形式的标签字符串，返回去重后的非空标签列表。"""
    try:
        v = json.loads(raw or "[]")
    except Exception:
        return []
    if not isinstance(v, list):
        return []
    out: list[str] = []
    for x in v:
        t = str(x).strip()
        if t and t not in out:
            out.append(t)
    return out


def _clean_tags(raw) -> list[str]:
    """校验并清洗前端传入的标签（支持 JSON 字符串或数组）。"""
    if raw is None:
        return []
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except Exception:
            raw = [raw]
    if not isinstance(raw, list):
        raise HTTPException(400, "标签必须是数组")
    out: list[str] = []
    for x in raw:
        t = str(x).strip()[:MAX_TAG_LEN]
        if t and t not in out:
            out.append(t)
    return out[:MAX_TAGS]


def _pit_out(p: Pitfall) -> dict:
    return {
        "id": p.id, "title": p.title, "content": p.content, "tags": _tags(p.tags),
        "status": p.status, "sort_order": p.sort_order, "is_pinned": p.is_pinned,
        "created_by_name": p.creator.display_name if p.creator else "",
        "created_at": p.created_at.isoformat(), "updated_at": p.updated_at.isoformat(),
    }


def _visible_statuses(admin: bool) -> list[str]:
    return [STATUS_DRAFT, STATUS_PUBLISHED, STATUS_ARCHIVED] if admin else [STATUS_PUBLISHED]


@router.get("")
def list_pitfalls(
    q: str = "", tag: str = "", status: str = "",
    user: User | None = Depends(get_current_user_optional),
    db: Session = Depends(get_db),
):
    admin = user is not None and user.role in ("admin", "super_admin")
    stmt = select(Pitfall).where(Pitfall.status.in_(_visible_statuses(admin)))
    if status and admin:
        stmt = stmt.where(Pitfall.status == status)
    stmt = stmt.order_by(Pitfall.is_pinned.desc(), Pitfall.sort_order, Pitfall.id.desc())
    rows = db.execute(stmt).scalars().all()
    if q:
        ql = q.lower()
        rows = [r for r in rows if ql in r.title.lower() or ql in r.content.lower()]
    if tag:
        rows = [r for r in rows if tag in _tags(r.tags)]
    return [_pit_out(r) for r in rows]


@router.get("/tags")
def list_tags(
    user: User | None = Depends(get_current_user_optional),
    db: Session = Depends(get_db),
):
    """聚合当前可见卡片的所有标签，返回 [{name, count}]，供用户端分类导航。"""
    admin = user is not None and user.role in ("admin", "super_admin")
    stmt = select(Pitfall).where(Pitfall.status.in_(_visible_statuses(admin)))
    rows = db.execute(stmt).scalars().all()
    counter: dict[str, int] = {}
    for r in rows:
        for t in _tags(r.tags):
            counter[t] = counter.get(t, 0) + 1
    return [{"name": k, "count": v} for k, v in sorted(counter.items(), key=lambda x: -x[1])]


@router.get("/trash")
def list_trash(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    rows = db.execute(select(Pitfall).where(Pitfall.status == STATUS_TRASHED).order_by(Pitfall.updated_at.desc())).scalars().all()
    return [_pit_out(r) for r in rows]


@router.get("/{pit_id}")
def get_pitfall(pit_id: int, user: User | None = Depends(get_current_user_optional),
                db: Session = Depends(get_db)):
    p = db.get(Pitfall, pit_id)
    if p is None:
        raise HTTPException(404, "避坑卡片不存在")
    admin = user is not None and user.role in ("admin", "super_admin")
    if not admin and p.status != STATUS_PUBLISHED:
        raise HTTPException(404, "避坑卡片不存在")
    return _pit_out(p)


@router.post("")
def create_pitfall(body: dict, admin: User = Depends(require_admin),
                   db: Session = Depends(get_db), request: Request = None):
    content = (body.get("content") or "").strip()
    if not content:
        raise HTTPException(400, "内容不能为空")
    title = (body.get("title") or "").strip()[:200]
    tags = _clean_tags(body.get("tags"))
    p = Pitfall(
        title=title,
        content=content,
        tags=json.dumps(tags, ensure_ascii=False),
        status=STATUS_DRAFT,
        sort_order=_to_int(body.get("sort_order", 0), "排序值必须为数字"),
        is_pinned=_to_bool(body.get("is_pinned", False)),
        created_by=admin.id,
    )
    db.add(p)
    db.flush()
    record_audit(db, admin, "create", "pitfall", p.id, title or content[:20],
                 ip=request.client.host if request else "")
    db.commit()
    return _pit_out(p)


@router.patch("/{pit_id}")
def update_pitfall(pit_id: int, body: dict, admin: User = Depends(require_admin),
                   db: Session = Depends(get_db), request: Request = None):
    p = db.get(Pitfall, pit_id)
    if p is None:
        raise HTTPException(404, "避坑卡片不存在")
    if "title" in body:
        p.title = (body["title"] or "").strip()[:200]
    if "content" in body:
        content = (body["content"] or "").strip()
        if not content:
            raise HTTPException(400, "内容不能为空")
        p.content = content
    if "tags" in body:
        p.tags = json.dumps(_clean_tags(body["tags"]), ensure_ascii=False)
    if "sort_order" in body:
        p.sort_order = _to_int(body["sort_order"], "排序值必须为数字")
    if "is_pinned" in body:
        p.is_pinned = _to_bool(body["is_pinned"])
    record_audit(db, admin, "edit", "pitfall", p.id, p.title or p.content[:20],
                 ip=request.client.host if request else "")
    db.commit()
    return _pit_out(p)


def _to_int(value, msg: str) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        raise HTTPException(400, msg)


def _to_bool(value) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in ("1", "true", "yes", "on")
    return bool(value)


def _transition(p: Pitfall, action: str, admin: User, db: Session, request: Request) -> dict:
    if action == "publish":
        p.status = STATUS_PUBLISHED
    elif action == "withdraw":
        p.status = STATUS_DRAFT
    elif action == "archive":
        p.status = STATUS_ARCHIVED
    elif action == "trash":
        p.status = STATUS_TRASHED
    elif action == "restore":
        p.status = STATUS_DRAFT
    else:
        raise HTTPException(400, "未知操作")
    record_audit(db, admin, action, "pitfall", p.id, p.title or p.content[:20],
                 ip=request.client.host if request else "")
    db.commit()
    return _pit_out(p)


@router.post("/{pit_id}/publish")
def publish_pitfall(pit_id: int, admin: User = Depends(require_admin),
                    db: Session = Depends(get_db), request: Request = None):
    p = db.get(Pitfall, pit_id)
    if p is None:
        raise HTTPException(404, "避坑卡片不存在")
    return _transition(p, "publish", admin, db, request)


@router.post("/{pit_id}/withdraw")
def withdraw_pitfall(pit_id: int, admin: User = Depends(require_admin),
                     db: Session = Depends(get_db), request: Request = None):
    p = db.get(Pitfall, pit_id)
    if p is None:
        raise HTTPException(404, "避坑卡片不存在")
    return _transition(p, "withdraw", admin, db, request)


@router.delete("/{pit_id}")
def trash_pitfall(pit_id: int, admin: User = Depends(require_admin),
                  db: Session = Depends(get_db), request: Request = None):
    p = db.get(Pitfall, pit_id)
    if p is None:
        raise HTTPException(404, "避坑卡片不存在")
    return _transition(p, "trash", admin, db, request)


@router.post("/{pit_id}/restore")
def restore_pitfall(pit_id: int, admin: User = Depends(require_admin),
                    db: Session = Depends(get_db), request: Request = None):
    p = db.get(Pitfall, pit_id)
    if p is None:
        raise HTTPException(404, "避坑卡片不存在")
    return _transition(p, "restore", admin, db, request)


@router.post("/{pit_id}/archive")
def archive_pitfall(pit_id: int, admin: User = Depends(require_admin),
                    db: Session = Depends(get_db), request: Request = None):
    p = db.get(Pitfall, pit_id)
    if p is None:
        raise HTTPException(404, "避坑卡片不存在")
    return _transition(p, "archive", admin, db, request)


@router.delete("/{pit_id}/permanent")
def permanent_delete(pit_id: int, admin: User = Depends(require_admin),
                     db: Session = Depends(get_db), request: Request = None):
    p = db.get(Pitfall, pit_id)
    if p is None:
        raise HTTPException(404, "避坑卡片不存在")
    if p.status != STATUS_TRASHED:
        raise HTTPException(400, "仅回收站中的内容可彻底删除")
    name = p.title or p.content[:20]
    record_audit(db, admin, "permanent_delete", "pitfall", pit_id, name,
                 ip=request.client.host if request else "")
    db.delete(p)
    db.commit()
    return {"message": "已彻底删除"}
