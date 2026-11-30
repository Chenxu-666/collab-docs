"""library 模块测试：自定义标签增删、图片上传打标签、标签筛选、格式限制。"""
import base64

# 1x1 透明 PNG
_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
)


def _upload_img(client, headers, name="a.png", data=None, tag_ids=""):
    files = [("files", (name, data if data is not None else _PNG, "image/png"))]
    form = {}
    if tag_ids:
        form["tag_ids"] = tag_ids
    return client.post("/api/v1/images", files=files, data=form, headers=headers)


def test_list_tags_seeded(client):
    r = client.get("/api/v1/tags")
    assert r.status_code == 200
    names = {t["name"] for t in r.json()}
    assert "现代简约" in names


def test_create_tag_admin(client, admin_headers):
    r = client.post("/api/v1/tags", json={"name": "工业风"}, headers=admin_headers)
    assert r.status_code == 200
    assert r.json()["name"] == "工业风"
    names = {t["name"] for t in client.get("/api/v1/tags").json()}
    assert "工业风" in names


def test_create_tag_duplicate_409(client, admin_headers):
    client.post("/api/v1/tags", json={"name": "重复标签"}, headers=admin_headers)
    r = client.post("/api/v1/tags", json={"name": "重复标签"}, headers=admin_headers)
    assert r.status_code == 409


def test_create_tag_guest_401(client):
    r = client.post("/api/v1/tags", json={"name": "游客标签"})
    assert r.status_code == 401


def test_delete_tag(client, admin_headers):
    tid = client.post("/api/v1/tags", json={"name": "待删"}, headers=admin_headers).json()["id"]
    r = client.delete(f"/api/v1/tags/{tid}", headers=admin_headers)
    assert r.status_code == 200
    names = {t["name"] for t in client.get("/api/v1/tags").json()}
    assert "待删" not in names


def test_upload_image_with_tags(client, admin_headers):
    tags = client.get("/api/v1/tags").json()
    tid = tags[0]["id"]
    r = _upload_img(client, admin_headers, tag_ids=str(tid))
    assert r.status_code == 200
    created = r.json()["created"][0]
    assert tid in created["tag_ids"]
    assert any(t["id"] == tid for t in created["tags"])


def test_upload_image_rejects_unsupported(client, admin_headers):
    r = _upload_img(client, admin_headers, name="a.gif")
    assert r.status_code == 200
    assert r.json()["failed"] and "png" in r.json()["failed"][0]["reason"]


def test_filter_images_by_tag(client, admin_headers):
    tags = client.get("/api/v1/tags").json()
    tid = tags[0]["id"]
    _upload_img(client, admin_headers, name="tagged.png", tag_ids=str(tid))
    _upload_img(client, admin_headers, name="plain.png")
    r = client.get(f"/api/v1/images", params={"tag_id": tid}, headers=admin_headers)
    assert r.status_code == 200
    assert all(tid in i["tag_ids"] for i in r.json())
