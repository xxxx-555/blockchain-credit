# 后端（FastAPI）

基于区块链的商业银行信贷全流程管理系统后端：FastAPI + SQLAlchemy + SQLite，
通过 web3.py 调用 Hardhat 本地链上的 CreditLoan 合约，智能体用 LangGraph 编排。
Python 3.10-3.12 均可（Windows / Linux / macOS）。

## 运行

```bash
cd backend
python -m venv .venv
# Windows 激活：.venv\Scripts\activate ；Linux/macOS：source .venv/bin/activate
pip install -r requirements.txt
# 复制配置：Windows 用 copy .env.example .env ，Linux/macOS 用 cp .env.example .env
# 按需改 .env；本地演示可直接用默认 Hardhat 测试私钥
uvicorn app.main:app --reload --port 8000
```

演示账号：`borrower/borrower123`（借款人）、`banker/banker123`（信贷员）、
`auditor/auditor123`（审计员）。

链未启动或合约未部署时，涉及上链的接口返回 503，不会假成功。
部署合约后把地址填到 `.env` 的 `CONTRACT_ADDRESS`，或确保
`../contracts/deployments/local.json` 含 `address` 字段，后端会自动读取。

## 测试

```bash
pip install -r requirements-dev.txt
pytest -q
```

测试使用内存假链（FakeChainAdapter）+ 临时 SQLite，完全离线，
不依赖 Hardhat 节点和大模型 key。

## 扩展预留（FISCO BCOS 信贷档案）

- 链抽象为 `ChainService` 接口（`app/chain.py`），当前实现 `HardhatAdapter`；
  `FiscoBcosAdapter` 为占位类，签名与接口一致、调用抛 `NotImplementedError`，
  联盟链迁移时接入 FISCO BCOS SDK 即可，业务层只依赖接口、无需改动。
- 借款主体档案扩展：User 含 `subject_type`（individual/enterprise/farmer）、
  `business_type`（种植/养殖/经营）、`region`、`credit_level`、`credit_profile_note`；
  Loan 申请可传可选 `subject_type/business_type/region`，返回
  `borrower_subject_type/borrower_business_type/borrower_region` 快照字段。
- 大模型默认智谱 GLM（`glm-4.7-flash`），`.env.example` 内含通义千问 / DeepSeek 切换示例。
- 注意：SQLite 用 `create_all` 建表，改模型后旧 `credit.db` 不会自动加列，
  开发期删掉旧库重建即可；生产阶段建议引入 Alembic 做迁移。
