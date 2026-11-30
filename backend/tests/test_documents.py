"""documents 模块测试：上传、状态机流转、版本、回收站、预览、下载。

覆盖状态机：draft → published → withdraw → draft；trash → restore → draft。
"""
import io


def make_minimal_pdf() -> bytes:
    """构造最小 PDF 字节（仅需 %PDF- 头通过上传校验，内容供 file 流返回）。"""
    return (
        b"%PDF-1.4\n"
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n"
        b"2 0 obj\n<< /Type /Pages /Kids [] /Count 0 >>\nendobj\n"
        b"trailer\n<< /Root 1 0 R >>\n%%EOF\n"
    )


def _upload(client, headers, title="测试文档.pdf", content=None):
    data = content if content is not None else make_minimal_pdf()
    return client.post("/api/v1/documents",
                       files={"file": (title, data, "application/pdf")},
                       headers=headers)


def test_upload_creates_draft(client, admin_headers):
    r = _upload(client, admin_headers)
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "draft"
    assert body["current_version"] == 1
    assert body["ext"] == "pdf"


def test_upload_invalid_ext_400(client, admin_headers):
    r = client.post("/api/v1/documents",
                    files={"file": ("evil.exe", b"MZ", "application/octet-stream")},
                    headers=admin_headers)
    assert r.status_code == 400
    assert "格式" in r.json()["detail"]


def test_publish_then_visible_to_guest(client, admin_headers):
    """发布后游客可见；发布版本号被锁定。"""
    doc_id = _upload(client, admin_headers).json()["id"]
    r = client.post(f"/api/v1/documents/{doc_id}/publish", headers=admin_headers)
    assert r.status_code == 200
    assert r.json()["status"] == "published"
    assert r.json()["published_version_no"] == 1
    # 游客可见
    visible = [d["id"] for d in client.get("/api/v1/documents").json()]
    assert doc_id in visible


def test_withdraw_hidden_from_guest(client, admin_headers):
    """撤回后游客立即不可见，管理端保留。"""
    doc_id = _upload(client, admin_headers).json()["id"]
    client.post(f"/api/v1/documents/{doc_id}/publish", headers=admin_headers)
    r = client.post(f"/api/v1/documents/{doc_id}/withdraw", headers=admin_headers)
    assert r.json()["status"] == "draft"
    visible = [d["id"] for d in client.get("/api/v1/documents").json()]
    assert doc_id not in visible


def test_archive(client, admin_headers):
    doc_id = _upload(client, admin_headers).json()["id"]
    r = client.post(f"/api/v1/documents/{doc_id}/archive", headers=admin_headers)
    assert r.json()["status"] == "archived"


def test_trash_and_restore_returns_draft(client, admin_headers):
    """删除进回收站；恢复后回 draft，不自动公开。"""
    doc_id = _upload(client, admin_headers).json()["id"]
    client.delete(f"/api/v1/documents/{doc_id}", headers=admin_headers)
    # 进入回收站
    trash = client.get("/api/v1/documents/trash", headers=admin_headers).json()
    assert doc_id in [d["id"] for d in trash]
    # 恢复
    r = client.post(f"/api/v1/documents/{doc_id}/restore", headers=admin_headers)
    assert r.json()["status"] == "draft"
    # 游客不可见（未重新发布）
    assert doc_id not in [d["id"] for d in client.get("/api/v1/documents").json()]


def test_permanent_delete_requires_trash(client, super_headers, admin_headers):
    """非回收站内容不可彻底删除。"""
    doc_id = _upload(client, admin_headers).json()["id"]
    r = client.delete(f"/api/v1/documents/{doc_id}/permanent", headers=super_headers)
    assert r.status_code == 400


def test_rollback_creates_new_version(client, admin_headers):
    """回滚生成新版本号并更新 current_version。"""
    doc_id = _upload(client, admin_headers).json()["id"]
    r = client.post(f"/api/v1/documents/{doc_id}/versions/1/rollback", headers=admin_headers)
    assert r.status_code == 200
    assert r.json()["current_version"] == 2


def test_list_versions(client, admin_headers):
    doc_id = _upload(client, admin_headers).json()["id"]
    r = client.get(f"/api/v1/documents/{doc_id}/versions", headers=admin_headers)
    assert r.status_code == 200
    assert len(r.json()) >= 1
    assert r.json()[0]["version_no"] == 1


def test_download_admin_ok(client, admin_headers):
    doc_id = _upload(client, admin_headers).json()["id"]
    r = client.get(f"/api/v1/documents/{doc_id}/download", headers=admin_headers)
    assert r.status_code == 200
    assert len(r.content) > 0


def test_download_guest_401(client, admin_headers):
    doc_id = _upload(client, admin_headers).json()["id"]
    r = client.get(f"/api/v1/documents/{doc_id}/download")
    assert r.status_code == 401


def test_preview_returns_meta(client, admin_headers):
    """公开预览返回文档元数据（标题/版本/摘要）。"""
    doc_id = _upload(client, admin_headers).json()["id"]
    client.post(f"/api/v1/documents/{doc_id}/publish", headers=admin_headers)
    r = client.get(f"/api/v1/documents/{doc_id}/preview")
    assert r.status_code == 200
    body = r.json()
    assert body["title"] == "测试文档"
    assert body["ext"] == "pdf"
    assert body["version"] == 1


def test_update_metadata(client, admin_headers):
    doc_id = _upload(client, admin_headers).json()["id"]
    r = client.patch(f"/api/v1/documents/{doc_id}", json={"title": "改名后的文档", "summary": "摘要"},
                     headers=admin_headers)
    assert r.status_code == 200
    assert r.json()["title"] == "改名后的文档"
    assert r.json()["summary"] == "摘要"


def test_document_not_found_404(client, admin_headers):
    r = client.get("/api/v1/documents/99999/preview", headers=admin_headers)
    assert r.status_code == 404


def test_replace_creates_new_version_and_auto_publish(client, admin_headers):
    """替换文档：生成新版本；已发布文档替换后自动发布新版本。"""
    doc_id = _upload(client, admin_headers).json()["id"]
    client.post(f"/api/v1/documents/{doc_id}/publish", headers=admin_headers)
    r = client.post(f"/api/v1/documents/{doc_id}/replace",
                    files={"file": ("新版本.pdf", make_minimal_pdf(), "application/pdf")},
                    headers=admin_headers)
    assert r.status_code == 200
    body = r.json()
    assert body["current_version"] == 2
    assert body["published_version_no"] == 2
    # 游客预览看到替换后的版本
    p = client.get(f"/api/v1/documents/{doc_id}/preview").json()
    assert p["version"] == 2


def test_replace_invalid_ext_400(client, admin_headers):
    doc_id = _upload(client, admin_headers).json()["id"]
    r = client.post(f"/api/v1/documents/{doc_id}/replace",
                    files={"file": ("evil.exe", b"MZ", "application/octet-stream")},
                    headers=admin_headers)
    assert r.status_code == 400


def test_file_guest_only_published(client, admin_headers):
    """公开文件流：已发布可访问，草稿对游客 404。"""
    draft_id = _upload(client, admin_headers).json()["id"]
    assert client.get(f"/api/v1/documents/{draft_id}/file").status_code == 404
    client.post(f"/api/v1/documents/{draft_id}/publish", headers=admin_headers)
    r = client.get(f"/api/v1/documents/{draft_id}/file")
    assert r.status_code == 200
    assert len(r.content) > 0
