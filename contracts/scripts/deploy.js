// 部署 CreditLoan 合约到本地 Hardhat 链，并把部署信息写入 deployments/local.json，
// 供后端（FastAPI）读取合约地址。用法：先 `npm run node`，再 `npm run deploy`。
const fs = require("fs");
const path = require("path");
const hre = require("hardhat");

async function main() {
  const [deployer] = await hre.ethers.getSigners();
  console.log("Deploying CreditLoan with bank account:", deployer.address);
  console.log("Network:", hre.network.name);

  const CreditLoan = await hre.ethers.getContractFactory("CreditLoan");
  const creditLoan = await CreditLoan.deploy();
  await creditLoan.waitForDeployment();

  const address = await creditLoan.getAddress();
  const bank = await creditLoan.bank();
  console.log("CreditLoan deployed to:", address);
  console.log("Bank:", bank);

  const deployment = {
    address,
    bank,
    network: hre.network.name,
    deployedAt: new Date().toISOString(),
  };

  const dir = path.join(__dirname, "..", "deployments");
  fs.mkdirSync(dir, { recursive: true });
  const file = path.join(dir, "local.json");
  fs.writeFileSync(file, JSON.stringify(deployment, null, 2) + "\n", "utf8");
  console.log("Deployment info written to:", file);
}

main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
