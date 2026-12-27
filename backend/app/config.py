"""应用配置：全部来自环境变量（可写在 backend/.env 里）。"""
import os
from dataclasses import dataclass
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
# contracts 子项目与 backend 同级，链适配器会去那里找部署地址和 ABI
CONTRACTS_DIR = BACKEND_DIR.parent / "contracts"


@dataclass
class Settings:
    database_url: str = "sqlite:///./credit.db"
    jwt_secret: str = "dev-only-change-me"
    chain_rpc_url: str = "http://127.0.0.1:8545"
    contract_address: str = ""
    bank_private_key: str = ""
    borrower_private_key: str = ""
    llm_api_key: str = ""
    llm_base_url: str = "https://open.bigmodel.cn/api/paas/v4/"
    llm_model: str = "glm-4.7-flash"


def load_settings(**overrides) -> Settings:
    """读取环境变量；overrides 里非 None 的值优先（测试注入用）。"""
    try:
        from dotenv import load_dotenv

        load_dotenv(BACKEND_DIR / ".env")  # 不存在时静默跳过
    except ImportError:
        pass
    s = Settings(
        database_url=os.getenv("DATABASE_URL", "sqlite:///./credit.db"),
        jwt_secret=os.getenv("JWT_SECRET", "dev-only-change-me"),
        chain_rpc_url=os.getenv("CHAIN_RPC_URL", "http://127.0.0.1:8545"),
        contract_address=os.getenv("CONTRACT_ADDRESS", ""),
        bank_private_key=os.getenv("BANK_PRIVATE_KEY", ""),
        borrower_private_key=os.getenv("BORROWER_PRIVATE_KEY", ""),
        llm_api_key=os.getenv("LLM_API_KEY", ""),
        llm_base_url=os.getenv("LLM_BASE_URL", "https://open.bigmodel.cn/api/paas/v4/"),
        llm_model=os.getenv("LLM_MODEL", "glm-4.7-flash"),
    )
    for key, value in overrides.items():
        if value is not None:
            setattr(s, key, value)
    return s
