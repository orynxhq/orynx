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
    el("h3", { className: "pf-h", textContent: "Send" }), sendCard,
    el("h3", { className: "pf-h", textContent: "Multisend tokens" }), multiForm(addr));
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

// ---- multisend: one token to many wallets (airdrops). The user's wallet signs every step.
// Uses Disperse (the long-running public batch contract) when it is deployed on the chain, otherwise one transfer per wallet.
const DISPERSE = "0xD152f549545093347A162Dce210e7293f1452150";
const SEL = { decimals: "0x313ce567", symbol: "0x95d89b41", allowance: "0xdd62ed3e", approve: "0x095ea7b3", transfer: "0xa9059cbb", disperse: "0xc73a2d60" };
const word = (h) => String(h).replace(/^0x/, "").toLowerCase().padStart(64, "0");
const addrW = (a) => word(a);
const numW = (n) => word(BigInt(n).toString(16));
function encDisperse(token, to, vals) {
  const n = to.length, off1 = 32 * 3, off2 = off1 + 32 * (1 + n);
  return SEL.disperse + addrW(token) + numW(off1) + numW(off2) + numW(n) + to.map(addrW).join("") + numW(n) + vals.map(numW).join("");
}
function parseList(text) {
  const rows = new Map(), bad = [];
  text.split(/\r?\n/).forEach((line, i) => {
    const t = line.replace(/[​-‍﻿]/g, "").trim(); if (!t || /^address/i.test(t)) return;
    const m = t.match(/(0x[0-9a-fA-F]{40})\s*[,;\t ]\s*([0-9]+(?:\.[0-9]+)?)/);
    if (!m) { bad.push(i + 1); return; }
    rows.set(m[1].toLowerCase(), m[2]);
  });
  return { rows: [...rows.entries()], bad };
}
function multiForm(addr) {
  const net = el("select", { className: "pf-in", ariaLabel: "Network" }, ...NETS.map((n) => el("option", { value: String(n.chainId), textContent: n.name === "BNB Chain" ? "BSC" : n.name })));
  const token = el("input", { className: "pf-in", placeholder: "Token contract address (0x…)", spellcheck: false, autocomplete: "off", ariaLabel: "Token contract" });
  const list = el("textarea", { className: "pf-in pf-list", placeholder: "One wallet per line: 0x…,1250.5", spellcheck: false, ariaLabel: "Recipients and amounts" });
  const file = el("input", { type: "file", accept: ".csv,.txt,text/csv,text/plain", hidden: true });
  const up = el("button", { type: "button", className: "pill line", textContent: "Upload CSV", onclick: () => file.click() });
  file.onchange = async () => { const f = file.files && file.files[0]; if (f) { list.value = await f.text(); reset(); } file.value = ""; };
  const go = el("button", { type: "button", className: "pill solid", textContent: "Review" });
  const msg = el("div", { className: "pf-msg", role: "status", hidden: true });
  const say = (t, ok) => { msg.replaceChildren(...[].concat(t)); msg.className = "pf-msg" + (ok ? " ok" : ""); msg.hidden = false; };
  let plan = null;
  const reset = () => { plan = null; go.textContent = "Review"; };
  [net, token, list].forEach((x) => x.addEventListener("input", reset));
  const pick = () => NETS.find((n) => String(n.chainId) === net.value);

  async function review() {
    const n = pick(), ca = token.value.trim();
    if (!/^0x[0-9a-fA-F]{40}$/.test(ca)) throw new Error("Paste the token contract address, 0x and 40 characters.");
    const { rows, bad } = parseList(list.value);
    if (bad.length) throw new Error(`Line ${bad.slice(0, 3).join(", ")} is not address,amount.`);
    if (!rows.length) throw new Error("Add at least one wallet and amount.");
    const [decHex, symHex, balHex] = await Promise.all([
      W.read(n, "eth_call", [{ to: ca, data: SEL.decimals }, "latest"]),
      W.read(n, "eth_call", [{ to: ca, data: SEL.symbol }, "latest"]).catch(() => "0x"),
      W.read(n, "eth_call", [{ to: ca, data: balOf(addr) }, "latest"]),
    ]);
    const dec = Number(BigInt(decHex || "0x12"));
    let sym = "tokens";
    try { const h = symHex.slice(2); const len = parseInt(h.slice(64, 128), 16); sym = decodeURIComponent(h.slice(128, 128 + len * 2).replace(/../g, "%$&")) || sym; } catch (_) {}
    const to = [], vals = [];
    for (const [a, amt] of rows) { const v = toWei(amt, dec); if (v > 0n) { to.push(a); vals.push(v); } }
    const total = vals.reduce((x, y) => x + y, 0n), bal = BigInt(balHex || "0x0");
    if (total > bal) throw new Error(`You hold ${fmt(bal, dec, 2)} ${sym} but the list needs ${fmt(total, dec, 2)}.`);
    const code = await W.read(n, "eth_getCode", [DISPERSE, "latest"]).catch(() => "0x");
    const batch = code && code.length > 10 && code.toLowerCase().includes(SEL.disperse.slice(2));
    plan = { n, ca, to, vals, total, dec, sym, batch };
    say(`${to.length} wallets, ${fmt(total, dec, 2)} ${sym} in total on ${n.chainId === 56 ? "BSC" : n.name}. ` + (batch
      ? "Two confirmations in your wallet: approve this exact amount, then one batch send."
      : `${to.length} confirmations in your wallet, one per transfer.`) + " Tap again to start.", true);
    go.textContent = `Send to ${to.length} wallets`;
  }

  async function waitTx(n, hash) {
    for (let i = 0; i < 90; i++) { await new Promise((r) => setTimeout(r, 2000)); try { const rc = await W.read(n, "eth_getTransactionReceipt", [hash]); if (rc) { if (rc.status !== "0x1") throw new Error("A transaction failed on-chain."); return; } } catch (e) { if (/failed on-chain/.test(e.message)) throw e; } }
  }

  async function run() {
    const { n, ca, to, vals, total, batch } = plan;
    await W.useChain(n);
    const link = (h, t) => el("a", { href: `${n.explorer}/tx/${h}`, target: "_blank", rel: "noopener", textContent: t });
    if (batch) {
      const allow = BigInt(await W.read(n, "eth_call", [{ to: ca, data: SEL.allowance + addrW(addr) + addrW(DISPERSE) }, "latest"]) || "0x0");
      if (allow < total) {
        go.textContent = "Approve in your wallet...";
        const h = await W.send({ from: addr, to: ca, data: SEL.approve + addrW(DISPERSE) + numW(total) });
        say("Approval sent, waiting for the chain...", true); await waitTx(n, h);
      }
      const done = [];
      for (let i = 0; i < to.length; i += 150) {
        go.textContent = "Confirm the send in your wallet...";
        const h = await W.send({ from: addr, to: DISPERSE, data: encDisperse(ca, to.slice(i, i + 150), vals.slice(i, i + 150)) });
        say("Sending, waiting for the chain...", true); await waitTx(n, h); done.push(h);
      }
      say(["Done. ", ...done.map((h, i) => link(h, done.length > 1 ? `Batch ${i + 1} ` : "View transaction"))], true);
    } else {
      const key = "orynx_ms_" + n.chainId + "_" + ca.toLowerCase();
      let sent = {}; try { sent = JSON.parse(localStorage.getItem(key) || "{}"); } catch (_) {}
      let last = "";
      for (let i = 0; i < to.length; i++) {
        if (sent[to[i]] === vals[i].toString()) continue; // already sent earlier, safe to resume
        go.textContent = `Confirm ${i + 1} of ${to.length} in your wallet...`;
        last = await W.send({ from: addr, to: ca, data: SEL.transfer + addrW(to[i]) + numW(vals[i]) });
        sent[to[i]] = vals[i].toString(); try { localStorage.setItem(key, JSON.stringify(sent)); } catch (_) {}
        say(`${i + 1} of ${to.length} sent.`, true);
      }
      say(["Done. All transfers sent. ", last ? link(last, "Last transaction") : ""], true);
    }
  }

  go.onclick = async () => {
    msg.hidden = true;
    go.disabled = true;
    try { if (!plan) await review(); else { await run(); plan = null; } }
    catch (e) {
      const m = (e && (e.shortMessage || e.message)) || "";
      say(e && (e.code === 4001 || /reject|denied|cancel/i.test(m)) ? "Stopped in your wallet. Anything already confirmed stays sent; run it again to finish the rest." : m.slice(0, 220) || "Something went wrong. Try again.");
      plan = null;
    }
    go.disabled = false; if (!plan) go.textContent = "Review";
  };
  return el("div", { className: "ca-card pf-card pf-send" },
    el("div", {}, el("p", { className: "pf-note", textContent: "Send one token to many wallets, for an airdrop or rewards. Paste or upload address,amount lines. You approve the exact total and confirm every send in your wallet." })),
    el("div", { className: "pf-form" }, net, token, list, el("div", { className: "pf-row" }, up), file, go, msg));
}
