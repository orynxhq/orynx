// Privy: sign in with email (or a social account) and get a wallet without installing anything.
// Loaded only when someone picks it. The wallet is the user's own: Privy keeps the key split on their side,
// Orynx never sees it and never moves funds by itself.
const REACT = "https://esm.sh/react@18.3.1";
const REACT_DOM = "https://esm.sh/react-dom@18.3.1/client?deps=react@18.3.1";
const PRIVY = "https://esm.sh/@privy-io/react-auth@3.52.2?deps=react@18.3.1,react-dom@18.3.1";

let api = null, loading = null;

export function privyReady() { return !!api; }

export async function loadPrivy(appId, chains) {
  if (api) return api;
  if (loading) return loading;
  loading = (async () => {
    const [React, ReactDOM, P] = await Promise.all([import(REACT), import(REACT_DOM), import(PRIVY)]);
    const h = React.createElement;
    const host = document.createElement("div"); host.id = "privyRoot"; document.body.appendChild(host);
    let state = { ready: false, authenticated: false, wallets: [], login: null, logout: null };
    const waiters = new Set();
    const bump = () => waiters.forEach((f) => f());

    function Bridge() {
      const p = P.usePrivy();
      const w = P.useWallets();
      React.useEffect(() => {
        state = { ready: p.ready && w.ready, authenticated: p.authenticated, wallets: w.wallets || [], login: p.login, logout: p.logout, user: p.user };
        bump();
      });
      return null;
    }
    const mode = document.documentElement.dataset.mode === "light" ? "light" : "dark";
    ReactDOM.createRoot(host).render(h(P.PrivyProvider, {
      appId,
      config: {
        loginMethods: ["email", "google", "twitter"],
        appearance: { theme: mode, accentColor: "#a78bfa", logo: location.origin + "/icon-192.png", landingHeader: "Sign in to Orynx" },
        embeddedWallets: { ethereum: { createOnLogin: "users-without-wallets" } },
        defaultChain: chains[0],
        supportedChains: chains,
      },
    }, h(Bridge)));

    const until = (test, ms) => new Promise((ok, fail) => {
      if (test()) return ok();
      const t = setTimeout(() => { waiters.delete(f); fail(new Error("Sign in timed out. Try again.")); }, ms);
      const f = () => { if (test()) { clearTimeout(t); waiters.delete(f); ok(); } };
      waiters.add(f);
    });

    api = {
      // sign in if needed, then hand back the user's Privy wallet as an EIP-1193 provider
      async provider() {
        await until(() => state.ready, 20000);
        if (!state.authenticated) { state.login(); await until(() => state.authenticated, 300000); }
        await until(() => state.wallets.some((x) => x.walletClientType === "privy") || state.wallets.length > 0, 30000);
        const wallet = state.wallets.find((x) => x.walletClientType === "privy") || state.wallets[0];
        const eth = await wallet.getEthereumProvider();
        eth.orynxAddress = wallet.address;
        return eth;
      },
      address() { const w = state.wallets.find((x) => x.walletClientType === "privy") || state.wallets[0]; return w ? w.address : ""; },
      async logout() { if (state.logout) await state.logout(); },
    };
    return api;
  })();
  try { return await loading; } catch (e) { loading = null; throw new Error("Couldn't load email sign in. Check your connection and try again."); }
}
