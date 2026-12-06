// One wallet for the launch panel and the portfolio: connect once, reuse it everywhere.
// The wallet always belongs to the user. Orynx never sees a private key and never moves funds on its own:
// every transfer is built here and signed by the user in their own wallet.
import { FLAP } from "/launch-core.js?v=1";

const KIND_KEY = "orynx_wallet_kind";
const S = { kind: "", eth: null, address: "", privy: null };
const subs = new Set();
const emit = () => subs.forEach((f) => { try { f(current()); } catch (_) {} });

let conf = null;
export async function config() {
  if (conf) return conf;
  try { const r = await fetch("/api/launch/config"); conf = r.ok ? await r.json() : {}; } catch (_) { conf = {}; }
  return conf;
}

export const chainOf = (c) => ({ id: c.chainId, name: c.name, network: c.name.toLowerCase().replace(/\s+/g, "-"),
  nativeCurrency: { name: c.gas, symbol: c.gas, decimals: 18 }, rpcUrls: { default: { http: [c.rpc] }, public: { http: [c.rpc] } },
  blockExplorers: { default: { name: "Explorer", url: c.explorer } } });

export function current() { return { kind: S.kind, address: S.address, connected: !!(S.eth && S.address), canExport: S.kind === "privy" }; }
export function onChange(f) { subs.add(f); return () => subs.delete(f); }
export const short = (a) => a ? a.slice(0, 6) + "…" + a.slice(-4) : "";
export const label = (k) => ({ privy: "Email wallet", injected: "Browser wallet", wc: "WalletConnect" }[k] || "Wallet");

// Other wallet screens (Privy, WalletConnect) are drawn on the page: a modal <dialog> would cover them and block taps
export async function aside(fn) {
  const open = [...document.querySelectorAll("dialog[open]")];
  open.forEach((d) => d.close());
  try { return await fn(); } finally { open.forEach((d) => { if (!d.open) d.showModal(); }); }
}

async function viaPrivy(first) {
  const c = await config();
  if (!c.privy_app_id) throw new Error("Email sign in isn't set up yet.");
  const { loadPrivy } = await import("/privy.js?v=2");
  const list = Object.values(FLAP);
  const order = first ? [first, ...list.filter((x) => x !== first)] : list;
  S.privy = await loadPrivy(c.privy_app_id, order.map(chainOf));
  return aside(() => S.privy.provider());
}

// kind: "privy" for email sign in, anything else for the browser wallet or WalletConnect
export async function connect(kind, chain) {
  if (S.eth && S.address && (kind === S.kind || (kind !== "privy" && S.kind !== "privy"))) return S.eth;
  let eth, k;
  if (kind === "privy") { eth = await viaPrivy(chain); k = "privy"; }
  else {
    k = window.ethereum ? "injected" : "wc";
    eth = k === "injected" ? window.ethereum : await aside(() => window.orynxLaunch.provider());
  }
  const [a] = await eth.request({ method: "eth_requestAccounts" });
  if (!a) throw new Error("No account found in your wallet.");
  S.kind = k; S.eth = eth; S.address = a;
  try { localStorage.setItem(KIND_KEY, k); } catch (_) {}
  if (eth.on && !eth.__orynx) {
    eth.__orynx = 1;
    eth.on("accountsChanged", (acc) => { S.address = (acc && acc[0]) || ""; if (!S.address) S.eth = null; emit(); });
    eth.on("disconnect", () => { S.eth = null; S.address = ""; emit(); });
  }
  emit();
  return eth;
}

// quiet reconnect for a browser wallet that already approved this site (no popup)
export async function restore() {
  let k = ""; try { k = localStorage.getItem(KIND_KEY) || ""; } catch (_) {}
  if (k !== "injected" || !window.ethereum || S.eth) return current();
  try {
    const [a] = await window.ethereum.request({ method: "eth_accounts" });
    if (a) { S.kind = "injected"; S.eth = window.ethereum; S.address = a; emit(); }
  } catch (_) {}
  return current();
}

export async function disconnect() {
  try { if (S.kind === "privy" && S.privy) await S.privy.logout(); } catch (_) {}
  try { if (S.kind === "wc" && S.eth && S.eth.disconnect) await S.eth.disconnect(); } catch (_) {}
  S.kind = ""; S.eth = null; S.address = "";
  try { localStorage.removeItem(KIND_KEY); } catch (_) {}
  emit();
}

export async function exportKey() {
  if (S.kind !== "privy" || !S.privy) throw new Error("Only an email wallet can be exported here. A browser wallet keeps its own export option.");
  return aside(() => S.privy.exportWallet());
}

export async function useChain(cfg) {
  const eth = S.eth; if (!eth) throw new Error("Connect a wallet first.");
  const cur = await eth.request({ method: "eth_chainId" });
  if (parseInt(cur, 16) === cfg.chainId) return;
  try { await aside(() => eth.request({ method: "wallet_switchEthereumChain", params: [{ chainId: cfg.hex }] })); }
  catch (e) {
    if (e && (e.code === 4902 || /unrecognized|not added|unknown chain/i.test(e.message || ""))) {
      await eth.request({ method: "wallet_addEthereumChain", params: [{ chainId: cfg.hex, chainName: cfg.name, nativeCurrency: { name: cfg.gas, symbol: cfg.gas, decimals: 18 }, rpcUrls: [cfg.rpc], blockExplorerUrls: [cfg.explorer] }] });
    } else throw new Error(`Switch your wallet to ${cfg.name} and try again.`);
  }
}

export async function send(tx) {
  const eth = S.eth; if (!eth) throw new Error("Connect a wallet first.");
  return aside(() => eth.request({ method: "eth_sendTransaction", params: [tx] }));
}

// read-only calls go straight to the chain's public RPC, so they work before any wallet is connected
export async function read(cfg, method, params) {
  const r = await fetch(cfg.rpc, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ jsonrpc: "2.0", id: 1, method, params }) });
  const j = await r.json();
  if (j.error) throw new Error(j.error.message || "RPC error");
  return j.result;
}

export function provider() { return S.eth; }

window.orynxWallet = { connect, current, onChange, disconnect, exportKey, short, label };
