"""安全专项测试：密码哈希、路径穿越、内容令牌、鉴权边界。"""
import pytest

from app.core.security import hash_password, verify_password
from app.storage.backend import storage


def test_password_hash_salted():
    """PBKDF2 加盐：相同密码两次哈希结果不同。"""
    h1 = hash_password("secret123")
    h2 = hash_password("secret123")
    assert h1 != h2
    assert h1.startswith("pbkdf2$120000$")


def test_password_verify():
    h = hash_password("secret123")
    assert verify_password("secret123", h) is True
    assert verify_password("wrong", h) is False


def test_password_not_plaintext():
    h = hash_password("secret123")
    assert "secret123" not in h


def test_storage_path_traversal_blocked():
    """存储接口拒绝路径穿越。"""
    with pytest.raises(ValueError):
        storage._path("../etc/passwd")
