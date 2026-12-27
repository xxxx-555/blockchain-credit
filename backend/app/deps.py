"""FastAPI 依赖：DB 会话、当前用户、角色校验、链适配器。"""
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select

from .models import User
from .security import decode_token

_bearer = HTTPBearer(auto_error=False)


def get_db(request: Request):
    with request.app.state.session_factory() as db:
        yield db


def get_chain(request: Request):
    return request.app.state.chain_adapter


def get_settings(request: Request):
    return request.app.state.settings


def get_current_user(request: Request, db=Depends(get_db),
                     credentials: HTTPAuthorizationCredentials | None = Depends(_bearer)) -> User:
    if credentials is None:
        raise HTTPException(status_code=401, detail="未登录，请先登录")
    payload = decode_token(credentials.credentials, request.app.state.settings.jwt_secret)
    if payload is None:
        raise HTTPException(status_code=401, detail="登录已过期或凭证无效，请重新登录")
    user = db.scalar(select(User).where(User.id == int(payload["sub"])))
    if user is None:
        raise HTTPException(status_code=401, detail="用户不存在，请重新登录")
    return user


def require_role(user: User, *roles: str) -> None:
    if user.role not in roles:
        raise HTTPException(status_code=403, detail="权限不足：当前角色无权执行此操作")
