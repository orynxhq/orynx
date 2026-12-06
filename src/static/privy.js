// Privy: sign in with email (or a social account) and get a wallet without installing anything.
// Loaded only when someone picks it. The wallet is the user's own: Privy keeps the key on their side,
// Orynx never sees it and never moves funds by itself.
const REACT = "https://esm.sh/react@18.3.1";
const REACT_DOM = "https://esm.sh/react-dom@18.3.1/client?deps=react@18.3.1";
const PRIVY = "https://esm.sh/@privy-io/react-auth@3.52.2?deps=react@18.3.1,react-dom@18.3.1";

let api = null, loading = null;
const notes = []; // Privy's own console errors, so a stuck sign in can say why

export function privyReady() { return !!api; }

export async function loadPrivy(appId, chains) {
  if (api) return api;
  if (loading) return loading;
  loading = (async () => {
    const keep = console.error;
    console.error = function (...a) {
      try { const t = a.map((x) => (x && x.message) || String(x)).join(" "); if (/privy|origin|app id|appid|domain/i.test(t)) notes.push(t.slice(0, 300)); } catch (_) {}
      return keep.apply(this, a);
    };
    const [React, ReactDOM, P] = await Promise.all([import(REACT), import(REACT_DOM), import(PRIVY)]);
    const h = React.createElement;
    const host = document.createElement("div"); host.id = "privyRoot"; document.body.appendChild(host);
    let state = { ready: false, authenticated: false, wallets: [], login: null, logout: null, exportWallet: null, crash: "" };
    const waiters = new Set();
    const bump = () => waiters.forEach((f) => f());
    const useExport = P.useExportWallet || null; // newer SDKs export it as its own hook

    function Bridge() {
      const p = P.usePrivy();
      const w = P.useWallets();
      const ex = useExport ? useExport() : null;
      React.useEffect(() => {
        state = { ...state, ready: !!p.ready, walletsReady: !!w.ready, authenticated: !!p.authenticated, wallets: w.wallets || [],
          login: p.login, logout: p.logout, exportWallet: (ex && ex.exportWallet) || p.exportWallet || null };
        bump();
      });
      return null;
    }
    class Guard extends React.Component {
      constructor(props) { super(props); this.state = { bad: false }; }
      static getDerivedStateFromError() { return { bad: true }; }
      componentDidCatch(err) { state.crash = String((err && err.message) || err).slice(0, 300); bump(); }
      render() { return this.state.bad ? null : this.props.children; }
    }
    const mode = document.documentElement.dataset.mode === "light" ? "light" : "dark";
    ReactDOM.createRoot(host).render(h(Guard, null, h(P.PrivyProvider, {
      appId,
      config: {
        appearance: { theme: mode, accentColor: "#a78bfa", logo: location.origin + "/icon-192.png", landingHeader: "Sign in to Orynx" },
        embeddedWallets: { ethereum: { createOnLogin: "users-without-wallets" } },
        defaultChain: chains[0],
        supportedChains: chains,
      },
    }, h(Bridge))));

    const why = () => state.crash || notes[notes.length - 1] || "";
    const until = (test, ms, what) => new Promise((ok, fail) => {
      if (test()) return ok();
      const stop = (msg) => { clearTimeout(t); waiters.delete(f); fail(new Error(msg)); };
      const t = setTimeout(() => stop(what + (why() ? " Details: " + why() : "")), ms);
      const f = () => { if (state.crash) return stop("Email sign in crashed. Details: " + state.crash); if (test()) { clearTimeout(t); waiters.delete(f); ok(); } };
      waiters.add(f);
    });

    api = {
      // sign in if needed, then hand back the user's Privy wallet as an EIP-1193 provider
      async provider() {
        await until(() => state.ready, 25000, "Email sign in couldn't start. Check that orynxai.xyz is in the allowed domains of the Privy app.");
        if (!state.authenticated) { state.login(); await until(() => state.authenticated, 300000, "Sign in was not finished."); }
        await until(() => state.wallets.some((x) => x.walletClientType === "privy"), 45000, "Your email wallet wasn't created. Turn on EVM embedded wallets in the Privy app.");
        const wallet = state.wallets.find((x) => x.walletClientType === "privy");
        const eth = await wallet.getEthereumProvider();
        eth.orynxAddress = wallet.address;
        return eth;
      },
      address() { const w = state.wallets.find((x) => x.walletClientType === "privy"); return w ? w.address : ""; },
      async exportWallet() {
        if (!state.exportWallet) throw new Error("Export isn't available for this wallet.");
        const w = state.wallets.find((x) => x.walletClientType === "privy");
        return state.exportWallet(w ? { address: w.address } : undefined);
      },
      async logout() { if (state.logout) await state.logout(); },
    };
    return api;
  })();
  try { return await loading; } catch (e) { loading = null; throw new Error("Couldn't load email sign in. Check your connection and try again."); }
}
