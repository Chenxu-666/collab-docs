"""RBAC 权限测试：游客（无 token）只读已发布内容，管理员可维护。

角色仅两级：游客 / 管理员（单账号 jingjing）。
"""
_MIN_PDF = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\ntrailer\n<< /Root 1 0 R >>\n%%EOF\n"


def _pdf(name="a.pdf"):
    return {"file": (name, _MIN_PDF, "application/pdf")}


def test_guest_list_only_published(client):
    """游客只能看到已发布文档。"""
    r = client.get("/api/v1/documents")
    assert r.status_code == 200
    statuses = {d["status"] for d in r.json()}
    assert statuses <= {"published"}


def test_guest_preview_draft_404(client, admin_headers):
    """游客访问草稿文档预览返回 404（不泄露存在性）。"""
    r = client.get("/api/v1/documents", headers=admin_headers)
    draft_id = next((d["id"] for d in r.json() if d["status"] == "draft"), None)
    if draft_id is None:
        return  # 无草稿种子则跳过
    rp = client.get(f"/api/v1/documents/{draft_id}/preview")
    assert rp.status_code == 404


def test_guest_upload_401(client):
    r = client.post("/api/v1/documents", files=_pdf())
    assert r.status_code == 401


def test_admin_upload_ok(client, admin_headers):
    r = client.post("/api/v1/documents", files=_pdf("test.pdf"), headers=admin_headers)
    assert r.status_code == 200


def test_guest_cannot_manage_tags(client):
    """游客只能读标签，不能新建标签。"""
    assert client.get("/api/v1/tags").status_code == 200
    r = client.post("/api/v1/tags", json={"name": "游客标签"})
    assert r.status_code == 401


def test_admin_can_permanent_delete(client, admin_headers):
    """单管理员可彻底删除回收站内容。"""
    doc_id = client.post("/api/v1/documents", files=_pdf("d.pdf"), headers=admin_headers).json()["id"]
    client.delete(f"/api/v1/documents/{doc_id}", headers=admin_headers)
    r = client.delete(f"/api/v1/documents/{doc_id}/permanent", headers=admin_headers)
    assert r.status_code == 200


def test_guest_albums_only_with_published(client):
    r = client.get("/api/v1/albums")
    assert r.status_code == 200
    names = {a["name"] for a in r.json()}
    assert "客厅参考" in names
