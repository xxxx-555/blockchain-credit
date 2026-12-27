"""链服务抽象：业务层只依赖 ChainService 接口，不渗入任何一条链的专有细节。

- HardhatAdapter：当前课设实现（Hardhat 本地节点 + CreditLoan 合约，web3.py）。
- FiscoBcosAdapter：后续迁移至 FISCO BCOS 联盟链迁移占位，
  方法签名与接口一致，调用即抛 NotImplementedError，绝不假成功；
  迁移时在此接入 FISCO BCOS SDK 即可，业务层无需改动。
- FakeChainAdapter：内存假链，仅供测试注入，生产代码绝不自动启用。
- 链不可用（节点没起 / 合约没部署 / 私钥缺失）时抛 ChainUnavailable，
  路由层转成 503，绝不假成功、绝不落假交易。
"""
import hashlib
import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from .config import CONTRACTS_DIR, Settings
from .services import normalize_hash

logger = logging.getLogger(__name__)

CHAIN_UNAVAILABLE_MSG = "区块链节点未连接，请先启动 Hardhat 节点并部署合约"


class ChainUnavailable(Exception):
    """链不可用，detail 为可直接展示给用户的中文说明。"""


@dataclass
class ChainTxResult:
    tx_hash: str
    block_number: int | None
    from_address: str | None
    to_address: str | None
    event_name: str | None = None


@dataclass
class OnchainLoan:
    borrower: str | None
    principal_cents: int
    total_due_cents: int
    repaid_cents: int
    data_hash: str | None  # 0x 前缀小写
    status: int
    exists: bool


class ChainService(Protocol):
    """链服务接口（Protocol）。写操作返回交易结果，读操作返回链上贷款。

    换链（Hardhat -> FISCO BCOS）时只需新增一个实现本接口的适配器。
    """

    def borrower_address(self) -> str: ...
    def bank_address(self) -> str: ...
    def create_loan(self, loan_id: int, borrower: str, principal_cents: int,
                    total_due_cents: int, data_hash: str) -> ChainTxResult: ...
    def approve_loan(self, loan_id: int) -> ChainTxResult: ...
    def reject_loan(self, loan_id: int, reason_hash: str) -> ChainTxResult: ...
    def disburse(self, loan_id: int) -> ChainTxResult: ...
    def repay(self, loan_id: int, amount_cents: int) -> ChainTxResult: ...
    def mark_overdue(self, loan_id: int) -> ChainTxResult: ...
    def update_credit_score(self, borrower: str, score: int) -> ChainTxResult: ...
    def get_loan(self, loan_id: int) -> OnchainLoan: ...


# 内置最小 ABI：读不到 contracts 的 artifact 时兜底（与合约接口约定一致）
MINIMAL_ABI = [
    {"type": "function", "name": "createLoan", "stateMutability": "nonpayable",
     "inputs": [{"name": "loanId", "type": "uint256"}, {"name": "borrower", "type": "address"},
                {"name": "principalCents", "type": "uint256"},
                {"name": "totalDueCents", "type": "uint256"}, {"name": "dataHash", "type": "bytes32"}],
     "outputs": []},
    {"type": "function", "name": "approveLoan", "stateMutability": "nonpayable",
     "inputs": [{"name": "loanId", "type": "uint256"}], "outputs": []},
    {"type": "function", "name": "rejectLoan", "stateMutability": "nonpayable",
     "inputs": [{"name": "loanId", "type": "uint256"}, {"name": "reasonHash", "type": "bytes32"}],
     "outputs": []},
    {"type": "function", "name": "disburse", "stateMutability": "nonpayable",
     "inputs": [{"name": "loanId", "type": "uint256"}], "outputs": []},
    {"type": "function", "name": "repay", "stateMutability": "nonpayable",
     "inputs": [{"name": "loanId", "type": "uint256"}, {"name": "amountCents", "type": "uint256"}],
     "outputs": []},
    {"type": "function", "name": "markOverdue", "stateMutability": "nonpayable",
     "inputs": [{"name": "loanId", "type": "uint256"}], "outputs": []},
    {"type": "function", "name": "updateCreditScore", "stateMutability": "nonpayable",
     "inputs": [{"name": "borrower", "type": "address"}, {"name": "score", "type": "uint256"}],
     "outputs": []},
    {"type": "function", "name": "getLoan", "stateMutability": "view",
     "inputs": [{"name": "loanId", "type": "uint256"}],
     "outputs": [{"name": "borrower", "type": "address"}, {"name": "principal", "type": "uint256"},
                 {"name": "totalDue", "type": "uint256"}, {"name": "repaidAmount", "type": "uint256"},
                 {"name": "dataHash", "type": "bytes32"}, {"name": "status", "type": "uint8"},
                 {"name": "exists", "type": "bool"}]},
    {"type": "event", "name": "LoanCreated", "anonymous": False,
     "inputs": [{"name": "loanId", "type": "uint256", "indexed": True},
                {"name": "borrower", "type": "address", "indexed": True},
                {"name": "principalCents", "type": "uint256", "indexed": False},
                {"name": "dataHash", "type": "bytes32", "indexed": False}]},
    {"type": "event", "name": "LoanApproved", "anonymous": False,
     "inputs": [{"name": "loanId", "type": "uint256", "indexed": True}]},
    {"type": "event", "name": "LoanRejected", "anonymous": False,
     "inputs": [{"name": "loanId", "type": "uint256", "indexed": True},
                {"name": "reasonHash", "type": "bytes32", "indexed": False}]},
    {"type": "event", "name": "Disbursed", "anonymous": False,
     "inputs": [{"name": "loanId", "type": "uint256", "indexed": True},
                {"name": "principal", "type": "uint256", "indexed": False}]},
    {"type": "event", "name": "Repaid", "anonymous": False,
     "inputs": [{"name": "loanId", "type": "uint256", "indexed": True},
                {"name": "amount", "type": "uint256", "indexed": False},
                {"name": "repaidAmount", "type": "uint256", "indexed": False}]},
    {"type": "event", "name": "LoanSettled", "anonymous": False,
     "inputs": [{"name": "loanId", "type": "uint256", "indexed": True}]},
    {"type": "event", "name": "LoanOverdue", "anonymous": False,
     "inputs": [{"name": "loanId", "type": "uint256", "indexed": True}]},
    {"type": "event", "name": "CreditScoreChanged", "anonymous": False,
     "inputs": [{"name": "borrower", "type": "address", "indexed": True},
                {"name": "oldScore", "type": "uint256", "indexed": False},
                {"name": "newScore", "type": "uint256", "indexed": False}]},
]

# action -> 期望事件名（解析回执日志时用，解析不到也不影响主流程）
_ACTION_EVENTS = {
    "createLoan": "LoanCreated",
    "approveLoan": "LoanApproved",
    "rejectLoan": "LoanRejected",
    "disburse": "Disbursed",
    "repay": "Repaid",
    "markOverdue": "LoanOverdue",
    "updateCreditScore": "CreditScoreChanged",
}


def _load_abi() -> list:
    artifact = CONTRACTS_DIR / "artifacts" / "contracts" / "CreditLoan.sol" / "CreditLoan.json"
    try:
        data = json.loads(Path(artifact).read_text(encoding="utf-8"))
        if isinstance(data.get("abi"), list) and data["abi"]:
            return data["abi"]
    except (OSError, ValueError, AttributeError):
        pass
    return MINIMAL_ABI


def _load_deployed_address() -> str:
    deployment = CONTRACTS_DIR / "deployments" / "local.json"
    try:
        data = json.loads(Path(deployment).read_text(encoding="utf-8"))
        return data.get("address") or data.get("contractAddress") or ""
    except (OSError, ValueError, AttributeError):
        return ""


class HardhatAdapter:
    """Hardhat 真实链适配器（ChainService 的当前实现）。

    签名分工（演示约定）：createLoan/approveLoan/rejectLoan/disburse/
    markOverdue/updateCreditScore 由银行账号（BANK_PRIVATE_KEY）签名，
    repay 由借款人账号（BORROWER_PRIVATE_KEY）签名。
    """

    def __init__(self, settings: Settings):
        self.settings = settings
        self._w3 = None
        self._contract = None

    # ---------- 内部工具 ----------
    def _account(self, private_key: str, role_name: str):
        if not private_key:
            raise ChainUnavailable(f"未配置{role_name}私钥，无法上链（见 backend/.env.example）")
        from eth_account import Account

        try:
            return Account.from_key(private_key)
        except Exception as exc:
            raise ChainUnavailable(f"{role_name}私钥格式不正确，无法上链") from exc

    def borrower_address(self) -> str:
        return self._account(self.settings.borrower_private_key, "借款人").address

    def bank_address(self) -> str:
        return self._account(self.settings.bank_private_key, "银行").address

    def _connect(self):
        """惰性连接并做可用性检查；任何一步失败都抛 ChainUnavailable。"""
        if self._contract is not None:
            return self._w3, self._contract
        from web3 import Web3

        w3 = Web3(Web3.HTTPProvider(self.settings.chain_rpc_url, request_kwargs={"timeout": 5}))
        try:
            connected = w3.is_connected()
        except Exception:
            connected = False
        if not connected:
            raise ChainUnavailable(CHAIN_UNAVAILABLE_MSG)
        address = self.settings.contract_address or _load_deployed_address()
        if not address:
            raise ChainUnavailable(
                "合约地址未配置：请部署合约后设置 CONTRACT_ADDRESS，"
                "或确认 ../contracts/deployments/local.json 存在"
            )
        try:
            checksum = Web3.to_checksum_address(address)
            code = w3.eth.get_code(checksum)
        except Exception as exc:
            raise ChainUnavailable(CHAIN_UNAVAILABLE_MSG) from exc
        if not code or code == b"\x00":
            raise ChainUnavailable("合约未部署到该地址，请先部署 CreditLoan 合约")
        self._w3 = w3
        self._contract = w3.eth.contract(address=checksum, abi=_load_abi())
        return self._w3, self._contract

    def _send(self, action: str, fn, account) -> ChainTxResult:
        w3, contract = self._connect()
        try:
            tx = fn.build_transaction(
                {
                    "from": account.address,
                    "nonce": w3.eth.get_transaction_count(account.address),
                    "chainId": w3.eth.chain_id,
                }
            )
            signed = w3.eth.account.sign_transaction(tx, account.key)
            raw = getattr(signed, "raw_transaction", None) or signed.rawTransaction
            tx_hash = w3.eth.send_raw_transaction(raw)
            receipt = w3.eth.wait_for_transaction_receipt(tx_hash, timeout=60)
        except ChainUnavailable:
            raise
        except Exception as exc:
            logger.warning("链上交易 %s 失败: %s", action, exc)
            raise ChainUnavailable(f"链上交易失败（{action}）：{exc}") from exc
        if receipt.get("status") != 1:
            raise ChainUnavailable(f"链上交易被合约拒绝（{action}），请检查贷款状态")
        raw_hash = tx_hash.hex() if hasattr(tx_hash, "hex") else str(tx_hash)
        return ChainTxResult(
            # web3.py 新版 HexBytes.hex() 不带 0x 前缀，统一补上
            tx_hash=raw_hash if raw_hash.startswith("0x") else "0x" + raw_hash,
            block_number=receipt.get("blockNumber"),
            from_address=account.address,
            to_address=contract.address,
            event_name=self._parse_event(contract, receipt, action),
        )

    @staticmethod
    def _parse_event(contract, receipt, action: str) -> str | None:
        expected = _ACTION_EVENTS.get(action)
        if not expected:
            return None
        try:
            logs = getattr(contract.events, expected)().process_receipt(receipt)
            if logs:
                return expected
        except Exception:
            pass
        return expected  # 交易已成功，事件名按约定记录

    @staticmethod
    def _bytes32(hex_hash: str) -> bytes:
        return bytes.fromhex(hex_hash.removeprefix("0x"))

    # ---------- 写操作 ----------
    def create_loan(self, loan_id, borrower, principal_cents, total_due_cents, data_hash):
        _, contract = self._connect()
        account = self._account(self.settings.bank_private_key, "银行")
        fn = contract.functions.createLoan(
            loan_id, borrower, principal_cents, total_due_cents, self._bytes32(data_hash)
        )
        return self._send("createLoan", fn, account)

    def approve_loan(self, loan_id):
        _, contract = self._connect()
        account = self._account(self.settings.bank_private_key, "银行")
        return self._send("approveLoan", contract.functions.approveLoan(loan_id), account)

    def reject_loan(self, loan_id, reason_hash):
        _, contract = self._connect()
        account = self._account(self.settings.bank_private_key, "银行")
        fn = contract.functions.rejectLoan(loan_id, self._bytes32(reason_hash))
        return self._send("rejectLoan", fn, account)

    def disburse(self, loan_id):
        _, contract = self._connect()
        account = self._account(self.settings.bank_private_key, "银行")
        return self._send("disburse", contract.functions.disburse(loan_id), account)

    def repay(self, loan_id, amount_cents):
        _, contract = self._connect()
        account = self._account(self.settings.borrower_private_key, "借款人")
        fn = contract.functions.repay(loan_id, amount_cents)
        return self._send("repay", fn, account)

    def mark_overdue(self, loan_id):
        _, contract = self._connect()
        account = self._account(self.settings.bank_private_key, "银行")
        return self._send("markOverdue", contract.functions.markOverdue(loan_id), account)

    def update_credit_score(self, borrower, score):
        _, contract = self._connect()
        account = self._account(self.settings.bank_private_key, "银行")
        fn = contract.functions.updateCreditScore(borrower, score)
        return self._send("updateCreditScore", fn, account)

    # ---------- 读操作 ----------
    def get_loan(self, loan_id) -> OnchainLoan:
        _, contract = self._connect()
        try:
            borrower, principal, total_due, repaid, data_hash, status, exists = (
                contract.functions.getLoan(loan_id).call()
            )
        except Exception as exc:
            if "loan not found" in str(exc):
                return OnchainLoan(None, 0, 0, 0, None, 0, False)
            raise ChainUnavailable(f"读取链上贷款失败：{exc}") from exc
        hash_hex = data_hash.hex() if hasattr(data_hash, "hex") else str(data_hash)
        return OnchainLoan(
            borrower=borrower,
            principal_cents=int(principal),
            total_due_cents=int(total_due),
            repaid_cents=int(repaid),
            data_hash=normalize_hash(hash_hex),
            status=int(status),
            exists=bool(exists),
        )


class FiscoBcosAdapter:
    """FISCO BCOS 适配器占位（迁移预留）。

    签名与 ChainService 接口完全一致；迁移时在此接入 FISCO BCOS
    Python SDK / WeBASE 接口实现各方法。当前调用任何方法都抛
    NotImplementedError，绝不返回假交易、绝不假成功。
    """

    _MSG = "FiscoBcosAdapter 为迁移预留，尚未实现：请在生产阶段接入 FISCO BCOS SDK"

    def borrower_address(self) -> str:
        raise NotImplementedError(self._MSG)

    def bank_address(self) -> str:
        raise NotImplementedError(self._MSG)

    def create_loan(self, loan_id, borrower, principal_cents, total_due_cents, data_hash):
        raise NotImplementedError(self._MSG)

    def approve_loan(self, loan_id):
        raise NotImplementedError(self._MSG)

    def reject_loan(self, loan_id, reason_hash):
        raise NotImplementedError(self._MSG)

    def disburse(self, loan_id):
        raise NotImplementedError(self._MSG)

    def repay(self, loan_id, amount_cents):
        raise NotImplementedError(self._MSG)

    def mark_overdue(self, loan_id):
        raise NotImplementedError(self._MSG)

    def update_credit_score(self, borrower, score):
        raise NotImplementedError(self._MSG)

    def get_loan(self, loan_id):
        raise NotImplementedError(self._MSG)


# 兼容别名（旧命名）
ChainAdapter = ChainService
Web3ChainAdapter = HardhatAdapter


class FakeChainAdapter:
    """内存假链：仅测试注入，模拟合约状态与交易回执。"""

    BANK = "0xf39Fd6e51aad88F6F4ce6aB8827279cffFb92266"
    BORROWER = "0x70997970C51812dc3A010C7d01b50e0d17dc79C8"
    CONTRACT = "0x5FbDB2315678afecb367f032d93F642f64180aa3"

    def __init__(self):
        self.loans: dict[int, OnchainLoan] = {}
        self.credit_scores: dict[str, int] = {}
        self._block = 0
        self._counter = 0

    def borrower_address(self) -> str:
        return self.BORROWER

    def bank_address(self) -> str:
        return self.BANK

    def _tx(self, action: str, from_address: str) -> ChainTxResult:
        self._block += 1
        self._counter += 1
        digest = hashlib.sha256(f"fake-{action}-{self._counter}".encode()).hexdigest()
        return ChainTxResult(
            tx_hash="0x" + digest,
            block_number=self._block,
            from_address=from_address,
            to_address=self.CONTRACT,
            event_name=_ACTION_EVENTS.get(action),
        )

    def _require(self, loan_id: int) -> OnchainLoan:
        loan = self.loans.get(loan_id)
        if loan is None or not loan.exists:
            raise ChainUnavailable(f"链上不存在贷款 {loan_id}")
        return loan

    def create_loan(self, loan_id, borrower, principal_cents, total_due_cents, data_hash):
        self.loans[loan_id] = OnchainLoan(
            borrower=borrower, principal_cents=principal_cents,
            total_due_cents=total_due_cents, repaid_cents=0,
            data_hash=normalize_hash(data_hash), status=0, exists=True,
        )
        return self._tx("createLoan", self.BANK)

    def approve_loan(self, loan_id):
        self._require(loan_id).status = 1
        return self._tx("approveLoan", self.BANK)

    def reject_loan(self, loan_id, reason_hash):
        self._require(loan_id).status = 2
        return self._tx("rejectLoan", self.BANK)

    def disburse(self, loan_id):
        self._require(loan_id).status = 3
        return self._tx("disburse", self.BANK)

    def repay(self, loan_id, amount_cents):
        loan = self._require(loan_id)
        loan.repaid_cents += amount_cents
        if loan.repaid_cents >= loan.total_due_cents:
            loan.status = 4
        return self._tx("repay", self.BORROWER)

    def mark_overdue(self, loan_id):
        self._require(loan_id).status = 5
        return self._tx("markOverdue", self.BANK)

    def update_credit_score(self, borrower, score):
        self.credit_scores[borrower] = score
        return self._tx("updateCreditScore", self.BANK)

    def get_loan(self, loan_id) -> OnchainLoan:
        loan = self.loans.get(loan_id)
        if loan is None:
            return OnchainLoan(None, 0, 0, 0, None, 0, False)
        return loan
