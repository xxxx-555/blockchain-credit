// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

/// @title CreditLoan - 商业银行信贷全流程存证合约
/// @notice 课程设计本地演示：链上只存关键状态与数据哈希（dataHash），
///         借款人隐私资料、合同原文等敏感信息保存在链下数据库中，
///         通过哈希校验保证链下数据未被篡改。
/// @dev 迁移说明：本合约只用标准 Solidity，不 import 外部库、不用 Hardhat 专有特性，
///      之后迁到 FISCO BCOS（信贷档案系统）时可直接用其 Solidity 编译器编译，
///      只需按目标 FISCO BCOS 版本对齐 pragma 并回归测试，业务逻辑不变。
/// @dev 金额单位统一为「分」（整数），避免浮点误差。例如 100000 元 = 10000000 分。
///      银行（bank）为合约部署者，后端以 bank 身份代发存证交易；
///      还款必须由借款人本人地址发起，以体现不可抵赖性。
contract CreditLoan {
    /// @notice 银行地址（合约部署者），拥有审批、放款、逾期标记、信用分更新等权限
    address public bank;

    /// @notice 贷款状态：待审批 -> 已批准 -> 还款中 -> 已结清；或待审批 -> 已拒绝；还款中 -> 已逾期
    enum Status {
        Pending, // 0 待审批
        Approved, // 1 已批准（待放款）
        Rejected, // 2 已拒绝
        Repaying, // 3 还款中（已放款）
        Settled, // 4 已结清
        Overdue // 5 已逾期
    }

    /// @notice 单笔贷款的链上存证信息
    struct Loan {
        address borrower; // 借款人地址
        uint256 principal; // 本金（分）
        uint256 totalDue; // 应还总额 = 本金 + 利息（分）
        uint256 repaidAmount; // 已还金额（分）
        bytes32 dataHash; // 链下贷款资料（申请表/合同等）的哈希存证
        Status status; // 当前状态
        bool exists; // 是否已创建（用于区分不存在的 loanId）
    }

    /// @notice loanId（链下数据库主键）=> 贷款存证
    mapping(uint256 => Loan) public loans;

    /// @notice 借款人地址 => 信用分（链上存证，后端风控模型计算后由银行写入）
    mapping(address => uint256) public creditScores;

    // ---------------- 事件（供后端监听、前端展示与审计追溯） ----------------
    event LoanCreated(uint256 indexed loanId, address indexed borrower, uint256 principal, bytes32 dataHash);
    event LoanApproved(uint256 indexed loanId);
    event LoanRejected(uint256 indexed loanId, bytes32 reasonHash);
    event Disbursed(uint256 indexed loanId, uint256 principal);
    event Repaid(uint256 indexed loanId, uint256 amount, uint256 repaidAmount);
    event LoanSettled(uint256 indexed loanId);
    event LoanOverdue(uint256 indexed loanId);
    event CreditScoreChanged(address indexed borrower, uint256 oldScore, uint256 newScore);

    constructor() {
        bank = msg.sender;
    }

    /// @notice 仅银行可调用
    modifier onlyBank() {
        require(msg.sender == bank, "only bank");
        _;
    }

    /// @notice 创建贷款存证（后端以 bank 身份代发，借款人资料哈希上链）
    /// @param loanId 链下贷款编号，全局唯一，不可重复创建
    /// @param borrower 借款人地址
    /// @param principal 本金（分），必须大于 0
    /// @param totalDue 应还总额（分），必须大于 0
    /// @param dataHash 链下贷款资料的哈希
    function createLoan(
        uint256 loanId,
        address borrower,
        uint256 principal,
        uint256 totalDue,
        bytes32 dataHash
    ) external onlyBank {
        require(!loans[loanId].exists, "loan exists");
        require(borrower != address(0), "invalid borrower");
        require(principal > 0, "invalid amount");
        require(totalDue > 0, "invalid amount");

        loans[loanId] = Loan({
            borrower: borrower,
            principal: principal,
            totalDue: totalDue,
            repaidAmount: 0,
            dataHash: dataHash,
            status: Status.Pending,
            exists: true
        });

        emit LoanCreated(loanId, borrower, principal, dataHash);
    }

    /// @notice 审批通过：Pending -> Approved
    function approveLoan(uint256 loanId) external onlyBank {
        Loan storage loan = _getExistingLoan(loanId);
        require(loan.status == Status.Pending, "invalid status");
        loan.status = Status.Approved;
        emit LoanApproved(loanId);
    }

    /// @notice 审批拒绝：Pending -> Rejected，拒绝原因以哈希形式存证（原文留链下）
    function rejectLoan(uint256 loanId, bytes32 reasonHash) external onlyBank {
        Loan storage loan = _getExistingLoan(loanId);
        require(loan.status == Status.Pending, "invalid status");
        loan.status = Status.Rejected;
        emit LoanRejected(loanId, reasonHash);
    }

    /// @notice 放款：Approved -> Repaying（实际资金划转在链下银行系统完成，链上记录放款事实）
    function disburse(uint256 loanId) external onlyBank {
        Loan storage loan = _getExistingLoan(loanId);
        require(loan.status == Status.Approved, "invalid status");
        loan.status = Status.Repaying;
        emit Disbursed(loanId, loan.principal);
    }

    /// @notice 还款：仅借款人本人可调用，支持分期还款；还清后自动结清
    /// @param amount 本期还款金额（分），必须大于 0
    function repay(uint256 loanId, uint256 amount) external {
        Loan storage loan = _getExistingLoan(loanId);
        require(msg.sender == loan.borrower, "only borrower");
        require(
            loan.status == Status.Repaying || loan.status == Status.Overdue,
            "invalid status"
        );
        require(amount > 0, "invalid amount");

        loan.repaidAmount += amount;
        emit Repaid(loanId, amount, loan.repaidAmount);

        if (loan.repaidAmount >= loan.totalDue) {
            loan.status = Status.Settled;
            emit LoanSettled(loanId);
        }
    }

    /// @notice 标记逾期：Repaying -> Overdue（逾期后借款人仍可还款直至结清）
    function markOverdue(uint256 loanId) external onlyBank {
        Loan storage loan = _getExistingLoan(loanId);
        require(loan.status == Status.Repaying, "invalid status");
        loan.status = Status.Overdue;
        emit LoanOverdue(loanId);
    }

    /// @notice 更新借款人信用分（风控模型在链下计算，银行将结果上链存证）
    function updateCreditScore(address borrower, uint256 newScore) external onlyBank {
        require(borrower != address(0), "invalid borrower");
        uint256 oldScore = creditScores[borrower];
        creditScores[borrower] = newScore;
        emit CreditScoreChanged(borrower, oldScore, newScore);
    }

    /// @notice 查询贷款存证的全部字段；loanId 不存在时 revert
    function getLoan(uint256 loanId)
        external
        view
        returns (
            address borrower,
            uint256 principal,
            uint256 totalDue,
            uint256 repaidAmount,
            bytes32 dataHash,
            Status status,
            bool exists
        )
    {
        Loan storage loan = loans[loanId];
        require(loan.exists, "loan not found");
        return (
            loan.borrower,
            loan.principal,
            loan.totalDue,
            loan.repaidAmount,
            loan.dataHash,
            loan.status,
            loan.exists
        );
    }

    /// @dev 内部辅助：取已存在的贷款，不存在则 revert
    function _getExistingLoan(uint256 loanId) internal view returns (Loan storage) {
        Loan storage loan = loans[loanId];
        require(loan.exists, "loan not found");
        return loan;
    }
}
