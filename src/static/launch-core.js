// Orynx launch core: builds a Flap launch transaction. Pure functions, no wallet access.
// The caller passes a viem build (v) so the same code runs in the browser and in tests.
export const FLAP = {
  robinhood: { chainId: 4663, hex: "0x1237", name: "Robinhood Chain", gas: "ETH", rpc: "https://rpc.mainnet.chain.robinhood.com",
    explorer: "https://robin.etherscan.io", portal: "0x26605f322f7fF986f381bB9A6e3f5DAb0bEaEb09", taxImpl: "0x7777C8743C88B3aff3cf262135beF2c8b2e83333", suffix: "7777", site: "https://flap.sh" },
  bnb: { chainId: 56, hex: "0x38", name: "BNB Chain", gas: "BNB", rpc: "https://bsc-dataseed.bnbchain.org",
    explorer: "https://bscscan.com", portal: "0xe2cE6ab80874Fa9Fa2aAE65D277Dd6B8e65C9De0", taxImpl: "0x024f18294970B5c76c0691b87f138A0317156422", suffix: "7777", site: "https://flap.sh" },
};
export const NEW_TOKEN_V6 = { type: "function", name: "newTokenV6", stateMutability: "payable", outputs: [{ name: "token", type: "address" }],
  inputs: [{ name: "params", type: "tuple", components: [
    { name: "name", type: "string" }, { name: "symbol", type: "string" }, { name: "meta", type: "string" },
    { name: "dexThresh", type: "uint8" }, { name: "salt", type: "bytes32" }, { name: "migratorType", type: "uint8" },
    { name: "quoteToken", type: "address" }, { name: "quoteAmt", type: "uint256" }, { name: "beneficiary", type: "address" },
    { name: "permitData", type: "bytes" }, { name: "extensionID", type: "bytes32" }, { name: "extensionData", type: "bytes" },
    { name: "dexId", type: "uint8" }, { name: "lpFeeProfile", type: "uint8" }, { name: "buyTaxRate", type: "uint16" },
    { name: "sellTaxRate", type: "uint16" }, { name: "taxDuration", type: "uint64" }, { name: "antiFarmerDuration", type: "uint64" },
    { name: "mktBps", type: "uint16" }, { name: "deflationBps", type: "uint16" }, { name: "dividendBps", type: "uint16" },
    { name: "lpBps", type: "uint16" }, { name: "minimumShareBalance", type: "uint256" }, { name: "dividendToken", type: "address" },
    { name: "commissionReceiver", type: "address" }, { name: "tokenVersion", type: "uint8" } ] }] };
const ZERO = "0x0000000000000000000000000000000000000000";
const ZERO32 = "0x" + "0".repeat(64);
export const TAX_BPS = 100; // 1% on buys and sells, paid to the creator's wallet

// CREATE2 vanity salt: Flap only accepts token addresses ending in its suffix
export function mineSalt(v, cfg, seed) {
  const bytecode = "0x3d602d80600a3d3981f3363d3d373d3d3d363d73" + cfg.taxImpl.slice(2).toLowerCase() + "5af43d82803e903d91602b57fd5bf3";
  const predict = (s) => v.getContractAddress({ from: cfg.portal, salt: v.toBytes(s), bytecode, opcode: "CREATE2" });
  let salt = v.keccak256(v.toHex(seed));
  for (let i = 0; i < 2000000; i++) { const a = predict(salt); if (a.toLowerCase().endsWith(cfg.suffix)) return { salt, token: a }; salt = v.keccak256(salt); }
  throw new Error("Could not find a token address. Try again.");
}
export function cleanName(s, max) { return String(s || "").replace(/[\u0000-\u001f]/g, "").trim().slice(0, max); }
export function cleanTicker(s) { return String(s || "").replace(/^\$/, "").replace(/[^A-Za-z0-9]/g, "").toUpperCase().slice(0, 10); }

// opts: { chain, name, ticker, metaCid, creator, firstBuyWei (bigint), commission (address or ""), seed }
export function buildFlapLaunch(v, opts) {
  const cfg = FLAP[opts.chain]; if (!cfg) throw new Error("This chain is not supported for Flap launches.");
  const name = cleanName(opts.name, 32), symbol = cleanTicker(opts.ticker);
  if (!name || !symbol) throw new Error("Pick a name and ticker first.");
  if (!/^baf[a-z2-7]{20,}$/.test(opts.metaCid || "")) throw new Error("Token details were not uploaded. Try again.");
  if (!/^0x[0-9a-fA-F]{40}$/.test(opts.creator || "")) throw new Error("Connect a wallet first.");
  const commission = /^0x[0-9a-fA-F]{40}$/.test(opts.commission || "") ? opts.commission : ZERO;
  const quoteAmt = typeof opts.firstBuyWei === "bigint" && opts.firstBuyWei > 0n ? opts.firstBuyWei : 0n;
  const { salt, token } = mineSalt(v, cfg, opts.seed || (opts.creator + Date.now() + Math.random()));
  const params = { name, symbol, meta: opts.metaCid, dexThresh: 1, salt, migratorType: 1, quoteToken: ZERO, quoteAmt, beneficiary: opts.creator,
    permitData: "0x", extensionID: ZERO32, extensionData: "0x", dexId: 0, lpFeeProfile: 0, buyTaxRate: TAX_BPS, sellTaxRate: TAX_BPS,
    taxDuration: 3153600000n, antiFarmerDuration: 0n, mktBps: 10000, deflationBps: 0, dividendBps: 0, lpBps: 0, minimumShareBalance: 0n,
    dividendToken: ZERO, commissionReceiver: commission, tokenVersion: 6 };
  const data = v.encodeFunctionData({ abi: [NEW_TOKEN_V6], functionName: "newTokenV6", args: [params] });
  return { to: cfg.portal, data, value: quoteAmt, token, chainId: cfg.chainId, params };
}
