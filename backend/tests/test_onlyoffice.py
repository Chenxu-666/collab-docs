"""onlyoffice 模块测试：编辑器配置接口。"""

_MIN_PDF = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\ntrailer\n<< /Root 1 0 R >>\n%%EOF\n"


def _upload(client, headers):
    return client.post("/api/v1/documents",
                       files={"file": ("协同文档.pdf", _MIN_PDF, "application/pdf")},
                       headers=headers).json()["id"]


def test_editor_config_unavailable(client, admin_headers):
    """未配置 ONLYOFFICE 时应降级为不可用提示，不崩溃。"""
    doc_id = _upload(client, admin_headers)
    r = client.get(f"/api/v1/onlyoffice/documents/{doc_id}/editor-config", headers=admin_headers)
    assert r.status_code == 200
    assert r.json()["available"] is False
    assert r.json()["doc"]["name"] == "协同文档"


def test_editor_config_enabled(client, admin_headers, monkeypatch):
    """ONLYOFFICE 启用后编辑器配置应正常返回（编辑源统一 docx，title 为 .docx）。"""
    from app.api.v1 import onlyoffice as oo
    monkeypatch.setattr(oo, "ONLYOFFICE_URL", "http://onlyoffice:8888")
    doc_id = _upload(client, admin_headers)
    r = client.get(f"/api/v1/onlyoffice/documents/{doc_id}/editor-config", headers=admin_headers)
    assert r.status_code == 200
    assert r.json()["available"] is True
    assert r.json()["config"]["document"]["title"] == "协同文档.docx"
    assert r.json()["config"]["document"]["fileType"] == "docx"
    assert r.json()["config"]["documentType"] == "word"


def test_editor_config_guest_401(client):
    r = client.get("/api/v1/onlyoffice/documents/1/editor-config")
    assert r.status_code == 401
