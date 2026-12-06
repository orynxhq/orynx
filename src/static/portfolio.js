// Portfolio: the connected wallet's balances, the tokens launched from this device, sending BNB or ETH, and exporting
// an email wallet. Everything is signed by the user in their own wallet; Orynx never holds keys or moves funds itself.
import { FLAP } from "/launch-core.js?v=1";
import * as W from "/wallet.js?v=1";

const $ = (id) => document.getElementById(id);
const el = (tag, props, ...kids) => { const e = Object.assign(document.createElement(tag), props || {}); e.append(...kids.filter((k) => k != null && k !== false)); return e; };
const box = $("pfBox");
if (box) init();

const NETS = [FLAP.bnb, FLAP.robinhood];
const hexOf = (n) => "0x" + BigInt(n).toString(16);
function fmt(wei, dec = 18, max = 6) {
  const v = BigInt(wei), base = 10n ** BigInt(dec), whole = v / base, frac = (v % base).toString().padStart(dec, "0").slice(0, max).replace(/0+$/, "");
  return Number(whole).toLocaleString("en-US") + (frac ? "." + frac : "");
}
function toWei(s, dec = 18) {
  s = String(s || "").trim().replace(",", ".");
  if (!/^\d*(\.\d*)?$/.test(s) || s === "" || s === ".") throw new Error("Enter an amount like 0.05.");
  const [a, b = ""] = s.split(".");
  if (b.length > dec) throw new Error(`Use at most ${dec} decimals.`);
  return BigInt(a || "0") * 10n ** BigInt(dec) + BigInt((b + "0".repeat(dec)).slice(0, dec) || "0");
}
const copyBtn = (text, label = "Copy") => {
  const b = el("button", { type: "button", className: "pill line pf-copy", textContent: label });
  b.onclick = () => navigator.clipboard.writeText(text).then(() => { b.textContent = "Copied"; setTimeout(() => (b.textContent = label), 1300); }).catch(() => {});
  return b;
};
const balOf = (a) => "0x70a08231" + a.slice(2).toLowerCase().padStart(64, "0");

async function init() {
  W.onChange(render);
  await W.restore();
  render(W.current());
}

function render(c) {
  if (!c.connected) return renderOut();
  renderIn(c);
}

async function renderOut() {
  const conf = await W.config();
  const msg = el("p", { className: "pf-msg", role: "alert", hidden: true });
  const go = el("button", { type: "button", className: "pill solid", textContent: "Connect wallet" });
  const mail = conf.privy_app_id ? el("button", { type: "button", className: "pill line", textContent: "Sign in with email" }) : null;
  const run = async (b, kind) => {
    msg.hidden = true; b.disabled = true; const t = b.textContent; b.textContent = kind === "privy" ? "Opening sign in..." : "Connecting...";
    try { await W.connect(kind, FLAP.bnb); } catch (e) { if (!(e && (e.code === 4001 || /reject|denied|cancel/i.test(e.message || "")))) { msg.textContent = (e && e.message) || "Couldn't connect. Try again."; msg.hidden = false; } }
    b.disabled = false; b.textContent = t;
  };
  go.onclick = () => run(go, "auto");
  if (mail) mail.onclick = () => run(mail, "privy");
  box.replaceChildren(el("div", { className: "ca-card pf-card pf-out" },
    el("div", {}, el("h2", { textContent: "Connect to see your portfolio" }),
      el("p", { textContent: "Your BNB and ETH balances, the tokens you launched here, and a quick way to send funds. Your keys stay in your wallet." })),
    el("div", { className: "pf-acts" }, go, mail, msg)));
}

async function renderIn(c) {
  const addr = c.address;
  const exportMsg = el("p", { className: "pf-msg", role: "alert", hidden: true });
  const exp = c.canExport ? el("button", { type: "button", className: "pill line", textContent: "Export private key" }) : null;
  if (exp) exp.onclick = async () => {
    exportMsg.hidden = true;
    try { await W.exportKey(); } catch (e) { exportMsg.textContent = (e && e.message) || "Couldn't open the export screen."; exportMsg.hidden = false; }
  };
  const out = el("button", { type: "button", className: "pill line", textContent: "Disconnect", onclick: () => W.disconnect() });
  const head = el("div", { className: "ca-card pf-card pf-head" },
    el("div", {},
      el("span", { className: "ca-live" }, el("i"), W.label(c.kind)),
      el("h2", { className: "pf-addr", textContent: W.short(addr) }),
      el("code", { className: "pf-full", textContent: addr })),
    el("div", { className: "pf-acts" },
      el("div", { className: "pf-row" }, copyBtn(addr, "Copy address"), el("a", { className: "pill line", href: `${FLAP.bnb.explorer}/address/${addr}`, target: "_blank", rel: "noopener", textContent: "BscScan" })),
      el("div", { className: "pf-row" }, exp, out),
      c.canExport ? el("p", { className: "pf-note", textContent: "Export opens Privy's own secure screen. Orynx never sees your key. Anyone with it controls your funds, so never share it." }) : null,
      exportMsg));

  const bals = el("div", { className: "pf-bals" }, ...NETS.map((n) => el("div", { className: "pf-bal", id: "pfBal_" + n.chainId },
    el("small", { textContent: n.name }), el("b", { textContent: "…" }), el("span", { textContent: n.gas }))));

  const tokWrap = el("div", { className: "pf-toks" });
  const sendCard = sendForm(addr);
  box.replaceChildren(head,
    el("h3", { className: "pf-h", textContent: "Balances" }), bals,
    el("h3", { className: "pf-h", textContent: "Tokens" }), tokWrap,
    el("h3", { className: "pf-h", textContent: "Send" }), sendCard);
  loadBalances(addr);
  loadTokens(addr, tokWrap);
}

async function loadBalances(addr) {
  await Promise.all(NETS.map(async (n) => {
    const cell = $("pfBal_" + n.chainId); if (!cell) return;
    try { const v = await W.read(n, "eth_getBalance", [addr, "latest"]); cell.querySelector("b").textContent = fmt(v, 18, 5); cell.dataset.wei = BigInt(v).toString(); }
    catch (_) { cell.querySelector("b").textContent = "–"; }
  }));
}

async function loadTokens(addr, wrap) {
  let list = [];
  try { list = JSON.parse(localStorage.getItem("orynx_launched") || "[]"); } catch (_) {}
  try {
    const q = await (await fetch("/api/quota", { cache: "no-store" })).json();
    if (q && q.token && q.chain && !list.some((x) => x.ca.toLowerCase() === q.token.toLowerCase()))
      list.unshift({ ca: q.token, ticker: "ORYNX", name: "Orynx", chain: q.chain === "bnb" ? "bnb" : "robinhood" });
  } catch (_) {}
  if (!list.length) {
    wrap.replaceChildren(el("p", { className: "pf-empty", textContent: "Tokens you launch from Orynx on this device show up here." }), el("a", { className: "pill line", href: "#build", textContent: "Build a kit" }));
    return;
  }
  wrap.replaceChildren(...list.map((t) => {
    const n = FLAP[t.chain] || FLAP.bnb;
    const amt = el("b", { textContent: "…" });
    const row = el("div", { className: "pf-tok" },
      el("div", {}, el("strong", { textContent: "$" + t.ticker }), el("small", { textContent: `${t.name || ""} · ${n.name}` })),
      amt,
      el("div", { className: "pf-row" }, copyBtn(t.ca, "CA"),
        el("a", { className: "pill line", href: t.chain === "bnb" ? `https://flap.sh/bnb/${t.ca}` : `${n.explorer}/token/${t.ca}`, target: "_blank", rel: "noopener", textContent: t.chain === "bnb" ? "Flap" : "Explorer" })));
    W.read(n, "eth_call", [{ to: t.ca, data: balOf(addr) }, "latest"]).then((v) => { amt.textContent = fmt(v || "0x0", 18, 2); }).catch(() => { amt.textContent = "–"; });
    return row;
  }));
}

function sendForm(addr) {
  const net = el("select", { className: "pf-in", ariaLabel: "Network" }, ...NETS.map((n) => el("option", { value: String(n.chainId), textContent: `${n.gas} on ${n.name}` })));
  const to = el("input", { className: "pf-in", placeholder: "Recipient 0x address", maxLength: 42, spellcheck: false, autocomplete: "off", ariaLabel: "Recipient address" });
  const amount = el("input", { className: "pf-in", placeholder: "0.0", inputMode: "decimal", autocomplete: "off", ariaLabel: "Amount" });
  const max = el("button", { type: "button", className: "pill line pf-max", textContent: "Max" });
  const go = el("button", { type: "button", className: "pill solid", textContent: "Review" });
  const msg = el("p", { className: "pf-msg", role: "status", hidden: true });
  const pick = () => NETS.find((n) => String(n.chainId) === net.value);
  let armed = false;
  const reset = () => { armed = false; go.textContent = "Review"; };
  [net, to, amount].forEach((x) => x.addEventListener("input", reset));
  const say = (t, ok) => { msg.textContent = t; msg.className = "pf-msg" + (ok ? " ok" : ""); msg.hidden = false; };
  max.onclick = async () => {
    const n = pick();
    try {
      const [bal, price] = await Promise.all([W.read(n, "eth_getBalance", [addr, "latest"]), W.read(n, "eth_gasPrice", [])]);
      const left = BigInt(bal) - BigInt(price) * 21000n * 2n;
      amount.value = left > 0n ? fmt(left, 18, 8).replace(/,/g, "") : "0"; reset();
    } catch (_) { say("Couldn't read your balance. Try again."); }
  };
  go.onclick = async () => {
    msg.hidden = true;
    const n = pick();
    let wei;
    try {
      if (!/^0x[0-9a-fA-F]{40}$/.test(to.value.trim())) throw new Error("Paste a full 0x address, 42 characters.");
      if (to.value.trim().toLowerCase() === addr.toLowerCase()) throw new Error("That is your own address.");
      wei = toWei(amount.value); if (wei <= 0n) throw new Error("Enter an amount above 0.");
    } catch (e) { say(e.message); return; }
    if (!armed) { armed = true; go.textContent = `Send ${amount.value} ${n.gas}`; say(`Check it: ${amount.value} ${n.gas} on ${n.name} to ${to.value.trim()}. Tap again to send from your wallet.`, true); return; }
    go.disabled = true; go.textContent = "Confirm in your wallet...";
    try {
      await W.useChain(n);
      const hash = await W.send({ from: addr, to: to.value.trim(), value: hexOf(wei) });
      say(`Sent. Waiting for ${n.name}...`, true);
      let rc = null;
      for (let i = 0; i < 90 && !rc; i++) { await new Promise((r) => setTimeout(r, 2000)); try { rc = await W.read(n, "eth_getTransactionReceipt", [hash]); } catch (_) {} }
      msg.replaceChildren(rc && rc.status === "0x1" ? "Done. " : "Submitted. ", el("a", { href: `${n.explorer}/tx/${hash}`, target: "_blank", rel: "noopener", textContent: "View transaction" }));
      amount.value = ""; loadBalances(addr);
    } catch (e) {
      const m = (e && (e.shortMessage || e.message)) || "";
      say(e && (e.code === 4001 || /reject|denied|cancel/i.test(m)) ? "Cancelled in your wallet. Nothing was sent." : /insufficient funds/i.test(m) ? `Not enough ${n.gas} for the amount plus gas.` : m.slice(0, 200) || "Couldn't send. Try again.");
    }
    go.disabled = false; reset();
  };
  return el("div", { className: "ca-card pf-card pf-send" },
    el("div", {}, el("p", { className: "pf-note", textContent: "Send BNB or ETH from your connected wallet. You confirm every transfer in your wallet; nothing leaves without it." })),
    el("div", { className: "pf-form" }, net, to, el("div", { className: "pf-amt" }, amount, max), go, msg));
}
