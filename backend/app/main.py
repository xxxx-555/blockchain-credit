"""FastAPI 应用入口。

启动：cd backend && uvicorn app.main:app --reload --port 8000
create_app 支持注入链适配器与配置覆盖，测试用 FakeChainAdapter + 临时 SQLite。
"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .chain import HardhatAdapter
from .config import load_settings
from .db import make_session_factory
from .routers import agent, auth, chain, dashboard, loans


def create_app(chain_adapter=None, database_url=None, llm_api_key=None,
               llm_base_url=None, llm_model=None) -> FastAPI:
    settings = load_settings(
        database_url=database_url, llm_api_key=llm_api_key,
        llm_base_url=llm_base_url, llm_model=llm_model,
    )
    app = FastAPI(title="基于区块链的商业银行信贷全流程管理系统")
    app.state.settings = settings
    app.state.session_factory = make_session_factory(settings.database_url)
    # 默认 Hardhat 真实链（ChainService 接口实现）；链没启动时返回 503，绝不自动降级为假链
    # 联盟链迁移 FISCO BCOS 时，把这里换成 FiscoBcosAdapter 即可，业务层不改
    app.state.chain_adapter = chain_adapter if chain_adapter is not None else HardhatAdapter(settings)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(auth.router)
    app.include_router(loans.router)
    app.include_router(dashboard.router)
    app.include_router(chain.router)
    app.include_router(agent.router)

    @app.get("/api/health")
    def health():
        return {"status": "ok"}

    return app


_app = None


def __getattr__(name):
    """惰性创建默认 app：uvicorn app.main:app 访问时才建，避免 import 时就建库。"""
    global _app
    if name == "app":
        if _app is None:
            _app = create_app()
        return _app
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
