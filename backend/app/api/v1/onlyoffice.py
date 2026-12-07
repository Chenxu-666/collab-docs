"""OnlyOffice 在线编辑接口：编辑器配置、保存回调、源文件拉取。"""
from datetime import datetime

from fastapi import APIRouter, Body, Depends, HTTPException
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from ...core.config import INTERNAL_API_URL
from ...core.deps import require_admin
from ...core.security import sign_oo_token, verify_oo_token
from ...db import get_db
from ...models import STATUS_TRASHED, Document, DocumentVersion, User
from ...services.onlyoffice import convert_docx_to_pdf, download
from ...storage.backend import storage

router = APIRouter(prefix="/onlyoffice", tags=["onlyoffice"])


@router.get("/documents/{doc_id}/editor-config")
def editor_config(doc_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    """生成 OnlyOffice 编辑器配置（管理员在线编辑 docx）。"""
    doc = db.get(Document, doc_id)
    if doc is None or doc.status == STATUS_TRASHED:
        raise HTTPException(404, "文档不存在")
    if doc.ext != "docx":
        raise HTTPException(400, "仅 Word(docx) 文档支持在线编辑")

    version = doc.current_version
    content_token = sign_oo_token(doc_id, version, "content")
    callback_token = sign_oo_token(doc_id, version, "callback")
    content_url = f"{INTERNAL_API_URL}/api/v1/onlyoffice/documents/{doc_id}/content?token={content_token}"
    callback_url = f"{INTERNAL_API_URL}/api/v1/onlyoffice/callback?token={callback_token}"

    return {
        "document": {
            "fileType": "docx",
            "key": f"{doc_id}-v{version}",
            "title": f"{doc.title}.docx",
            "url": content_url,
        },
        "documentType": "word",
        "editorConfig": {
            "callbackUrl": callback_url,
            "mode": "edit",
            "lang": "zh-CN",
            "user": {"id": str(admin.id), "name": admin.display_name or admin.username},
        },
        "width": "100%",
        "height": "100%",
    }


@router.get("/documents/{doc_id}/content")
def get_content(doc_id: int, token: str = "", db: Session = Depends(get_db)):
    """OnlyOffice 服务器拉取源文件（无登录态，靠短期 token 校验）。"""
    try:
        payload = verify_oo_token(token)
    except Exception:
        raise HTTPException(403, "无效的访问令牌")
    if payload.get("doc_id") != doc_id or payload.get("purpose") != "content":
        raise HTTPException(403, "令牌与文档不匹配")

    doc = db.get(Document, doc_id)
    if doc is None or doc.status == STATUS_TRASHED:
        raise HTTPException(404, "文档不存在")
    version = int(payload.get("version", doc.current_version))
    v = db.execute(
        select(DocumentVersion).where(
            DocumentVersion.document_id == doc_id,
            DocumentVersion.version_no == version,
        )
    ).scalar_one_or_none()
    if v is None:
        raise HTTPException(404, "文件不存在")

    data = storage.read(v.file_path)
    fext = v.file_path.rsplit(".", 1)[-1] if "." in v.file_path else "docx"
    mime = ("application/pdf" if fext == "pdf"
            else "application/vnd.openxmlformats-officedocument.wordprocessingml.document")
    return Response(content=data, media_type=mime)


@router.post("/callback")
def callback(token: str = "", body: dict = Body(default={}), db: Session = Depends(get_db)):
    """OnlyOffice 保存回调：验签后拉取新文件生成新版本，并刷新预览 PDF。

    返回 {"error": 0} 表示已处理；{"error": 1} 表示拒绝（验签失败/无内容）。
    """
    try:
        payload = verify_oo_token(token)
    except Exception:
        return {"error": 1}
    if payload.get("purpose") != "callback":
        return {"error": 1}

    doc_id = int(payload.get("doc_id", 0))
    doc = db.get(Document, doc_id)
    if doc is None or doc.status == STATUS_TRASHED:
        return {"error": 1}

    status = body.get("status")
    if status not in (2, 6):  # 2=关闭保存；6=强制保存
        return {"error": 0}

    # 去重：令牌中的版本须等于当前版本，避免同一编辑会话多次回调重复生成版本
    version = int(payload.get("version", 0))
    if version != doc.current_version:
        return {"error": 0}

    url = body.get("url")
    if not url:
        return {"error": 1}
    try:
        data = download(url)
    except Exception:
        return {"error": 1}

    # 生成新版本
    db.refresh(doc, with_for_update=True)
    new_no = doc.current_version + 1
    storage.save(f"documents/{doc_id}/versions/v{new_no}.docx", data)
    db.add(DocumentVersion(document_id=doc_id, version_no=new_no,
                          file_path=f"documents/{doc_id}/versions/v{new_no}.docx",
                          file_size=len(data), operator_id=doc.owner_id))
    doc.current_version = new_no
    doc.size = len(data)
    doc.ext = "docx"
    doc.updated_at = datetime.now()

    # 刷新预览 PDF（失败不阻塞保存，预览端会回退到 docx-preview）
    try:
        pdf = convert_docx_to_pdf(doc_id, new_no)
        storage.save(f"documents/{doc_id}/preview/v{new_no}.pdf", pdf)
    except Exception:
        pass

    db.commit()
    return {"error": 0}
