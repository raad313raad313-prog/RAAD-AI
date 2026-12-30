// Tokens live in HttpOnly cookies; page scripts only ever hold a placeholder.
(() => {
  const P = "cookie-session-placeholder", raw = window.fetch.bind(window);
  for (const k of ["raad_token", "raad_refresh"]) {  // drop tokens stored by earlier versions
    if (localStorage.getItem(k) && localStorage.getItem(k) !== P) localStorage.removeItem(k);
  }
  window.fetch = async (u, o = {}) => {
    const url = new URL(u, location.href);
    if (url.origin !== location.origin) return raw(u, o);
    const h = new Headers(o.headers);
    h.set("X-Auth-Mode", "cookie");
    const c = document.cookie.match(/(?:^|; )raad_csrf=([^;]*)/);
    if (c) h.set("X-CSRF-Token", c[1]);
    let r = await raw(u, { ...o, headers: h, credentials: "same-origin" });
    if (url.pathname === "/auth/login" && r.status === 401) {
      const d = await r.clone().json().catch(() => ({}));
      if (d.detail === "MFA code required") {
        const code = prompt("Authenticator or recovery code:");
        if (code) r = await raw(u, { ...o, headers: h, body: JSON.stringify({ ...JSON.parse(o.body), code }) });
      }
    }
    return r;
  };
})();
