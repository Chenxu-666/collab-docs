"""针对安全加固的回归测试：生产种子、OnlyOffice 回调鉴权、版本令牌。"""
from app import seed as seed_module
from app.db import Base, SessionLocal, engine
from app.models import Document, User

_MIN_PDF = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\ntrailer\n<< /Root 1 0 R >>\n%%EOF\n"


def _upload_draft(client, admin_headers):
    return client.post(
        "/api/v1/documents",
        files={"file": ("草稿.pdf", _MIN_PDF, "application/pdf")},
        headers=admin_headers,
    ).json()["id"]


def test_prod_seed_creates_admin_only(client, monkeypatch):
    """生产环境空库：仅创建唯一管理员，不注入演示内容。"""
    monkeypatch.setattr(seed_module, "ENV", "prod")
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_module.seed_if_empty(db)
        assert db.query(User).count() == 1
        assert db.query(Document).count() == 0  # 无演示文档
    finally:
        db.close()


def test_onlyoffice_callback_requires_token(client, admin_headers):
    """未带有效 JWT 的回调不得写入新版本。"""
    doc_id = _upload_draft(client, admin_headers)
    r = client.post("/api/v1/onlyoffice/callback", json={
        "status": 2, "key": f"{doc_id}:v1", "url": "http://localhost:8000/api/health",
    })
    assert r.status_code == 200
    assert r.json()["error"] == 1
    versions = client.get(f"/api/v1/documents/{doc_id}/versions", headers=admin_headers).json()
    assert [v["version_no"] for v in versions] == [1]


def test_guest_cannot_open_draft_editor(client, admin_headers):
    """游客不能通过 OnlyOffice 编辑器配置读取草稿。"""
    doc_id = _upload_draft(client, admin_headers)
    r = client.get(f"/api/v1/onlyoffice/documents/{doc_id}/editor-config")
    assert r.status_code == 401


def test_content_token_version_mismatch_403(client):
    from app.core.security import sign_content_token
    token = sign_content_token(1, 1)
    r = client.get("/api/v1/documents/1/content", params={"token": token, "version": 2})
    assert r.status_code == 403
