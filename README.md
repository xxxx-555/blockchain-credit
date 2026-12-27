# 基于区块链的商业银行信贷全流程管理系统

区块链金融综合实训课程设计参考实现。技术栈：**Hardhat（Solidity）+ FastAPI + SQLite + Vue 3 + LangGraph**。

系统实现商业银行信贷全流程：借款人申请 → 申请哈希上链存证 → 信贷员审批 → 放款生成等额本息还款计划 → 分期还款上链 → 结清信用分提升；审计员可查链上交易并校验哈希。内置 LangGraph 智能体，可流式调用工具查询贷款状态、测算还款、评估风险、校验链上存证，并对越界问题拒答。

## 架构与链上/链下分工

```text
Vue 3 前端 (5173)
   │  HTTP / SSE（/api 代理）
FastAPI 后端 (8000) ── SQLite（用户、贷款详情、还款计划、交易索引）
   │  web3.py
Hardhat 本地链 (8545) ── CreditLoan.sol（状态机、存证哈希、事件）
```

- **链上**：贷款状态机（Pending/Approved/Rejected/Repaying/Settled/Overdue）、申请数据哈希存证、审批/放款/还款/信用分变更事件。不可篡改、可审计。
- **链下**：用户账号、贷款详情、还款计划、操作索引。查询快，隐私数据不上链。
- **校验**：后端按关键字段重算 SHA-256 哈希，与链上存证比对，演示篡改检测。
- **智能体**：LangGraph 图编排「越界检测 → 模型决策 → 工具调用 → 结构化回答」，SSE 流式输出；工具只读或受控，智能体不能直接审批/放款。

> 开发地点说明：本系统先在云端工作区开发并完成测试，再打包到你的 Windows 电脑本地运行演示。本地只需按下面步骤装好环境、启动三个终端即可。

## 环境准备

- Node.js ≥18（已在 Node 24 下验证可装可跑；`node -v`、`npm -v` 确认）
- Python 3.12（兼容 3.10–3.12）。Windows 安装与排查：
  - 去 python.org 下载 Python 3.12 安装包，安装时**务必勾选 “Add python.exe to PATH”**。
  - 装完新开 PowerShell，运行 `py --version` 和 `python --version`，应显示 Python 3.12.x。
  - 若 `python --version` 报错“程序 python.exe 无法运行：操作已被用户取消”，通常是微软商店应用执行别名占位或 Python 未正确安装：到「设置 → 应用 → 高级应用设置 → 应用执行别名」关掉 python.exe / python3.exe 的商店别名，然后重装 Python 3.12 并勾选 PATH。
  - **不要在 `C:\WINDOWS\system32` 里跑项目**（权限与路径都会出问题）。把项目解压到如 `D:\blockchain-credit` 或桌面文件夹，再在该目录打开 PowerShell。
- 模型 API（智能体问答需要）：默认用**智谱 GLM-4.7-Flash（当前免费，OpenAI 兼容）**。去智谱开放平台（open.bigmodel.cn）注册账号 → 创建 API key → 只填进本地 `backend/.env` 的 `LLM_API_KEY`。**不要把 key 发到聊天里，也不要提交到 Gitee 仓库。**没有 key 时智能体会明确报配置错误，不会伪造回答；拒答与工具逻辑仍可离线测试。也可以切换通义千问 qwen-plus / DeepSeek，`.env.example` 里有注释示例。

## 启动顺序（三个终端）

> 顺序不能乱：先起链，再部署合约，最后起后端和前端。后端启动时会读取合约部署地址。

### 终端 1：启动 Hardhat 本地链并部署合约

Windows PowerShell（Mac/Linux 命令相同）：

```powershell
cd contracts
npm install
npx hardhat node          # 保持运行，不要关
```

新开一个终端部署合约（部署地址会写入 `contracts/deployments/local.json`，后端自动读取）：

```powershell
cd contracts
npm run deploy
```

### 终端 2：启动后端

Windows（PowerShell）：

```powershell
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env    # 然后编辑 .env 填模型 API（可先不填）
uvicorn app.main:app --reload --port 8000
```

Mac / Linux：

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env      # 然后编辑 .env 填模型 API（可先不填）
uvicorn app.main:app --reload --port 8000
```

后端接口文档：http://localhost:8000/docs

### 终端 3：启动前端

```bash
cd frontend
npm install
npm run dev
```

浏览器打开 http://localhost:5173

## 配置说明（backend/.env）

| 变量 | 说明 |
|---|---|
| `DATABASE_URL` | 默认 `sqlite:///./credit.db`，零配置 |
| `CHAIN_RPC_URL` | 默认 `http://127.0.0.1:8545` |
| `CONTRACT_ADDRESS` | 留空则自动读 `contracts/deployments/local.json` |
| `BANK_PRIVATE_KEY` / `BORROWER_PRIVATE_KEY` | Hardhat 本地公开测试账号私钥，**仅限本地演示，绝不能用于真实资产** |
| `LLM_API_KEY` / `LLM_BASE_URL` / `LLM_MODEL` | 智能体模型配置（OpenAI 兼容）。默认智谱：base_url `https://open.bigmodel.cn/api/paas/v4/`，model `glm-4.7-flash`，key 自己本地填。可切换通义千问 qwen-plus / DeepSeek，见 `.env.example` 注释 |

`.env` 已被 `.gitignore` 排除，不要把真实 key 提交到 Gitee。

## 演示账号

| 账号 | 密码 | 角色 | 能做什么 |
|---|---|---|---|
| `borrower` | `borrower123` | 借款人 | 申请贷款、查看自己的贷款、还款、查信用分 |
| `banker` | `banker123` | 银行信贷员 | 查看全部申请、审批/拒绝、放款 |
| `auditor` | `auditor123` | 审计员 | 只读查看链上存证、校验哈希 |

## 完整演示路径

1. 用 `borrower` 登录 →「贷款申请」提交一笔申请（如 100000 元、12 期、经营周转）→ 成功提示中出现交易哈希，点击进入审计详情。
2. 退出，用 `banker` 登录 →「信贷审批」看到待审申请 → 查看详情（信用分、风险提示）→ 批准 → 放款（自动生成等额本息还款计划）。
3. 切回 `borrower` →「贷款管理与还款」查看还款计划 → 逐期还款，每期都有链上交易哈希；全部还清后状态变「已结清」，信用分 +10。
4. 用 `auditor` 登录 →「链上存证/审计」查看全部交易 → 对该贷款做哈希校验，结果为一致。
5. 「智能体」页提问：「帮我查一下贷款 1 的状态」「贷款 10 万、年利率 6%、12 期，每月还多少」→ 观察流式输出与工具调用卡片；再问「预测一下明天股票涨跌」→ 展示越界拒答。

## 失败场景（视频必演）

- **越权审批**：用 `borrower` 账号尝试调用审批接口（或在审批页操作）→ 后端返回 403，前端弹出失败提示。
- **链未启动**：停掉 Hardhat 节点后提交申请 → 后端返回 503 并明确提示先启动链，不会假成功。
- **重复还款**：对已结清贷款再次还款 → 明确报错。
- **哈希篡改检测**：手动改 SQLite 中贷款金额后做校验 → 校验结果不一致并标红（可选演示）。

## 运行测试

```bash
# 合约测试
cd contracts && npx hardhat test

# 后端测试（假链适配器 + 临时数据库，离线可跑）
cd backend && pytest

# 前端构建
cd frontend && npm run build
```

## 常见报错

- **后端报 503「区块链节点未连接」**：Hardhat 节点没起，或合约没部署。按启动顺序重来；注意每次重启 `hardhat node` 后链状态清空，必须重新 `npm run deploy`，并删除旧的 `backend/credit.db` 重新演示，避免链下记录与链上状态不一致。
- **前端页面空白/接口 404**：后端没起在 8000 端口，或前端代理未生效；确认 `uvicorn` 在运行，刷新页面。
- **智能体报配置错误**：`backend/.env` 没填 `LLM_API_KEY` 等三项，或 key 无效；填好后重启后端。
- **端口被占用**：8545/8000/5173 被其他程序占用时，先关掉占用程序，或改端口并同步改配置（链端口改了要改 `CHAIN_RPC_URL`，后端端口改了要改 `frontend/vite.config.js` 代理）。
- **Windows 激活 venv 报错**：PowerShell 执行策略限制时，先运行 `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`。

## 目录结构

```text
blockchain-credit/
├── contracts/          # Hardhat 合约项目
│   ├── contracts/CreditLoan.sol
│   ├── scripts/deploy.js
│   └── test/CreditLoan.test.js
├── backend/            # FastAPI 后端
│   ├── app/            # 接口、模型、链适配器、智能体
│   ├── tests/          # pytest 测试
│   └── .env.example
├── frontend/           # Vue 3 前端
│   └── src/            # 页面、路由、API 封装
└── docs/
    ├── 演示与答辩要点.md
```

