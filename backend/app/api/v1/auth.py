from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from ...core.deps import get_current_user
from ...core.ratelimit import login_limiter
from ...core.security import create_access_token, verify_password
from ...db import get_db
from ...models import User
from ...schemas import LoginRequest, UserOut
from ...services.audit import record_audit

router = APIRouter(prefix="/auth", tags=["auth"])


def _user_out(u: User) -> dict:
    return UserOut.model_validate(u).model_dump(mode="json")


@router.post("/login")
def login(body: LoginRequest, db: Session = Depends(get_db), request: Request = None):
    """单管理员登录：唯一账号 jingjing，用户端无需登录注册。"""
    ip = request.client.host if request else "unknown"
    key = f"login:{ip}:{body.username}"
    locked, remain = login_limiter.is_locked(key)
    if locked:
        raise HTTPException(429, f"登录失败次数过多，请 {remain} 秒后再试")
    user = db.execute(select(User).where(User.username == body.username)).scalar_one_or_none()
    if user is None or not verify_password(body.password, user.password_hash):
        login_limiter.record_failure(key)
        record_audit(db, None, "login_failed", "account", object_name=body.username,
                     detail={"reason": "bad_credentials"}, ip=ip)
        db.commit()
        raise HTTPException(401, "账号或密码错误")
    if user.status != "active":
        raise HTTPException(403, "账号未激活或已停用")
    login_limiter.reset(key)
    token = create_access_token(user.id, user.role, user.password_hash)
    record_audit(db, user, "login", "account", user.id, user.username, ip=ip)
    db.commit()
    return {"access_token": token, "user": _user_out(user)}


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user
