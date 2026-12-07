"""针对安全加固的回归测试：生产种子。"""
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
