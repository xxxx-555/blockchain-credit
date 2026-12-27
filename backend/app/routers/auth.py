"""登录与当前用户信息。"""
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select

from ..deps import get_current_user, get_db
from ..models import User
from ..schemas import LoginIn, user_to_dict
from ..security import create_token, verify_password

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/login")
def login(body: LoginIn, request: Request, db=Depends(get_db)):
    user = db.scalar(select(User).where(User.username == body.username))
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(status_code=401, detail="用户名或密码错误")
    token = create_token(user, request.app.state.settings.jwt_secret)
    return {"token": token, "user": user_to_dict(user)}


@router.get("/me")
def me(user: User = Depends(get_current_user)):
    return user_to_dict(user)
