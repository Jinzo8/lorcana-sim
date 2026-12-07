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
})();
