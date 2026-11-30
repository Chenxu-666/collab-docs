"""auth 模块测试：单管理员登录、身份识别、错误处理。"""


def test_login_success_admin(client):
    """管理员登录成功返回 token 与用户信息。"""
    r = client.post("/api/v1/auth/login", json={"username": "jingjing", "password": "WENjing202623"})
    assert r.status_code == 200
    body = r.json()
    assert body["access_token"]
    assert body["user"]["username"] == "jingjing"
    assert body["user"]["role"] == "admin"


def test_login_wrong_password_401(client):
    r = client.post("/api/v1/auth/login", json={"username": "jingjing", "password": "wrong-pass"})
    assert r.status_code == 401


def test_login_unknown_user_401(client):
    r = client.post("/api/v1/auth/login", json={"username": "nobody", "password": "whatever"})
    assert r.status_code == 401


def test_me_requires_token_401(client):
    r = client.get("/api/v1/auth/me")
    assert r.status_code == 401


def test_me_returns_current_user(client, admin_headers):
    r = client.get("/api/v1/auth/me", headers=admin_headers)
    assert r.status_code == 200
    assert r.json()["username"] == "jingjing"


def test_no_register_endpoint(client):
    """用户端无需注册：注册接口已移除。"""
    r = client.post("/api/v1/auth/register", json={"username": "x", "password": "123456"})
    assert r.status_code in (404, 405)
