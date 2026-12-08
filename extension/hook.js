// Runs in the page's own JavaScript world at document_start. Wraps WebSocket (and JSON fetch
// responses) so the extension can READ game traffic. It never sends anything on the socket.
(() => {
  if (window.__lorcanaAdvisorHooked) return;
  window.__lorcanaAdvisorHooked = true;
  const post = (frame) => {
    try { window.postMessage({ __lorcanaAdvisorFrame: frame }, "*"); } catch (e) {}
  };
  const toWire = async (data) => {
    if (typeof data === "string") return { text: data };
    try {
      let buf = data;
      if (data instanceof Blob) buf = await data.arrayBuffer();
      if (ArrayBuffer.isView(buf)) buf = buf.buffer.slice(buf.byteOffset, buf.byteOffset + buf.byteLength);
      if (buf instanceof ArrayBuffer) {
        const bytes = new Uint8Array(buf);
        let s = "";
        for (let i = 0; i < bytes.length; i += 0x8000) s += String.fromCharCode.apply(null, bytes.subarray(i, i + 0x8000));
        return { b64: btoa(s) };
      }
    } catch (e) {}
    return { text: String(data) };
  };

  const NativeWS = window.WebSocket;
  function WrappedWS(url, protocols) {
    const ws = protocols === undefined ? new NativeWS(url) : new NativeWS(url, protocols);
    const u = String(url);
    ws.addEventListener("message", async (ev) => post({ dir: "in", url: u, t: Date.now(), ...(await toWire(ev.data)) }));
    ws.addEventListener("open", () => post({ dir: "open", url: u, t: Date.now() }));
    ws.addEventListener("close", () => post({ dir: "close", url: u, t: Date.now() }));
    const send = ws.send;
    ws.send = function (data) {
      toWire(data).then((w) => post({ dir: "out", url: u, t: Date.now(), ...w }));
      return send.call(this, data);
    };
    return ws;
  }
  WrappedWS.prototype = NativeWS.prototype;
  for (const k of ["CONNECTING", "OPEN", "CLOSING", "CLOSED"]) WrappedWS[k] = NativeWS[k];
  window.WebSocket = WrappedWS;

  // JSON over HTTP (game snapshots, replays) – read-only copy of the response
  const nativeFetch = window.fetch;
  window.fetch = async function (...args) {
    const res = await nativeFetch.apply(this, args);
    try {
      const url = String(res.url || (args[0] && args[0].url) || args[0]);
      const ct = res.headers.get("content-type") || "";
      if (ct.includes("json") && !/\.(png|jpg|webp)/.test(url)) {
        res.clone().text().then((text) => {
          if (text.length < 3e6) post({ dir: "http", url, t: Date.now(), text });
        }).catch(() => {});
      }
    } catch (e) {}
    return res;
  };

  // Auto-watch runs games in background tabs. Chrome pauses hidden tabs (no animation frames, slow timers) and pages
  // may stop updating when they see they are hidden, so a watched game only moved while its tab was in front.
  // On spectate pages and the ?autowatch start tab, the page is told it is always visible, and animation
  // frames fall back to a timer while the tab is really hidden. Your own games are left alone.
  const watching = () => location.pathname.startsWith("/spectate/") ||
    (location.pathname === "/" && new URLSearchParams(location.search).has("autowatch"));
  try {
    const hiddenGet = Object.getOwnPropertyDescriptor(Document.prototype, "hidden").get;
    const stateGet = Object.getOwnPropertyDescriptor(Document.prototype, "visibilityState").get;
    const reallyHidden = () => hiddenGet.call(document);
    Object.defineProperty(Document.prototype, "hidden", { configurable: true,
      get() { return watching() ? false : hiddenGet.call(this); } });
    Object.defineProperty(Document.prototype, "visibilityState", { configurable: true,
      get() { return watching() ? "visible" : stateGet.call(this); } });
    const hasFocus = Document.prototype.hasFocus;
    Document.prototype.hasFocus = function () { return watching() || hasFocus.call(this); };
    for (const t of ["visibilitychange", "webkitvisibilitychange", "blur", "pagehide", "freeze"]) {
      window.addEventListener(t, (e) => { if (watching() && (t !== "blur" || e.target === window)) e.stopImmediatePropagation(); }, true);
      document.addEventListener(t, (e) => { if (watching()) e.stopImmediatePropagation(); }, true);
    }
    const nativeRaf = window.requestAnimationFrame.bind(window), nativeCaf = window.cancelAnimationFrame.bind(window);
    const timed = new Map();
    let nextId = -1;
    window.requestAnimationFrame = function (cb) {
      if (!(watching() && reallyHidden())) return nativeRaf(cb);
      const id = nextId--;
      timed.set(id, setTimeout(() => { timed.delete(id); cb(performance.now()); }, 100));
      return id;
    };
    window.cancelAnimationFrame = function (id) {
      if (timed.has(id)) { clearTimeout(timed.get(id)); timed.delete(id); } else nativeCaf(id);
    };
  } catch (e) {}
})();
