"""pitfalls 模块测试：卡片创建校验、状态机、游客可见性、标签聚合与筛选。"""


def test_create_requires_content(client, admin_headers):
    r = client.post("/api/v1/pitfalls", json={"title": "只有标题"}, headers=admin_headers)
    assert r.status_code == 400
    assert "内容" in r.json()["detail"]


def test_create_success(client, admin_headers):
    r = client.post("/api/v1/pitfalls", json={
        "title": "闭水试验别省时间", "content": "至少48小时",
        "tags": ["验收", "防水"],
    }, headers=admin_headers)
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "draft"
    assert body["tags"] == ["验收", "防水"]
    assert body["content"] == "至少48小时"
    assert body["created_at"]  # 时间（年月日）由后端自动记录


def test_tags_dedup_and_trim(client, admin_headers):
    r = client.post("/api/v1/pitfalls", json={
        "content": "内容", "tags": ["水电", "水电", " 电路 ", "", "电路"],
    }, headers=admin_headers)
    assert r.status_code == 200
    assert r.json()["tags"] == ["水电", "电路"]


def test_tags_must_be_list(client, admin_headers):
    r = client.post("/api/v1/pitfalls", json={"content": "内容", "tags": "水电"}, headers=admin_headers)
    # 纯字符串标签会被当作单个标签，不报错；数字等非数组非法类型才 400
    assert r.status_code == 200
    assert r.json()["tags"] == ["水电"]


def test_tags_non_list_400(client, admin_headers):
    r = client.post("/api/v1/pitfalls", json={"content": "内容", "tags": 123}, headers=admin_headers)
    assert r.status_code == 400


def test_publish_visible_to_guest(client, admin_headers):
    pit_id = client.post("/api/v1/pitfalls", json={"title": "发布项", "content": "建议", "tags": ["验收"]}, headers=admin_headers).json()["id"]
    client.post(f"/api/v1/pitfalls/{pit_id}/publish", headers=admin_headers)
    visible = [p["id"] for p in client.get("/api/v1/pitfalls").json()]
    assert pit_id in visible


def test_draft_hidden_from_guest(client, admin_headers):
    pit_id = client.post("/api/v1/pitfalls", json={"title": "草稿项", "content": "建议"}, headers=admin_headers).json()["id"]
    visible = [p["id"] for p in client.get("/api/v1/pitfalls").json()]
    assert pit_id not in visible


def test_trash_restore(client, admin_headers):
    pit_id = client.post("/api/v1/pitfalls", json={"title": "回收项", "content": "建议"}, headers=admin_headers).json()["id"]
    client.delete(f"/api/v1/pitfalls/{pit_id}", headers=admin_headers)
    trash = [p["id"] for p in client.get("/api/v1/pitfalls/trash", headers=admin_headers).json()]
    assert pit_id in trash
    r = client.post(f"/api/v1/pitfalls/{pit_id}/restore", headers=admin_headers)
    assert r.json()["status"] == "draft"


def test_list_tags_aggregates(client, admin_headers):
    p1 = client.post("/api/v1/pitfalls", json={"content": "a", "tags": ["瓷砖铺贴"]}, headers=admin_headers).json()["id"]
    p2 = client.post("/api/v1/pitfalls", json={"content": "b", "tags": ["瓷砖铺贴", "收口"]}, headers=admin_headers).json()["id"]
    client.post(f"/api/v1/pitfalls/{p1}/publish", headers=admin_headers)
    client.post(f"/api/v1/pitfalls/{p2}/publish", headers=admin_headers)
    tags = {t["name"]: t["count"] for t in client.get("/api/v1/pitfalls/tags").json()}
    assert tags["瓷砖铺贴"] == 2
    assert tags["收口"] == 1


def test_filter_by_tag(client, admin_headers):
    p1 = client.post("/api/v1/pitfalls", json={"title": "防水项", "content": "x", "tags": ["瓷砖铺贴"]}, headers=admin_headers).json()["id"]
    p2 = client.post("/api/v1/pitfalls", json={"title": "电路项", "content": "y", "tags": ["收口"]}, headers=admin_headers).json()["id"]
    client.post(f"/api/v1/pitfalls/{p1}/publish", headers=admin_headers)
    client.post(f"/api/v1/pitfalls/{p2}/publish", headers=admin_headers)
    result = client.get("/api/v1/pitfalls", params={"tag": "瓷砖铺贴"}).json()
    assert [p["id"] for p in result] == [p1]
