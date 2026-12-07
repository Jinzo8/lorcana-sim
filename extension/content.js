// Overlay panel + glue: collects frames from hook.js, keeps the game state up to date,
// asks the local advice server for a move, shows it, and logs the game for later learning.
// It only reads the page; it never clicks or sends game actions.
(() => {
  if (window.top !== window && !location.href.includes("duels.ink")) return;
  const A = globalThis.LorcanaAdapter;
  const tracker = new A.Tracker();
  const frames = [];          // capture buffer (for mapping duels.ink's format)
  const MAX_FRAMES = 20000;
  let settings = { me: "auto", myDeck: "", oppDeck: "", auto: true, collapsed: false };
  let lastState = null, lastKey = "", lastAdviceKey = "", gameId = null, busy = false, advice = null, error = "";
  let decks = [];

  const api = (path, body) => new Promise((res) => {
    try {
      chrome.runtime.sendMessage({ lorcanaAdvisor: { path, body } }, (r) => res(r || { ok: false, error: chrome.runtime.lastError?.message || "no reply" }));
    } catch (e) { res({ ok: false, error: String(e) }); }
  });

  chrome.storage?.local.get("lorcanaAdvisorSettings", (v) => {
    if (v && v.lorcanaAdvisorSettings) settings = { ...settings, ...v.lorcanaAdvisorSettings };
    render();
  });
  const saveSettings = () => chrome.storage?.local.set({ lorcanaAdvisorSettings: settings });

  // ---------------------------------------------------------------- frames in
  window.addEventListener("message", (ev) => {
    if (ev.source !== window || !ev.data) return;
    if (ev.data.__lorcanaAdvisorFrame) onFrame(ev.data.__lorcanaAdvisorFrame);
    if (ev.data.__lorcanaAdvisorState) onState(ev.data.__lorcanaAdvisorState, "test page");   // demo/testing hook
  });

  function onFrame(f) {
    frames.push(f);
    if (frames.length > MAX_FRAMES) frames.splice(0, frames.length - MAX_FRAMES);
    if (f.dir !== "in" && f.dir !== "http") { render(); return; }
    let s = null;
    try { s = tracker.ingest(f, { me: settings.me === "auto" ? null : Number(settings.me) }); } catch (e) { console.debug("[lorcana-advisor]", e); }
    if (s) onState(s, tracker.source);
    else renderSoon();
  }

  function newGameId() {
    const m = location.pathname.match(/(?:game|match|play|duel)s?\/([A-Za-z0-9_-]{6,})/i);
    return (m ? m[1] : "game") + "-" + new Date().toISOString().replace(/[:.]/g, "-");
  }

  function onState(s, source) {
    const prev = lastState;
    const lore = (x) => x.players.reduce((a, p) => a + (p.lore || 0), 0);
    const sid = s._meta && s._meta.gameId, pid = prev && prev._meta && prev._meta.gameId;
    const newGame = sid && pid ? sid !== pid : prev && (lore(s) < lore(prev) || (s.turn && prev.turn && s.turn < prev.turn));
    if (!gameId || newGame) {
      if (gameId && prev) api("/log", { game_id: gameId, type: "end", last_state: prev });
      gameId = newGameId();
      api("/log", { game_id: gameId, type: "start", url: location.href, source, settings });
    }
    const key = JSON.stringify(s);
    if (key === lastKey) return;
    lastKey = key;
    lastState = s;
    api("/log", { game_id: gameId, type: "snapshot", state: s });
    if (s._meta && (s._meta.ended || s._meta.winner !== undefined)) {
      api("/log", { game_id: gameId, type: "result", winner: s._meta.winner ?? null, me: s.me, state: s });
    }
    render();
    if (settings.auto && s.active === s.me) requestAdvice();
  }

  // ---------------------------------------------------------------- advice
  async function requestAdvice(force) {
    if (!lastState) return;
    const body = { ...lastState, game_id: gameId };
    if (settings.myDeck) body.my_deck = settings.myDeck;
    if (settings.oppDeck) body.opp_deck = settings.oppDeck;
    if (settings.me !== "auto") body.me = Number(settings.me);
    const key = JSON.stringify(body);
    if (!force && key === lastAdviceKey) return;
    if (busy) { setTimeout(() => requestAdvice(force), 300); return; }
    busy = true; error = ""; render();
    const r = await api("/advise", body);
    busy = false;
    lastAdviceKey = key;
    if (r.ok) advice = r.data; else error = (r.data && r.data.error) || r.error || "advice failed";
    render();
  }

  function downloadCapture() {
    const blob = new Blob([JSON.stringify({ url: location.href, captured: new Date().toISOString(),
      userAgent: navigator.userAgent, frames, lastState }, null, 0)], { type: "application/json" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "duels-ink-capture-" + Date.now() + ".json";
    document.documentElement.appendChild(a); a.click(); a.remove();
  }

  // ---------------------------------------------------------------- UI
  let host, shadow, renderTimer;
  const renderSoon = () => { clearTimeout(renderTimer); renderTimer = setTimeout(render, 500); };
  const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

  // In fullscreen only the fullscreen element (and its children) is drawn, so the panel has to
  // live inside it; otherwise it sits on <html> so page re-renders of <body> can't remove it.
  const hostParent = () => document.fullscreenElement || document.documentElement;
  document.addEventListener("fullscreenchange", () => { if (host) { hostParent().appendChild(host); } });

  function ensureHost() {
    if (host && host.isConnected) { if (host.parentNode !== hostParent()) hostParent().appendChild(host); return true; }
    if (!document.documentElement || !document.body) return false;
    if (!host) {
      host = document.createElement("div");
      host.id = "lorcana-advisor";
      host.style.cssText = "position:fixed;top:12px;right:12px;z-index:2147483647;";
      shadow = host.attachShadow({ mode: "open" });
      makeDraggable();
    }
    hostParent().appendChild(host);
    if (!decks.length) api("/decks").then((r) => { if (r.ok) { decks = r.data; render(); } else { error = r.error; render(); } });
    return true;
  }

  function makeDraggable() {
    let sx, sy, ox, oy, drag = false;
    shadow.addEventListener("mousedown", (e) => {
      if (!e.composedPath().some((el) => el.classList && el.classList.contains("hdr"))) return;
      drag = true; sx = e.clientX; sy = e.clientY;
      const r = host.getBoundingClientRect(); ox = r.left; oy = r.top;
      e.preventDefault();
    });
    window.addEventListener("mousemove", (e) => {
      if (!drag) return;
      host.style.left = ox + e.clientX - sx + "px"; host.style.top = oy + e.clientY - sy + "px"; host.style.right = "auto";
    });
    window.addEventListener("mouseup", () => (drag = false));
  }

  function deckOptions(sel) {
    return `<option value="">(unknown)</option>` + decks.map((d) => `<option ${d === sel ? "selected" : ""}>${esc(d)}</option>`).join("");
  }

  function render() {
    if (!ensureHost()) { document.addEventListener("DOMContentLoaded", render, { once: true }); return; }
    const s = lastState;
    const status = s
      ? `Game read (${esc(tracker.source || "test")}) · turn ${esc(s.turn ?? "?")} · lore ${s.players[s.me].lore}–${s.players[1 - s.me].lore} · ${s.active === s.me ? "<b>your turn</b>" : "opponent's turn"}`
      : frames.length ? `Watching traffic (${frames.length} frames), no game state recognised yet` : "Waiting for a game…";
    let body = "";
    if (busy) body += `<div class="muted">Thinking…</div>`;
    if (error) body += `<div class="err">${esc(error)}</div>`;
    if (advice && !busy) {
      body += `<div class="best">${esc(advice.best?.text)}</div>`;
      if (advice.plan && advice.plan.length) body += `<div class="lbl">Suggested turn</div><ol>${advice.plan.map((p) => `<li>${esc(p)}</li>`).join("")}</ol>`;
      if (advice.ranking && advice.ranking.length > 1) {
        body += `<details><summary>Other options</summary><table>${advice.ranking.slice(0, 10).map((r) =>
          `<tr><td>${r.score == null ? "" : esc(r.score)}</td><td>${esc(r.text)}</td></tr>`).join("")}</table></details>`;
      }
      if (advice.unknown_cards && advice.unknown_cards.length) body += `<div class="warn">Cards the sim doesn't know yet (played as plain stand-ins): ${esc(advice.unknown_cards.join(", "))}</div>`;
      if (s && !(s._meta && s._meta.activeKnown) && tracker.source === "generic") body += `<div class="warn">Couldn't tell whose turn it is from the game data; assuming yours.</div>`;
      body += `<div class="muted">${esc(advice.ms ?? "")} ms</div>`;
    }
    shadow.innerHTML = `
<style>
  .box{font:13px/1.35 system-ui,sans-serif;color:#eee;background:rgba(20,22,35,.94);border:1px solid #556;border-radius:10px;width:330px;box-shadow:0 6px 24px rgba(0,0,0,.5)}
  .hdr{cursor:move;padding:7px 10px;background:#2b2f4a;border-radius:10px 10px 0 0;display:flex;justify-content:space-between;align-items:center;font-weight:600}
  .hdr button{background:none;border:0;color:#ccd;cursor:pointer;font-size:14px}
  .c{padding:8px 10px} .muted{color:#99a;font-size:11px} .err{color:#ff8a80} .warn{color:#ffd180;font-size:12px;margin-top:6px}
  .best{font-size:16px;font-weight:700;color:#ffe082;margin:6px 0}
  .lbl{color:#aab;font-size:11px;text-transform:uppercase;margin-top:6px} ol{margin:4px 0 0 18px;padding:0}
  table{font-size:12px;border-collapse:collapse} td{padding:1px 4px;vertical-align:top} td:first-child{color:#99a;text-align:right}
  .row{display:flex;gap:6px;align-items:center;margin-top:6px;flex-wrap:wrap} select,button.b{background:#33395a;color:#eee;border:1px solid #556;border-radius:5px;padding:2px 6px;font-size:12px}
  button.b{cursor:pointer} label{font-size:12px;color:#ccd}
</style>
<div class="box">
  <div class="hdr"><span>Lorcana advisor</span><button id="col">${settings.collapsed ? "▸" : "▾"}</button></div>
  ${settings.collapsed ? "" : `<div class="c">
    <div class="muted">${status}</div>
    ${body}
    <div class="row"><button class="b" id="go">Suggest move</button>
      <label><input type="checkbox" id="auto" ${settings.auto ? "checked" : ""}> auto on my turn</label></div>
    <details><summary class="muted">Settings &amp; capture</summary>
      <div class="row"><label>My deck <select id="myDeck">${deckOptions(settings.myDeck)}</select></label></div>
      <div class="row"><label>Opponent <select id="oppDeck">${deckOptions(settings.oppDeck)}</select></label></div>
      <div class="row"><label>I am player <select id="me">${["auto", "0", "1"].map((v) => `<option ${String(settings.me) === v ? "selected" : ""}>${v}</option>`).join("")}</select></label></div>
      <div class="row"><button class="b" id="cap">Save capture (${frames.length} frames)</button></div>
      <div class="muted">Advisory only: you make every move yourself.</div>
    </details>
  </div>`}
</div>`;
    const $ = (id) => shadow.getElementById(id);
    $("col").onclick = () => { settings.collapsed = !settings.collapsed; saveSettings(); render(); };
    if (settings.collapsed) return;
    $("go").onclick = () => requestAdvice(true);
    $("auto").onchange = (e) => { settings.auto = e.target.checked; saveSettings(); };
    $("myDeck").onchange = (e) => { settings.myDeck = e.target.value; saveSettings(); requestAdvice(true); };
    $("oppDeck").onchange = (e) => { settings.oppDeck = e.target.value; saveSettings(); requestAdvice(true); };
    $("me").onchange = (e) => { settings.me = e.target.value; saveSettings(); requestAdvice(true); };
    $("cap").onclick = downloadCapture;
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", render, { once: true });
  else render();
})();
