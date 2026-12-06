// Launch panel: everything needed to put a kit on a launchpad.
// Every pad gets the copy-ready details and a link to its create page.
// Flap (Robinhood Chain, BNB Chain) can also be launched right here: the user's own wallet signs,
// Orynx never holds a key and never moves funds by itself.
import { FLAP, buildFlapLaunch, cleanTicker, TAX_BPS } from "/launch-core.js?v=1";

import * as W from "/wallet.js?v=1";

const VIEM_SRC = [
  "https://esm.sh/viem@2.58.10?exports=encodeFunctionData,getContractAddress,keccak256,toBytes,toHex,parseEther,formatEther",
  "https://cdn.jsdelivr.net/npm/viem@2.58.10/+esm",
];
const DIRECT = { robinhood: ["flap"], bnb: ["flap"] }; // chain -> pads that can launch from Orynx
const $ = (id) => document.getElementById(id);
const el = (tag, props, ...kids) => { const e = Object.assign(document.createElement(tag), props || {}); e.append(...kids.filter((k) => k != null)); return e; };

try { if (new URLSearchParams(location.search).get("launch") === "beta") localStorage.setItem("orynx_launch", "1"); } catch (_) {}
let openAll = false;
const beta = () => { if (openAll) return true; try { return localStorage.getItem("orynx_launch") === "1"; } catch (_) { return false; } };

let viem = null;
async function loadViem() {
  if (viem) return viem;
  for (const src of VIEM_SRC) { try { const m = await import(src); if (m.encodeFunctionData) { viem = m; return m; } } catch (_) {} }
  throw new Error("Couldn't load the launch tools. Check your connection and try again.");
}
let config = null;
async function loadConfig() {
  if (config) return config;
  try { const r = await fetch("/api/launch/config"); config = r.ok ? await r.json() : {}; } catch (_) { config = {}; }
  return config;
}

function copyBtn(get, label) {
  const b = el("button", { type: "button", className: "pill line lp-copy", textContent: label || "Copy" });
  b.onclick = async () => { try { await navigator.clipboard.writeText(get()); b.textContent = "Copied"; setTimeout(() => (b.textContent = label || "Copy"), 1300); } catch (_) {} };
  return b;
}
function row(label, value, extra) {
  return el("div", { className: "lp-row" }, el("span", { className: "lp-k", textContent: label }), el("div", { className: "lp-v", textContent: value }), extra || copyBtn(() => value));
}

function details() {
  const api = window.orynxLaunch, data = api && api.kit(); if (!data) return null;
  const k = data.kit, main = (k.options || [])[0] || {};
  const logo = data.logos[data.pick] || data.logos[0] || null;
  const description = [k.tagline, k.description].filter(Boolean).join("\n\n").slice(0, 900);
  return { name: (main.name || "").trim(), ticker: cleanTicker(main.ticker), description, logo, link: data.link, where: api.where() };
}

function open() {
  const d = details(); if (!d) return;
  const w = d.where, direct = (DIRECT[w.chain] || []).includes(w.pad);
  const dlg = $("launchDlg") || document.body.appendChild(el("dialog", { id: "launchDlg", className: "lp" }));
  const close = el("button", { type: "button", className: "lp-x", ariaLabel: "Close", textContent: "×", onclick: () => dlg.close() });
  const head = el("div", { className: "lp-head" },
    el("div", {}, el("small", { textContent: `${w.name} on ${w.label}` }), el("h3", { textContent: `Launch ${d.name || "your token"}` })), close);
  const logoRow = d.logo ? el("div", { className: "lp-row" }, el("span", { className: "lp-k", textContent: "Logo" }),
    el("div", { className: "lp-v" }, el("img", { src: d.logo.src, alt: "", className: "lp-logo" })),
    el("a", { className: "pill line lp-copy", href: d.logo.src, download: d.logo.name || "logo.png", textContent: "Download" })) : null;
  const rows = el("div", { className: "lp-rows" }, row("Name", d.name), row("Ticker", d.ticker ? "$" + d.ticker : "", copyBtn(() => d.ticker)),
    logoRow, row("Description", d.description), d.link ? row("Website", d.link) : null);
  const manual = el("div", { className: "lp-manual" },
    el("p", { className: "lp-note", textContent: `Copy each field into ${w.name}, upload the logo, then create the token there.` }),
    el("a", { className: "pill " + (direct && beta() ? "line" : "solid"), href: w.create, target: "_blank", rel: "noopener", textContent: `Open ${w.name}` }));
  const live = direct && beta();
  if (live) manual.prepend(el("h4", { className: "lp-or", textContent: "Or create it on Flap yourself" }));
  dlg.replaceChildren(head, live ? directBlock(d) : null, live ? manual : rows, live ? rows : manual);
  if (!dlg.open) dlg.showModal();
}

// ---- direct launch on Flap ----
function directBlock(d) {
  const cfg = FLAP[d.where.chain];
  const buy = el("input", { type: "text", inputMode: "decimal", placeholder: "0", id: "lpBuy", autocomplete: "off", ariaLabel: `First buy in ${cfg.gas}` });
  const steps = el("ol", { className: "lp-steps", hidden: true });
  const msg = el("p", { className: "lp-msg", role: "alert", hidden: true });
  const go = el("button", { type: "button", className: "pill solid" });
  const appId = config && config.privy_app_id;
  const mail = appId ? el("button", { type: "button", className: "pill line lp-mail", textContent: "No wallet? Sign in with email" }) : null;
  const who = el("div", { className: "lp-who", hidden: true });
  const box = el("div", { className: "lp-direct" },
    el("h4", { textContent: "Launch from here" }),
    el("p", { className: "lp-note", textContent: `Creates a Flap token on ${cfg.name} from your wallet. A ${TAX_BPS / 100}% tax on buys and sells goes to your wallet. You pay the gas and any first buy. Orynx never holds your keys.` }),
    el("label", { className: "lp-buy" }, el("span", { textContent: `First buy (optional, ${cfg.gas})` }), buy),
    who, el("div", { className: "lp-go" }, go, mail),
    steps, msg);
  const ui = { buy, go, mail, steps, msg, box, cfg };
  const paint = (c) => {
    if (go.disabled) return;
    if (c.connected) {
      who.hidden = false;
      who.replaceChildren(el("span", {}, el("i"), `${W.label(c.kind)} ${W.short(c.address)}`),
        el("button", { type: "button", className: "lp-swap", textContent: "Change", onclick: () => W.disconnect() }));
      go.textContent = "Launch on Flap"; if (mail) mail.hidden = true;
    } else { who.hidden = true; go.textContent = "Connect wallet and launch"; if (mail) mail.hidden = false; }
  };
  paint(W.current()); W.restore().then(paint);
  W.onChange(paint);
  go.onclick = () => launchFlap(d, cfg, Object.assign(ui, { privy: W.current().connected ? W.current().kind === "privy" : false, paint }));
  if (mail) mail.onclick = () => launchFlap(d, cfg, Object.assign(ui, { privy: true, paint }));
  return box;
}

const STEP_TEXT = ["Upload logo and details", "Find your token address", "Confirm in your wallet", "Wait for the chain"];
function setStep(steps, i, state) {
  if (steps.hidden) { steps.hidden = false; steps.replaceChildren(...STEP_TEXT.map((t) => el("li", { textContent: t }))); }
  [...steps.children].forEach((li, j) => { li.className = j < i ? "done" : j === i ? state || "now" : ""; });
}
async function rpc(eth, method, params) { return eth.request({ method, params: params || [] }); }
async function useChain(eth, cfg) {
  const cur = await rpc(eth, "eth_chainId");
  if (parseInt(cur, 16) === cfg.chainId) return;
  try { await rpc(eth, "wallet_switchEthereumChain", [{ chainId: cfg.hex }]); }
  catch (e) {
    if (e && (e.code === 4902 || /unrecognized|not added|unknown chain/i.test(e.message || ""))) {
      await rpc(eth, "wallet_addEthereumChain", [{ chainId: cfg.hex, chainName: cfg.name, nativeCurrency: { name: cfg.gas, symbol: cfg.gas, decimals: 18 }, rpcUrls: [cfg.rpc], blockExplorerUrls: [cfg.explorer] }]);
    } else throw e;
  }
}
function friendly(e) {
  const m = (e && (e.shortMessage || e.message)) || String(e || "");
  if (e && e.code === 4001 || /reject|denied|cancel/i.test(m)) return "You cancelled in your wallet. Nothing was sent.";
  if (/insufficient funds/i.test(m)) return "Not enough balance for gas and the first buy.";
  return m.slice(0, 220) || "Something went wrong. Try again.";
}

async function launchFlap(d, cfg, ui) {
  const { buy, go, mail, steps, msg, box } = ui;
  const btn = ui.privy ? mail : go;
  msg.hidden = true; go.disabled = true; buy.disabled = true; if (mail) mail.disabled = true;
  const start = btn.textContent;
  let walletAddr = "";
  try {
    const amount = (buy.value || "0").trim().replace(",", ".");
    if (!/^\d*(\.\d{0,18})?$/.test(amount) || Number(amount) > 50) throw new Error(`Enter a first buy between 0 and 50 ${cfg.gas}.`);
    if (!d.name || !d.ticker) throw new Error("Pick a name and ticker in your kit first.");
    if (!d.logo) throw new Error("Your kit needs a logo first.");
    const [v, conf] = await Promise.all([loadViem(), loadConfig()]);
    if (!W.current().connected) btn.textContent = ui.privy ? "Opening sign in..." : "Connecting...";
    const eth = await W.connect(ui.privy ? "privy" : "auto", cfg);
    const from = W.current().address;
    if (!from) throw new Error("No account found in your wallet.");
    walletAddr = from;

    setStep(steps, 0); btn.textContent = "Launching...";
    const blob = await (await fetch(d.logo.src)).blob();
    const fd = new FormData();
    fd.append("operations", JSON.stringify({ query: "mutation Create($file: Upload!, $meta: MetadataInput!) { create(file: $file, meta: $meta) }",
      variables: { file: null, meta: { description: d.description || d.name, website: d.link || null, twitter: null, telegram: null, creator: from } } }));
    fd.append("map", JSON.stringify({ 0: ["variables.file"] }));
    fd.append("0", blob, (d.ticker || "logo").toLowerCase() + ".png");
    const up = await fetch("https://funcs.flap.sh/api/upload", { method: "POST", body: fd }).then((r) => r.json()).catch(() => null);
    const cid = up && up.data && up.data.create;
    if (!cid) throw new Error("Flap couldn't store the logo and details. Try again in a minute.");

    setStep(steps, 1);
    await new Promise((r) => setTimeout(r, 30)); // let the step paint before the address search
    const tx = buildFlapLaunch(v, { chain: d.where.chain, name: d.name, ticker: d.ticker, metaCid: cid, creator: from,
      firstBuyWei: amount && Number(amount) > 0 ? v.parseEther(amount) : 0n, commission: conf.commission_evm || "" });

    setStep(steps, 2);
    if (W.current().kind === "wc") btn.textContent = "Approve in your wallet app...";
    await W.useChain(cfg);
    const call = { from, to: tx.to, data: tx.data, value: "0x" + tx.value.toString(16) };
    let gas = null;
    try { gas = BigInt(await rpc(eth, "eth_estimateGas", [call])); } catch (e) { throw new Error("The launch would fail on-chain, so it was not sent. " + friendly(e)); }
    const hash = await W.send({ ...call, gas: "0x" + (gas * 12n / 10n).toString(16) });

    setStep(steps, 3);
    let receipt = null;
    for (let i = 0; i < 120 && !receipt; i++) { await new Promise((r) => setTimeout(r, 2000)); try { receipt = await W.read(cfg, "eth_getTransactionReceipt", [hash]); } catch (_) {} }
    if (!receipt) throw new Error(`Still waiting for the chain. Check the transaction: ${cfg.explorer}/tx/${hash}`);
    if (receipt.status !== "0x1") throw new Error(`The launch transaction failed on-chain. Details: ${cfg.explorer}/tx/${hash}`);

    setStep(steps, 4);
    done(box, d, cfg, tx.token, hash);
  } catch (e) {
    let text = friendly(e);
    if (W.current().kind === "privy" && walletAddr && /not enough balance/i.test(text)) text = `Your email wallet needs ${cfg.gas} for gas and the first buy. Send some to ${walletAddr} on ${cfg.name}, then try again.`;
    msg.textContent = text; msg.hidden = false;
    [...steps.children].forEach((li) => { if (li.className === "now") li.className = "fail"; });
    go.disabled = false; buy.disabled = false; if (mail) mail.disabled = false; btn.textContent = start;
    if (ui.paint) ui.paint(W.current());
  }
}

function done(box, d, cfg, token, hash) {
  try {
    localStorage.setItem("orynx_ca_" + (d.ticker || ""), token);
    const list = JSON.parse(localStorage.getItem("orynx_launched") || "[]").filter((x) => x.ca !== token);
    list.unshift({ ca: token, ticker: d.ticker, name: d.name, chain: d.where.chain, t: Date.now() });
    localStorage.setItem("orynx_launched", JSON.stringify(list.slice(0, 30)));
  } catch (_) {}
  box.replaceChildren(
    el("h4", { textContent: `$${d.ticker} is live on ${cfg.name}` }),
    el("div", { className: "lp-row" }, el("span", { className: "lp-k", textContent: "CA" }), el("code", { className: "lp-v", textContent: token }), copyBtn(() => token)),
    el("div", { className: "lp-links" },
      el("a", { className: "pill solid", href: `${cfg.explorer}/token/${token}`, target: "_blank", rel: "noopener", textContent: "View token" }),
      el("a", { className: "pill line", href: `${cfg.explorer}/tx/${hash}`, target: "_blank", rel: "noopener", textContent: "Transaction" }),
      el("a", { className: "pill line", href: cfg.site, target: "_blank", rel: "noopener", textContent: "Open Flap" })),
    el("p", { className: "lp-note", textContent: "Paste the CA into your launch thread and pinned post. Buyers can trade it on Flap right away." }));
}

function mount() {
  const acts = document.querySelector(".kit-actions"); if (!acts || $("launchOpen")) return;
  const b = el("button", { type: "button", className: "pill solid", id: "launchOpen", textContent: "Launch token" });
  b.onclick = open; acts.prepend(b);
  const dl = $("dlAll"); if (dl) dl.className = "pill line"; // one solid button per row
}
mount();
// under the launchpad picker: say up front that Flap can go live from here
function padHint() {
  const pads = $("cpPads"); if (!pads) return;
  let h = $("padHint");
  const on = pads.querySelector('[aria-pressed="true"]');
  const flap = !pads.hidden && on && /flap/i.test(on.textContent || "");
  if (!flap) { if (h) h.hidden = true; return; }
  if (!h) { h = el("p", { id: "padHint", className: "lp-hint" }); pads.insertAdjacentElement("afterend", h); }
  const ready = !!(window.orynxLaunch && window.orynxLaunch.kit());
  const head = ready ? "Your kit is ready for Flap" : (beta() ? "Launch on Flap, right from here" : "Ready to paste into Flap");
  const sub = ready ? (beta() ? "Create the token from your own wallet in one step." : "Every field ready to copy, plus a link to Flap.")
    : (beta() ? "Build your kit first, then launch it from your wallet." : "Build your kit first, then copy each field into Flap.");
  h.replaceChildren(el("span", { className: "lp-hint-txt" }, el("b", { textContent: head }), el("small", { textContent: sub })),
    el("button", { type: "button", className: "pill " + (ready ? "solid" : "line") + " lp-hint-go", textContent: ready ? "Launch token" : "How it works",
      onclick: () => ready ? open() : window.orynxLaunchGo() }));
  h.hidden = false;
}
document.addEventListener("click", (e) => { if (e.target.closest(".cp, .cpp, #cpPads button")) setTimeout(padHint, 30); });
setTimeout(padHint, 300);
loadConfig().then((c) => { if (c && c.open) { openAll = true; padHint(); } });
new MutationObserver(() => padHint()).observe(document.getElementById("roast") || document.body, { childList: true, characterData: true, subtree: true });
window.orynxLaunchOpen = open;
// from the Tools menu: open the panel for the current kit, or point to the builder first
window.orynxLaunchGo = () => {
  if (window.orynxLaunch && window.orynxLaunch.kit()) {
    if (location.hash !== "#build") location.hash = "build";
    setTimeout(open, 150); return;
  }
  location.hash = "build";
  setTimeout(() => {
    const box = document.getElementById("ide"), form = box && box.closest("form, .tool, section");
    let note = $("launchHint");
    if (!note && form) { note = el("p", { id: "launchHint", className: "lp-hint", role: "status" }); box.insertAdjacentElement("afterend", note); }
    if (note) note.textContent = "Type your idea and tap Build my kit. Using your own name and ticker? Open Have your own name or logo first. When the kit is ready, a Launch token button shows up right here and on the kit.";
    if (box) { box.scrollIntoView({ block: "center", behavior: "smooth" }); box.focus({ preventScroll: true }); }
  }, 200);
};
