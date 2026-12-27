require("@nomicfoundation/hardhat-ethers");
require("@nomicfoundation/hardhat-chai-matchers");

/** @type import('hardhat/config').HardhatUserConfig */
module.exports = {
  solidity: "0.8.24",
  networks: {
    // 本地 Hardhat 链（先运行 npm run node，再运行 npm run deploy）
    // 本地测试账号为 Hardhat 公开的确定性账号，仅用于本地演示，切勿用于真实网络。
    localhost: {
      url: "http://127.0.0.1:8545",
    },
  },
};
