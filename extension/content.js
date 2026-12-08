// Overlay panel + glue: collects frames from hook.js, keeps the game state up to date,
// asks the local advice server for a move, shows it, and logs the game for later learning.
// It only reads the page; it never clicks or sends game actions.
(() => {
  if (window.top !== window) return;   // one overlay per tab (hook.js still runs in frames)
  const A = globalThis.LorcanaAdapter;
  const tracker = new A.Tracker();
  const frames = [];          // capture buffer (for mapping duels.ink's format)
  const MAX_FRAMES = 20000;
  let settings = { me: "auto", myDeck: "", oppDeck: "", auto: true, collapsed: false, scale: 1.25, thinking: true, tips: true, badges: true };
  let flagOpen = false, flagNote = "", flagMsg = "";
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

  // drop images and card text before sending a duels.ink snapshot to the local server
  const HEAVY = new Set(["imageUrl", "imageSmallUrl", "flavorText", "rulesText", "foil", "tcgplayer", "franchises",
    "specialAbilities", "preferences", "playerRanks", "triggerBagView"]);
  const slim = (snap) => JSON.parse(JSON.stringify(snap, (k, v) => (HEAVY.has(k) ? undefined : v)));
  const wire = (s) => (s.duels ? { duels: slim(s.duels) } : s);

  function onState(s, source) {
    const prev = lastState;
    const lore = (x) => x.players.reduce((a, p) => a + (p.lore || 0), 0);
    const sid = s._meta && s._meta.gameId;
    if (sid && sid !== (prev && prev._meta && prev._meta.gameId)) {
      if (gameId && prev) api("/log", { game_id: gameId, type: "end", last_state: wire(prev) });
      gameId = sid;
      advice = null;
      api("/log", { game_id: gameId, type: "start", url: location.href, source, settings });
    } else if (!sid && (!gameId || (prev && (lore(s) < lore(prev) || (s.turn && prev.turn && s.turn < prev.turn))))) {
      if (gameId && prev) api("/log", { game_id: gameId, type: "end", last_state: prev });
      gameId = newGameId();
      api("/log", { game_id: gameId, type: "start", url: location.href, source, settings });
    }
    const key = JSON.stringify(s.duels ? slim(s.duels) : s);
    if (key === lastKey) return;
    lastKey = key;
    lastState = s;
    if (advice) adviceStale = true;
    const ended = s._meta && (s._meta.ended || s._meta.winner !== undefined);
    if (!loggedResult) api("/log", { game_id: gameId, type: "snapshot", ...(s.duels ? { duels: JSON.parse(key) } : { state: s }) });
    if (ended && !loggedResult) {
      loggedResult = true;
      api("/log", { game_id: gameId, type: "result", winner: s._meta.winner ?? null, me: s.me });
    }
    if (!ended) loggedResult = false;
    render();
    const mine = s.phase === "mulligan" || (s.phase !== "wait" && s.phase !== "finished" && s.active === s.me && !(s._meta && s._meta.prompt));
    if (settings.auto && mine) requestAdvice();
  }
  let loggedResult = false;

  // ---------------------------------------------------------------- advice
  async function requestAdvice(force) {
    if (!lastState) return;
    const body = { ...wire(lastState), game_id: gameId };
    if (settings.myDeck) body.my_deck = settings.myDeck;
    if (settings.oppDeck) body.opp_deck = settings.oppDeck;
    if (settings.me !== "auto") body.me = Number(settings.me);
    const key = JSON.stringify(body);
    if (!force && key === lastAdviceKey) return;
    if (busy) { pending = true; return; }
    busy = true; error = ""; render();
    const forState = lastKey;
    const r = await api("/advise", body);
    busy = false;
    lastAdviceKey = key;
    if (r.ok) { advice = r.data; adviceFor = key; adviceStale = forState !== lastKey; } else error = (r.data && r.data.error) || r.error || "advice failed";
    render();
    if (pending) { pending = false; requestAdvice(); }   // the game moved on while we were thinking
  }
  let pending = false, adviceFor = "", adviceStale = false;

  function downloadCapture() {
    const blob = new Blob([JSON.stringify({ url: location.href, captured: new Date().toISOString(),
      userAgent: navigator.userAgent, frames, lastState }, null, 0)], { type: "application/json" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "duels-ink-capture-" + Date.now() + ".json";
    document.documentElement.appendChild(a); a.click(); a.remove();
  }


  // ---------------------------------------------------------------- mulligan badges
  // During your mulligan, a Keep / Put back badge sits on each card of your hand on the page itself.
  // duels.ink's page layout is not documented, so each hand card (by its instanceId from the game
  // data) is found on screen by, in order: an element carrying the instanceId in a data attribute,
  // an <img> showing that card's picture (or with the card's name as alt text), or an element whose
  // inline style uses the picture. Copies of the same card are matched left to right. The badges
  // layer ignores the mouse, so it never gets in the way of clicking the cards.
  let badgeHost, badgeShadow, badgeTimer, badgeHtml = "", badgeFound = null;

  const picKey = (u) => {
    try { return new URL(u, location.href).pathname.split("/").filter(Boolean).slice(-2).join("/").toLowerCase(); }
    catch (e) { return ""; }
  };
  const onScreen = (el) => {
    const r = el.getBoundingClientRect();
    return r.width >= 24 && r.height >= 24 && r.bottom > 0 && r.right > 0 && r.top < innerHeight && r.left < innerWidth ? r : null;
  };

  function badgeCards() {
    const md = advice && advice.mulligan_detail;
    if (!settings.badges || !md || !md.cards || !lastState || lastState.phase !== "mulligan") return null;
    return md.cards;
  }

  function findCardOnPage(card, used) {
    const hand = (lastState && lastState.duels && lastState.duels.myPlayer && lastState.duels.myPlayer.hand) || [];
    const hc = hand.find((h) => h && card.ref != null && h.instanceId === card.ref) || {};
    let found = [];
    if (card.ref != null) {
      for (const a of ["data-instance-id", "data-instanceid", "data-card-instance-id", "data-card-id", "data-id", "id"]) {
        try { found.push(...document.querySelectorAll(`[${a}="${CSS.escape(String(card.ref))}"]`)); } catch (e) { /* bad selector */ }
      }
    }
    const pics = [hc.imageUrl, hc.imageSmallUrl].filter(Boolean).map(picKey).filter(Boolean);
    const names = [hc.fullName, hc.name, card.name].filter(Boolean).map((n) => String(n).toLowerCase());
    if (!found.length) {
      for (const img of document.images) {
        const k = picKey(img.currentSrc || img.src);
        if ((k && pics.includes(k)) || (img.alt && names.includes(img.alt.toLowerCase()))) found.push(img);
      }
    }
    if (!found.length) {
      for (const k of pics) {
        try { found.push(...document.querySelectorAll(`[style*="${CSS.escape(k)}"]`)); } catch (e) { /* bad selector */ }
      }
    }
    found = found.filter((el) => !used.has(el)).map((el) => [el, onScreen(el)]).filter((x) => x[1]);
    found.sort((a, b) => a[1].left - b[1].left);
    if (!found.length) return null;
    used.add(found[0][0]);
    return found[0][1];
  }

  function updateBadges() {
    const cards = badgeCards();
    if (!cards) {
      badgeFound = null;
      if (badgeTimer) { clearInterval(badgeTimer); badgeTimer = null; }
      if (badgeHost) { badgeHost.remove(); badgeHost = null; badgeHtml = ""; }
      return;
    }
    if (!badgeHost) {
      badgeHost = document.createElement("div");
      badgeHost.id = "lorcana-advisor-badges";
      badgeHost.style.cssText = "position:fixed;inset:0;pointer-events:none;z-index:2147483646;";
      badgeShadow = badgeHost.attachShadow({ mode: "open" });
    }
    if (badgeHost.parentNode !== hostParent()) hostParent().appendChild(badgeHost);
    if (!badgeTimer) badgeTimer = setInterval(updateBadges, 300);   // follow the cards as the page moves them
    const used = new Set();
    let html = "", n = 0;
    const dim = busy || adviceStale ? " stale" : "";
    for (const c of cards) {
      const r = findCardOnPage(c, used);
      if (!r) continue;
      n++;
      const fs = Math.max(10, Math.min(16, r.width / 9));
      const delta = c.delta == null ? "" : `<small>put back: ${c.delta > 0 ? "+" : ""}${Number(c.delta).toFixed(1)}%</small>`;
      html += `<div class="b ${c.keep ? "keep" : "back"}${dim}" style="left:${Math.round(r.left + r.width / 2)}px;top:${Math.round(r.top + 6)}px;font-size:${fs.toFixed(1)}px">`
        + `${c.keep ? "Keep" : "Put back"}${delta}</div>`;
    }
    if (badgeFound !== n) { badgeFound = n; renderSoon(); }
    if (html === badgeHtml) return;
    badgeHtml = html;
    badgeShadow.innerHTML = `<style>
  .b{position:fixed;transform:translateX(-50%);font:700 1em/1.15 system-ui,sans-serif;color:#fff;padding:.25em .6em;border-radius:999px;
     text-align:center;white-space:nowrap;box-shadow:0 2px 8px rgba(0,0,0,.6);border:2px solid rgba(255,255,255,.85)}
  .b small{display:block;font-weight:600;font-size:.72em;opacity:.9}
  .keep{background:#2e7d32} .back{background:#c62828} .stale{opacity:.45}
</style>${html}`;
  }

  // ---------------------------------------------------------------- UI
  let host, shadow, renderTimer;
  const renderSoon = () => { clearTimeout(renderTimer); renderTimer = setTimeout(render, 500); };
  const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

  // In fullscreen only the fullscreen element (and its children) is drawn, so the panel has to
  // live inside it; otherwise it sits on <html> so page re-renders of <body> can't remove it.
  const hostParent = () => document.fullscreenElement || document.documentElement;
  document.addEventListener("fullscreenchange", () => {
    if (host) hostParent().appendChild(host);
    if (badgeHost) hostParent().appendChild(badgeHost);
  });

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
      ? `Game read (${esc(tracker.source || "test")}) · turn ${esc(s.turn ?? "?")} · lore ${s.players[s.me].lore}–${s.players[1 - s.me].lore} · ${
          s.phase === "finished" ? "game over" : s.phase === "mulligan" ? "<b>your mulligan</b>" : s.phase === "wait" ? "opponent's mulligan"
          : s._meta && s._meta.prompt ? "<b>finish your choice</b>" : s.active === s.me ? "<b>your turn</b>" : "opponent's turn"}`
      : frames.length ? `Watching traffic (${frames.length} frames), no game state recognised yet` : "Waiting for a game…";
    let body = "";
    if (busy) body += `<div class="muted">Thinking…</div>`;
    if (error) body += `<div class="err">${esc(error)}</div>`;
    if (s && s._meta && s._meta.prompt) body += `<div class="note">Finish the choice on screen first.</div>`;
    else if (s && s.phase !== "mulligan" && s.active !== s.me && s.phase !== "finished") body += `<div class="note">Opponent's turn: next suggestion when your turn starts.</div>`;
    if (advice) {
      const stale = busy || adviceStale ? " stale" : "";
      if (adviceStale && !busy) body += `<div class="muted">Last suggestion (the board has changed since):</div>`;
      body += `<div class="best${stale}">${esc(advice.best?.text)}</div>`;
      const md = advice.mulligan_detail;
      if (md && md.cards) {
        if (settings.badges && s && s.phase === "mulligan" && badgeFound === 0)
          body += `<div class="muted">Couldn't find your cards on the page to badge them, so the calls are only listed here.</div>`;
        body += `<div class="lbl">Card by card (${md.going_first ? "you go first" : "you go second"})</div><table class="mull">${md.cards.map((c) =>
          `<tr><td class="${c.keep ? "keep" : "back"}">${c.keep ? "Keep" : "Put back"}</td><td><b>${esc(c.name)}</b><div class="why">${esc(c.reason)}</div></td></tr>`).join("")}</table>`;
        if (md.options && md.options.length) {
          body += `<div class="lbl">Other choices (estimated win chance)</div><table>${md.options.map((o, i) =>
            `<tr${i === 0 ? ' class="pick"' : ""}><td>${esc(o.pct)}%</td><td>${esc(o.text)}${i === 0 ? " ← suggested" : ""}</td></tr>`).join("")}`
            + (md.options.some((o) => o.text === "Keep all 7") ? "" : `<tr><td>${esc(md.keep_all_pct)}%</td><td>Keep all 7</td></tr>`) + `</table>`
            + `<div class="muted">Choices within about 1% of each other are close calls: pick whichever fits your read of the matchup.</div>`;
        }
      }
      if (advice.warnings && advice.warnings.length) body += `<div class="caution"><b>Low confidence.</b> ${advice.warnings.map(esc).join(" ")}</div>`;
      if (advice.race) body += `<div class="race">${esc(advice.race.text)}</div>`;
      if (advice.plan && advice.plan.length) body += `<div class="lbl">Suggested turn</div><ol>${advice.plan.map((p) => `<li>${esc(p)}</li>`).join("")}</ol>`;
      if (advice.thinking && advice.thinking.length) {
        body += `<details class="think" ${settings.thinking ? "open" : ""} id="thinkBox"><summary>What I'm thinking <span class="muted">(live reasoning for this position)</span></summary><ul>${advice.thinking.map((t) =>
          `<li><b>${esc(t.topic)}:</b> ${esc(t.text)}</li>`).join("")}</ul></details>`;
      }
      if (advice.ranking && advice.ranking.length > 1) {
        body += `<details><summary>Other options</summary><table>${advice.ranking.slice(0, 10).map((r) =>
          `<tr><td>${r.score == null ? "" : esc(r.score)}</td><td>${esc(r.text)}</td></tr>`).join("")}</table></details>`;
      }
      if (advice.unknown_cards && advice.unknown_cards.length) body += `<div class="warn">Cards the sim doesn't know yet: ${esc(advice.unknown_cards.join(", "))}</div>`;
      if (s && !(s._meta && s._meta.activeKnown) && tracker.source === "generic") body += `<div class="warn">Couldn't tell whose turn it is from the game data; assuming yours.</div>`;
      if (advice.matchup_tips && advice.matchup_tips.length) {
        body += `<details class="tips" ${settings.tips ? "open" : ""} id="tipsBox"><summary>Matchup tips <span class="muted">(learned from sims: ${esc(advice.my_deck || "?")}${advice.opp_deck ? " vs " + esc(advice.opp_deck) : ""})</span></summary><ul>${advice.matchup_tips.map((t) =>
          `<li><b>${esc(t.topic)}:</b> ${esc(t.text)}</li>`).join("")}</ul></details>`;
      }
      if (advice.opp_deck_guess) body += `<div class="muted">Opponent looks like: ${esc(advice.opp_deck_guess)}</div>`;
      body += `<div class="muted">${esc(advice.ms ?? "")} ms</div>`;
    }
    const active = shadow.activeElement;
    const hadFocus = active && active.id === "flagNote";
    const caret = hadFocus ? active.selectionStart : 0;
    const scrollTop = shadow.querySelector(".box")?.scrollTop || 0;
    host.style.setProperty("--z", settings.scale || 1);
    shadow.innerHTML = `
<style>
  .box{font:14px/1.4 system-ui,sans-serif;color:#eee;background:rgba(20,22,35,.95);border:1px solid #556;border-radius:10px;width:400px;max-height:calc(100vh / var(--z) - 30px);overflow-y:auto;box-shadow:0 6px 24px rgba(0,0,0,.5);zoom:var(--z)}
  .hdr{cursor:move;padding:7px 10px;background:#2b2f4a;border-radius:10px 10px 0 0;display:flex;justify-content:space-between;align-items:center;font-weight:600}
  .hdr button{background:none;border:0;color:#ccd;cursor:pointer;font-size:14px;margin-left:4px}
  .mull td{padding:3px 4px;border-top:1px solid #33395a} .mull td:first-child{font-weight:700;white-space:nowrap;text-align:left}
  .keep{color:#a5d6a7!important} .back{color:#ef9a9a!important} .why{color:#bbc;font-size:12px}
  tr.pick td{color:#ffe082} .think{margin-top:6px;border-left:3px solid #7e8cff;padding:2px 8px;background:rgba(126,140,255,.08)}
  .think summary{font-weight:700;color:#c5cae9;cursor:pointer} .think li,.tips li{margin:3px 0}
  .tips{margin-top:6px;border-left:3px solid #66bb6a;padding:2px 8px;background:rgba(102,187,106,.08)}
  .tips summary{font-weight:700;color:#c8e6c9;cursor:pointer}
  button.flag{background:#4a2f33;border-color:#7a4a50} .flagbox textarea{width:100%;box-sizing:border-box;background:#1b1e2e;color:#eee;border:1px solid #556;border-radius:5px;font:13px system-ui;margin-top:4px}
  .c{padding:8px 10px} .muted{color:#99a;font-size:11px} .err{color:#ff8a80} .warn{color:#ffd180;font-size:12px;margin-top:6px}
  .caution{color:#ffab91;font-size:12px;border-left:3px solid #ff7043;padding:3px 6px;margin:4px 0;background:rgba(255,112,67,.08)}
  .best{font-size:18px;font-weight:700;color:#ffe082;margin:6px 0} .best.stale{opacity:.45} .note{color:#c5e1a5;margin:4px 0}
  .race{font-size:12px;color:#b3c7ff;margin-bottom:4px} ul{margin:4px 0 0 16px;padding:0;font-size:13px}
  .lbl{color:#aab;font-size:11px;text-transform:uppercase;margin-top:6px} ol{margin:4px 0 0 18px;padding:0}
  table{font-size:12px;border-collapse:collapse} td{padding:1px 4px;vertical-align:top} td:first-child{color:#99a;text-align:right}
  .row{display:flex;gap:6px;align-items:center;margin-top:6px;flex-wrap:wrap} select,button.b{background:#33395a;color:#eee;border:1px solid #556;border-radius:5px;padding:2px 6px;font-size:12px}
  button.b{cursor:pointer} label{font-size:12px;color:#ccd}
</style>
<div class="box">
  <div class="hdr"><span>Lorcana advisor</span><span><button id="smaller" title="Smaller text">A−</button><button id="bigger" title="Bigger text">A+</button><button id="col">${settings.collapsed ? "▸" : "▾"}</button></span></div>
  ${settings.collapsed ? "" : `<div class="c">
    <div class="muted">${status}</div>
    ${body}
    <div class="row"><button class="b" id="go">Suggest move</button>
      <label><input type="checkbox" id="auto" ${settings.auto ? "checked" : ""}> auto on my turn</label>
      <button class="b flag" id="flag" ${advice ? "" : "disabled"}>This looks wrong</button></div>
    ${flagOpen ? `<div class="flagbox"><div class="muted">What looks wrong? (optional) Saves this position, the suggestion and the reasoning for review.</div>
      <textarea id="flagNote" rows="3" placeholder="e.g. it should challenge Flash instead of questing">${esc(flagNote)}</textarea>
      <div class="row"><button class="b" id="flagSend">Save</button><button class="b" id="flagCancel">Cancel</button></div></div>` : ""}
    ${flagMsg ? `<div class="note">${esc(flagMsg)}</div>` : ""}
    <details><summary class="muted">Settings &amp; capture</summary>
      <div class="row"><label>My deck <select id="myDeck">${deckOptions(settings.myDeck)}</select></label></div>
      <div class="row"><label>Opponent <select id="oppDeck">${deckOptions(settings.oppDeck)}</select></label></div>
      <div class="row"><label><input type="checkbox" id="badges" ${settings.badges ? "checked" : ""}> Keep / put back badges on the cards in my mulligan</label></div>
      <div class="row"><label>I am player <select id="me">${["auto", "0", "1"].map((v) => `<option ${String(settings.me) === v ? "selected" : ""}>${v}</option>`).join("")}</select></label></div>
      <div class="row"><button class="b" id="cap">Save capture (${frames.length} frames)</button></div>
      <div class="muted">Advisory only: you make every move yourself.</div>
    </details>
  </div>`}
</div>`;
    const $ = (id) => shadow.getElementById(id);
    shadow.querySelector(".box").scrollTop = scrollTop;
    updateBadges();
    $("col").onclick = () => { settings.collapsed = !settings.collapsed; saveSettings(); render(); };
    const zoomBy = (d) => { settings.scale = Math.min(2, Math.max(0.8, Math.round(((settings.scale || 1) + d) * 100) / 100)); saveSettings(); render(); };
    $("smaller").onclick = () => zoomBy(-0.1);
    $("bigger").onclick = () => zoomBy(0.1);
    if (settings.collapsed) return;
    const tb = $("thinkBox");
    if (tb) tb.ontoggle = () => { if (settings.thinking !== tb.open) { settings.thinking = tb.open; saveSettings(); } };
    const mb = $("tipsBox");
    if (mb) mb.ontoggle = () => { if (settings.tips !== mb.open) { settings.tips = mb.open; saveSettings(); } };
    $("flag").onclick = () => { flagOpen = !flagOpen; flagMsg = ""; render(); if (flagOpen) $("flagNote")?.focus(); };
    if (flagOpen) {
      $("flagNote").oninput = (e) => { flagNote = e.target.value; };
      $("flagCancel").onclick = () => { flagOpen = false; render(); };
      $("flagSend").onclick = async () => {
        const body = { game_id: gameId, note: flagNote, advice, ...(lastState ? wire(lastState) : {}) };
        const r = await api("/flag", body);
        flagOpen = false; flagNote = "";
        flagMsg = r.ok ? "Saved for review. Thanks!" : "Couldn't save: " + ((r.data && r.data.error) || r.error);
        render();
        setTimeout(() => { flagMsg = ""; render(); }, 6000);
      };
      if (hadFocus) { const t = $("flagNote"); t.focus(); t.setSelectionRange(caret, caret); }
    }
    $("go").onclick = () => requestAdvice(true);
    $("auto").onchange = (e) => { settings.auto = e.target.checked; saveSettings(); };
    $("myDeck").onchange = (e) => { settings.myDeck = e.target.value; saveSettings(); requestAdvice(true); };
    $("oppDeck").onchange = (e) => { settings.oppDeck = e.target.value; saveSettings(); requestAdvice(true); };
    $("badges").onchange = (e) => { settings.badges = e.target.checked; saveSettings(); updateBadges(); };
    $("me").onchange = (e) => { settings.me = e.target.value; saveSettings(); requestAdvice(true); };
    $("cap").onclick = downloadCapture;
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", render, { once: true });
  else render();
})();
