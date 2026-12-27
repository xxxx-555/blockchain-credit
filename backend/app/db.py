"""数据库引擎、会话工厂与演示账号种子。"""
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from .models import Base, User
from .security import hash_password

# 演示账号：(用户名, 密码, 角色, 显示名, 信用分)；借款人档案预设为借款主体/种植，展示后续扩展字段
DEMO_USERS = [
    ("borrower", "borrower123", "borrower", "借款人小王", 720),
    ("banker", "banker123", "banker", "信贷员李经理", 800),
    ("auditor", "auditor123", "auditor", "审计员张审计", 800),
]


def make_session_factory(database_url: str):
    connect_args = {"check_same_thread": False} if database_url.startswith("sqlite") else {}
    engine = create_engine(database_url, connect_args=connect_args)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    seed_demo_users(factory)
    return factory


def seed_demo_users(factory) -> None:
    """幂等种子：已存在的账号不重复创建、不覆盖。"""
    with factory() as db:
        for username, password, role, display_name, credit_score in DEMO_USERS:
            exists = db.scalar(select(User).where(User.username == username))
            if exists is None:
                db.add(
                    User(
                        username=username,
                        password_hash=hash_password(password),
                        role=role,
                        display_name=display_name,
                        credit_score=credit_score,
                        subject_type="farmer" if role == "borrower" else "individual",
                        business_type="种植" if role == "borrower" else None,
                    )
                )
        db.commit()
