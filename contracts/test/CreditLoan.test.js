const { expect } = require("chai");
const { ethers } = require("hardhat");

// 状态枚举序号，与合约 Status 一一对应
const Status = {
  Pending: 0n,
  Approved: 1n,
  Rejected: 2n,
  Repaying: 3n,
  Settled: 4n,
  Overdue: 5n,
};

// 金额单位为「分」：本金 100000 元，应还总额 105000 元（含利息）
const PRINCIPAL = 10000000n;
const TOTAL_DUE = 10500000n;
const DATA_HASH = ethers.keccak256(ethers.toUtf8Bytes("loan-application-1"));
const REASON_HASH = ethers.keccak256(ethers.toUtf8Bytes("insufficient-credit"));

describe("CreditLoan", function () {
  let creditLoan;
  let bank; // 部署者 = 银行
  let borrower; // 借款人
  let other; // 无关第三方

  beforeEach(async function () {
    [bank, borrower, other] = await ethers.getSigners();
    const CreditLoan = await ethers.getContractFactory("CreditLoan");
    creditLoan = await CreditLoan.deploy();
    await creditLoan.waitForDeployment();
  });

  // 辅助：以 bank 身份创建一笔待审批贷款
  async function createLoan(loanId = 1n) {
    return creditLoan.createLoan(loanId, borrower.address, PRINCIPAL, TOTAL_DUE, DATA_HASH);
  }

  // 辅助：创建 -> 批准 -> 放款，进入还款中状态
  async function createRepayingLoan(loanId = 1n) {
    await createLoan(loanId);
    await creditLoan.approveLoan(loanId);
    await creditLoan.disburse(loanId);
  }

  describe("部署与创建", function () {
    it("部署者即为 bank", async function () {
      expect(await creditLoan.bank()).to.equal(bank.address);
    });

    it("创建贷款：状态为 Pending 并发出 LoanCreated 事件", async function () {
      await expect(createLoan(1n))
        .to.emit(creditLoan, "LoanCreated")
        .withArgs(1n, borrower.address, PRINCIPAL, DATA_HASH);

      const loan = await creditLoan.getLoan(1n);
      expect(loan.borrower).to.equal(borrower.address);
      expect(loan.principal).to.equal(PRINCIPAL);
      expect(loan.totalDue).to.equal(TOTAL_DUE);
      expect(loan.repaidAmount).to.equal(0n);
      expect(loan.dataHash).to.equal(DATA_HASH);
      expect(loan.status).to.equal(Status.Pending);
      expect(loan.exists).to.equal(true);
    });

    it("查询不存在的贷款 revert loan not found", async function () {
      await expect(creditLoan.getLoan(999n)).to.be.revertedWith("loan not found");
    });

    it("金额为 0 时创建 revert", async function () {
      await expect(
        creditLoan.createLoan(1n, borrower.address, 0n, TOTAL_DUE, DATA_HASH)
      ).to.be.revertedWith("invalid amount");
      await expect(
        creditLoan.createLoan(1n, borrower.address, PRINCIPAL, 0n, DATA_HASH)
      ).to.be.revertedWith("invalid amount");
    });
  });

  describe("完整流程：创建 -> 批准 -> 放款 -> 分期还款 -> 结清", function () {
    it("走完整个生命周期并发出对应事件", async function () {
      await createLoan(1n);

      await expect(creditLoan.approveLoan(1n))
        .to.emit(creditLoan, "LoanApproved")
        .withArgs(1n);
      expect((await creditLoan.getLoan(1n)).status).to.equal(Status.Approved);

      await expect(creditLoan.disburse(1n))
        .to.emit(creditLoan, "Disbursed")
        .withArgs(1n, PRINCIPAL);
      expect((await creditLoan.getLoan(1n)).status).to.equal(Status.Repaying);

      // 第一期还款 50000 元，未结清
      const first = 5000000n;
      await expect(creditLoan.connect(borrower).repay(1n, first))
        .to.emit(creditLoan, "Repaid")
        .withArgs(1n, first, first);
      let loan = await creditLoan.getLoan(1n);
      expect(loan.repaidAmount).to.equal(first);
      expect(loan.status).to.equal(Status.Repaying);

      // 第二期还清剩余 55000 元，自动结清
      const second = TOTAL_DUE - first;
      await expect(creditLoan.connect(borrower).repay(1n, second))
        .to.emit(creditLoan, "Repaid")
        .withArgs(1n, second, TOTAL_DUE)
        .and.to.emit(creditLoan, "LoanSettled")
        .withArgs(1n);
      loan = await creditLoan.getLoan(1n);
      expect(loan.repaidAmount).to.equal(TOTAL_DUE);
      expect(loan.status).to.equal(Status.Settled);
    });
  });

  describe("拒绝流程", function () {
    it("Pending 可被拒绝并发出 LoanRejected 事件", async function () {
      await createLoan(1n);
      await expect(creditLoan.rejectLoan(1n, REASON_HASH))
        .to.emit(creditLoan, "LoanRejected")
        .withArgs(1n, REASON_HASH);
      expect((await creditLoan.getLoan(1n)).status).to.equal(Status.Rejected);
    });

    it("已拒绝的贷款不能再批准或放款", async function () {
      await createLoan(1n);
      await creditLoan.rejectLoan(1n, REASON_HASH);
      await expect(creditLoan.approveLoan(1n)).to.be.revertedWith("invalid status");
      await expect(creditLoan.disburse(1n)).to.be.revertedWith("invalid status");
    });
  });

  describe("越权 revert", function () {
    it("非 bank 不能创建贷款", async function () {
      await expect(
        creditLoan.connect(other).createLoan(1n, borrower.address, PRINCIPAL, TOTAL_DUE, DATA_HASH)
      ).to.be.revertedWith("only bank");
    });

    it("非 bank 不能审批（批准/拒绝）", async function () {
      await createLoan(1n);
      await expect(creditLoan.connect(other).approveLoan(1n)).to.be.revertedWith("only bank");
      await expect(creditLoan.connect(borrower).approveLoan(1n)).to.be.revertedWith("only bank");
      await expect(
        creditLoan.connect(other).rejectLoan(1n, REASON_HASH)
      ).to.be.revertedWith("only bank");
    });

    it("非 bank 不能放款、标记逾期、更新信用分", async function () {
      await createRepayingLoan(1n);
      await expect(creditLoan.connect(other).disburse(1n)).to.be.revertedWith("only bank");
      await expect(creditLoan.connect(other).markOverdue(1n)).to.be.revertedWith("only bank");
      await expect(
        creditLoan.connect(other).updateCreditScore(borrower.address, 700n)
      ).to.be.revertedWith("only bank");
    });

    it("非借款人本人不能还款（bank 与第三方均不行）", async function () {
      await createRepayingLoan(1n);
      await expect(creditLoan.connect(other).repay(1n, 1000n)).to.be.revertedWith("only borrower");
      await expect(creditLoan.connect(bank).repay(1n, 1000n)).to.be.revertedWith("only borrower");
    });
  });

  describe("状态错误 revert", function () {
    it("未批准不能放款（Pending 直接 disburse）", async function () {
      await createLoan(1n);
      await expect(creditLoan.disburse(1n)).to.be.revertedWith("invalid status");
    });

    it("重复创建同一 loanId revert loan exists", async function () {
      await createLoan(1n);
      await expect(createLoan(1n)).to.be.revertedWith("loan exists");
    });

    it("未放款不能还款（Pending / Approved 状态）", async function () {
      await createLoan(1n);
      await expect(creditLoan.connect(borrower).repay(1n, 1000n)).to.be.revertedWith(
        "invalid status"
      );
      await creditLoan.approveLoan(1n);
      await expect(creditLoan.connect(borrower).repay(1n, 1000n)).to.be.revertedWith(
        "invalid status"
      );
    });

    it("结清后再还款 revert invalid status", async function () {
      await createRepayingLoan(1n);
      await creditLoan.connect(borrower).repay(1n, TOTAL_DUE);
      expect((await creditLoan.getLoan(1n)).status).to.equal(Status.Settled);
      await expect(creditLoan.connect(borrower).repay(1n, 1000n)).to.be.revertedWith(
        "invalid status"
      );
    });

    it("还款金额为 0 revert", async function () {
      await createRepayingLoan(1n);
      await expect(creditLoan.connect(borrower).repay(1n, 0n)).to.be.revertedWith(
        "invalid amount"
      );
    });

    it("对不存在的贷款操作 revert loan not found", async function () {
      await expect(creditLoan.approveLoan(999n)).to.be.revertedWith("loan not found");
      await expect(creditLoan.disburse(999n)).to.be.revertedWith("loan not found");
      await expect(creditLoan.markOverdue(999n)).to.be.revertedWith("loan not found");
    });
  });

  describe("逾期标记", function () {
    it("Repaying 可标记为 Overdue 并发出 LoanOverdue 事件", async function () {
      await createRepayingLoan(1n);
      await expect(creditLoan.markOverdue(1n))
        .to.emit(creditLoan, "LoanOverdue")
        .withArgs(1n);
      expect((await creditLoan.getLoan(1n)).status).to.equal(Status.Overdue);
    });

    it("逾期后仍可还款并结清", async function () {
      await createRepayingLoan(1n);
      await creditLoan.markOverdue(1n);
      await expect(creditLoan.connect(borrower).repay(1n, TOTAL_DUE))
        .to.emit(creditLoan, "LoanSettled")
        .withArgs(1n);
      expect((await creditLoan.getLoan(1n)).status).to.equal(Status.Settled);
    });

    it("非 Repaying 状态不能标记逾期", async function () {
      await createLoan(1n);
      await expect(creditLoan.markOverdue(1n)).to.be.revertedWith("invalid status");
    });
  });

  describe("信用分更新", function () {
    it("bank 更新信用分并发出 CreditScoreChanged 事件（含旧分）", async function () {
      expect(await creditLoan.creditScores(borrower.address)).to.equal(0n);

      await expect(creditLoan.updateCreditScore(borrower.address, 650n))
        .to.emit(creditLoan, "CreditScoreChanged")
        .withArgs(borrower.address, 0n, 650n);
      expect(await creditLoan.creditScores(borrower.address)).to.equal(650n);

      await expect(creditLoan.updateCreditScore(borrower.address, 720n))
        .to.emit(creditLoan, "CreditScoreChanged")
        .withArgs(borrower.address, 650n, 720n);
      expect(await creditLoan.creditScores(borrower.address)).to.equal(720n);
    });
  });
});
