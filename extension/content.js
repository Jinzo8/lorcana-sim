// Overlay panel + glue: collects frames from hook.js, keeps the game state up to date,
// asks the local advice server for a move, shows it, and logs the game for later learning.
// It only reads the page; it never clicks or sends game actions.
(() => {
  if (window.top !== window) return;   // one overlay per tab (hook.js still runs in frames)
  const A = globalThis.LorcanaAdapter;
  const tracker = new A.Tracker();
  const frames = [];          // capture buffer (for mapping duels.ink's format)
  const MAX_FRAMES = 20000;
  let settings = { me: "auto", myDeck: "", oppDeck: "", auto: true, collapsed: false, scale: 1.25, thinking: true, tips: true, spectate: false, badges: true, hover: true,
    autoWatch: false, minElo: 2200, queue: "S14" };
  // a duels.ink /spectate/ page is always log-only (no advice), whatever the Spectating checkbox says
  const onSpectatePage = /^\/spectate\//.test(location.pathname);
  const spectating = () => settings.spectate || onSpectatePage;
  let flagOpen = false, flagNote = "", flagMsg = "";
  let lastState = null, lastKey = "", lastAdviceKey = "", gameId = null, busy = false, advice = null, error = "";
  let decks = [];
  let facts = null, factsTimer = null;
  // remembered for this game: cards the opponent was seen inking (they turn face down a turn later),
  // and how many cards the opponent put back in their mulligan (read from the game's log entries)
  let oppInk = new Map(), oppMull = null, logSeen = new Set();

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
    try { for (const m of A.decodeFrame(f)) scanLogs(m, 0); } catch (e) { /* not a log-carrying frame */ }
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
      oppInk = new Map(); oppMull = null; logSeen = new Set();
      api("/log", { game_id: gameId, type: "start", url: location.href, source, settings, spectate: spectating() });
      if (onSpectatePage) logSpectatedPlayers(gameId);
    } else if (!sid && (!gameId || (prev && (lore(s) < lore(prev) || (s.turn && prev.turn && s.turn < prev.turn))))) {
      if (gameId && prev) api("/log", { game_id: gameId, type: "end", last_state: prev });
      gameId = newGameId();
      oppInk = new Map(); oppMull = null; logSeen = new Set();
      api("/log", { game_id: gameId, type: "start", url: location.href, source, settings, spectate: spectating() });
    }
    if (s.duels) rememberOppInk(s.duels);
    const key = JSON.stringify(s.duels ? slim(s.duels) : s);
    // duels.ink sends spectators decoy states (fake "decoy-..." card ids, no live updates) since 2026-12-08
    if (spectating() && /"decoy-[0-9]/.test(key)) decoySeen = true;
    if (key === lastKey) return;
    lastKey = key;
    lastState = s;
    if (advice) adviceStale = true;
    const ended = s._meta && (s._meta.ended || s._meta.winner !== undefined);
    if (!loggedResult) api("/log", { game_id: gameId, type: "snapshot", ...(s.duels ? { duels: JSON.parse(key) } : { state: s }) });
    if (ended && !loggedResult) {
      loggedResult = true;
      api("/log", { game_id: gameId, type: "result", winner: s._meta.winner ?? null, me: s.me, source });
      if (onSpectatePage) scheduleNextGame();
    }
    if (!ended) loggedResult = false;
    render();
    if (s.duels) { clearTimeout(factsTimer); factsTimer = setTimeout(requestFacts, 250); }
    const mine = s.phase === "mulligan" || (s.phase !== "wait" && s.phase !== "finished" && s.active === s.me && !(s._meta && s._meta.prompt));
    // spectator mode: log both players for the human-opponent model (tools/human_model.py), never ask for advice
    if (settings.auto && mine && !spectating()) requestAdvice();
    // a prompt on screen gets no advice, but BRAIN (server started with --brain) may answer the choice itself
    if (settings.auto && !spectating() && s.duels && s._meta && s._meta.prompt) requestBrainPrompt();
    else { brainPrompt = null; brainPromptFor = ""; }
  }
  let loggedResult = false, decoySeen = false;

  // ---------------------------------------------------------------- spectating: who is playing, and Auto-watch
  // duels.ink lists its live games at /api/spectate/games (the page's own "next game" picker reads the same list).
  async function spectateGames() {
    try {
      const r = await fetch("/api/spectate/games", { credentials: "same-origin" });
      if (!r.ok) return [];
      return (await r.json()).games || [];
    } catch (e) { return []; }
  }
  const playerInfo = (p) => p && { name: p.name ?? null, mmr: p.mmr ?? null, peak: p.peakMmr ?? null,
    games: p.gamesPlayed ?? null, wins: p.wins ?? null, losses: p.losses ?? null, inks: p.inkColors ?? null };
  async function logSpectatedPlayers(gid) {
    const id = location.pathname.split("/")[2];
    const g = (await spectateGames()).find((x) => x.gameId === id);
    // watch the seat named in ?focus=..., if any
    const focus = new URLSearchParams(location.search).get("focus");
    if (g && focus && g.player2 && g.player2.name === focus) tracker.spectateSeat = 2;
    if (g) api("/log", { game_id: gid, type: "players", queue: g.queueShortName ?? null, average_elo: g.averageElo ?? null,
      players: [playerInfo(g.player1), playerInfo(g.player2)] });
  }
  // Several tabs can Auto-watch at once: each tab claims the game it shows (chrome.storage, shared by all tabs) and
  // renews the claim every minute; a tab looking for its next game skips games other tabs hold. Claims run out
  // after 5 minutes without renewal (tab closed or moved on).
  const CLAIMS = "lorcanaWatchClaims", CLAIM_MS = 5 * 60 * 1000;
  const tabId = Math.random().toString(36).slice(2);
  const readClaims = () => new Promise((res) => {
    try { chrome.storage.local.get(CLAIMS, (v) => res((v && v[CLAIMS]) || {})); } catch (e) { res({}); }
  });
  async function liveClaims() {
    const now = Date.now(), out = {};
    for (const [g, c] of Object.entries(await readClaims())) if (c && c.until > now) out[g] = c;
    return out;
  }
  async function claim(gid) {
    if (!gid) return;
    const c = await liveClaims();
    c[gid] = { tab: tabId, until: Date.now() + CLAIM_MS };
    try { chrome.storage?.local.set({ [CLAIMS]: c }); } catch (e) {}
  }
  const claimedByOthers = (c, gid) => c[gid] && c[gid].tab !== tabId;
  if (onSpectatePage) {
    const here0 = location.pathname.split("/")[2];
    claim(here0);
    setInterval(() => { if (location.pathname.split("/")[2] === here0) claim(here0); }, 60 * 1000);
  }

  // only games in the chosen format: duels.ink's queueShortName starts with it (e.g. "S14" matches S14-BO1 and
  // S14-BO3, Core Set 14; "JA-BO1" is another format). Empty = any format.
  const queueOk = (g) => { const q = String(settings.queue || "").trim().toUpperCase();
    return !q || String(g.queueShortName || "").toUpperCase().startsWith(q); };
  let nextTimer = null, nextNote = "";
  async function scheduleNextGame() {
    if (!settings.autoWatch || nextTimer) return;
    const here = location.pathname.split("/")[2];
    // the highest-rated game at or above the minimum rating, preferring ones that just started (whole games
    // are worth the most), then any that is still far from the end
    const pick = async () => {
      const claims = await liveClaims();
      const ok = (await spectateGames()).filter((g) => g.gameId !== here && !claimedByOthers(claims, g.gameId) &&
        (g.averageElo ?? 0) >= (settings.minElo || 0) && queueOk(g));
      const byElo = (a, b) => (b.averageElo ?? 0) - (a.averageElo ?? 0);
      const fresh = ok.filter((g) => (g.currentTurn ?? 99) <= 3).sort(byElo);
      const early = ok.filter((g) => Math.max(g.player1?.lore ?? 0, g.player2?.lore ?? 0) < 10).sort(byElo);
      return fresh[0] || early[0];
    };
    // wait a few seconds so the result reaches the log, then move on (before duels.ink's own 10 s countdown)
    nextTimer = setTimeout(async function go() {
      const g = await pick();
      if (!g) {   // nothing good yet: look again in 30 s
        nextNote = `Auto-watch: no live ${settings.queue || ""} game at ${settings.minElo}+ yet, checking again in 30 s`;
        render();
        nextTimer = setTimeout(go, 30000);
        return;
      }
      // claim it first, then look again: if another tab claimed it in the same moment, the later claim loses
      await claim(g.gameId);
      await new Promise((r) => setTimeout(r, 300));
      const c = await liveClaims();
      if (c[g.gameId] && c[g.gameId].tab !== tabId) { nextTimer = setTimeout(go, 1000); return; }
      location.href = "/spectate/" + g.gameId;
    }, 3000 + Math.random() * 2000);   // spread tabs that finish together
    nextNote = onSpectatePage ? "Auto-watch: opening the next top game…" : "Auto-watch: picking a live game…";
    render();
  }


  // ---------------------------------------------------------------- remembered opponent info
  function rememberOppInk(d) {
    (d.opponent && d.opponent.inkwell || []).forEach((c, i) => {
      if (!c || typeof c.card !== "object" || !c.card) return;
      const id = c.card.id || c.card.definitionId;
      if (!id) return;
      const ref = c.card.instanceId != null ? String(c.card.instanceId) : `t${d.turnNumber}-${i}`;
      oppInk.set(ref, { id, ref });
    });
  }
  // duels.ink game log entries look like {type: "MULLIGAN" | "CARD_INKED", player, message, cardRefs}
  function scanLogs(v, depth) {
    if (!v || typeof v !== "object" || depth > 6) return;
    if (Array.isArray(v)) { for (const x of v) scanLogs(x, depth + 1); return; }
    const t = v.type || v.actionType;
    if ((t === "MULLIGAN" || t === "CARD_INKED") && v.player != null) {
      const key = JSON.stringify([t, v.player, v.message, v.turn ?? v.turnNumber, v.cardRefs, v.timestamp ?? v.time ?? v.id]);
      const meId = tracker.duels && tracker.duels.viewingAs;
      if (!logSeen.has(key) && meId != null && v.player !== meId) {
        logSeen.add(key);
        const refs = Array.isArray(v.cardRefs) ? v.cardRefs : [];
        if (t === "MULLIGAN") {
          const m = String(v.message || "").match(/(\d+)/);
          oppMull = refs.length ? refs.length : m ? Number(m[1]) : /kept|keep/i.test(v.message || "") ? 0 : oppMull;
        } else {
          for (const r of refs) {
            const id = r && (r.id || r.definitionId || r.cardId);
            if (id) oppInk.set(r.instanceId != null ? String(r.instanceId) : "log" + logSeen.size, { id, ref: r.instanceId });
          }
        }
      }
    }
    for (const k in v) if (v[k] && typeof v[k] === "object") scanLogs(v[k], depth + 1);
  }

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

  // BRAIN's answer to a prompt on screen: the server's /brain, a snapshot at a time (the newest wins)
  let brainPrompt = null, brainPromptFor = "";
  async function requestBrainPrompt() {
    const forKey = lastKey;
    if (forKey === brainPromptFor) return;
    brainPromptFor = forKey;
    const r = await api("/brain", { duels: JSON.parse(forKey) });
    if (forKey !== lastKey) return;   // the screen moved on
    brainPrompt = r.ok && r.data ? r.data.brain : null;
    render();
  }

  // counting-only facts (deck, discard, lethal, ink) for the hover info and warnings: cheap, so asked on every change
  async function requestFacts() {
    if (!lastState || !lastState.duels) return;
    const body = { duels: slim(lastState.duels), opp_inked: [...oppInk.values()] };
    if (settings.myDeck) body.my_deck = settings.myDeck;
    if (settings.oppDeck) body.opp_deck = settings.oppDeck;
    const r = await api("/facts", body);
    if (r.ok) { facts = r.data; render(); }
  }

  function downloadCapture() {
    const blob = new Blob([JSON.stringify({ url: location.href, captured: new Date().toISOString(),
      userAgent: navigator.userAgent, frames, lastState, dom: domOutline() }, null, 0)], { type: "application/json" });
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


  // ---------------------------------------------------------------- hover info
  // Hovering a card, a deck or a discard pile on the page shows a small note by the mouse with
  // counts from the advice server's /facts (advisor/facts.py). The hovered thing is recognised from
  // the page itself: a card by its instanceId in a data attribute or by its picture, a pile by
  // "deck" / "discard" in its class, id, label or title. Whose it is comes from the game data when
  // the card is only on one side, else from words like "opponent" around it, else from the half of
  // the screen it sits in (the opponent's side is the top half).
  let tipHost, tipShadow, hoverEl = null, hoverRaf = 0, lastMouse = { x: 0, y: 0 };

  function cardIndex() {
    const d = lastState && lastState.duels;
    const byRef = new Map(), byPic = new Map();
    if (!d) return { byRef, byPic };
    const add = (c, owner) => {
      if (c && typeof c.card === "object" && c.card) c = c.card;
      if (!c || typeof c !== "object") return;
      const id = c.id || c.definitionId;
      if (!id) return;
      if (c.instanceId != null) byRef.set(String(c.instanceId), { id, owner });
      for (const u of [c.imageUrl, c.imageSmallUrl]) {
        const k = u && picKey(u);
        if (!k) continue;
        const e = byPic.get(k) || { id, owners: new Set() };
        e.owners.add(owner); byPic.set(k, e);
      }
      for (const u of c.cardsUnder || []) add(u, owner);
    };
    for (const [p, owner] of [[d.myPlayer || {}, "me"], [d.opponent || {}, "opp"]]) {
      for (const z of ["hand", "field", "items", "discard", "inkwell"]) for (const c of p[z] || []) add(c, owner);
    }
    return { byRef, byPic };
  }

  const attrText = (el) => {
    if (!el.getAttribute) return "";
    let t = `${el.id || ""} ${typeof el.className === "string" ? el.className : ""} ${el.getAttribute("aria-label") || ""} ${el.getAttribute("title") || ""} ${el.getAttribute("alt") || ""}`;
    for (const a of el.attributes || []) if (a.name.startsWith("data-")) t += ` ${a.name} ${String(a.value).slice(0, 60)}`;
    return t.toLowerCase();
  };
  function ownerNear(el) {
    for (let e = el, i = 0; e && i < 10; e = e.parentElement, i++) {
      const t = attrText(e);
      if (/\b(opponent|opp|enemy|rival|top-player|player-?2-?side)\b|opponent/.test(t)) return "opp";
      if (/\b(my|self|me|own|bottom-player)\b|myplayer|my-/.test(t)) return "me";
    }
    const r = el.getBoundingClientRect();
    return r.top + r.height / 2 < innerHeight / 2 ? "opp" : "me";
  }

  function identify(target) {
    const { byRef, byPic } = cardIndex();
    for (let el = target, i = 0; el && el.nodeType === 1 && i < 8; el = el.parentElement, i++) {
      if (el === host || el === badgeHost || el === tipHost) return null;
      for (const a of el.attributes || []) {
        if ((a.name.startsWith("data-") || a.name === "id") && byRef.has(a.value)) return { kind: "card", el, ...byRef.get(a.value) };
      }
      const pics = [];
      if (el.tagName === "IMG") pics.push(el.currentSrc || el.src);
      if (i < 3) {
        const bg = getComputedStyle(el).backgroundImage;
        const m = bg && bg.match(/url\(["']?([^"')]+)/);
        if (m) pics.push(m[1]);
      }
      for (const u of pics) {
        const e = byPic.get(picKey(u));
        if (e) return { kind: "card", el, id: e.id, owner: e.owners.size === 1 ? [...e.owners][0] : ownerNear(el) };
      }
      const t = attrText(el);
      if (/discard/.test(t)) return { kind: "discard", el, owner: ownerNear(el) };
      if (/ink-?well|ink_well|(^|[^a-z.])inks?([^a-z.]|$)|ink-?(pile|zone|area|row)/.test(t)) return { kind: "inkwell", el, owner: ownerNear(el) };
      if (/(^|[^a-z])(deck|library|draw-?pile)([^a-z]|$)/.test(t) && !/deck-?(builder|list|name|select)/.test(t)) return { kind: "deck", el, owner: ownerNear(el) };
    }
    return null;
  }

  const pct = (p) => (p == null ? "?" : `${Math.round(p * 100)}%`);
  // estimates are expected values: shown rounded, "under 1" rather than "~0"
  const num = (n, exact) => (n == null ? "?" : exact ? String(n) : n > 0 && n < 0.5 ? "under 1" : `~${Math.round(n)}`);

  function tipHtml(h) {
    if (!facts) return "";
    const side = facts[h.owner];
    if (!side) return "";
    const whose = h.owner === "me" ? "Your" : "Opponent's";
    if (h.kind === "card") {
      const c = side.cards && side.cards[h.id];
      const exact = h.owner === "me" && side.deck && side.deck.exact;
      const est = exact ? "" : ` <span class="est">estimate${h.owner === "opp" && facts.opp_deck ? ", from " + esc(facts.opp_deck) : ""}</span>`;
      if (!c) return `<div class="t">${whose} card</div><div>No deck list for this side yet${h.owner === "opp" ? " (pick or wait for their deck guess)" : ""}.</div>`;
      return `<div class="t">${esc(c.name)} <span class="muted">${h.owner === "me" ? "yours" : "opponent's"}</span></div>`
        + `<div>Copies left in deck: <b>${num(c.in_deck, exact)}</b>${c.in_deck == null ? "" : est}</div>`
        + `<div>Chance the next draw is one: <b>${pct(c.p_draw)}</b></div>`
        + `<div>In ${h.owner === "me" ? "your" : "their"} discard: <b>${c.in_discard ?? 0}</b></div>`;
    }
    if (h.kind === "deck") {
      const d = side.deck || {};
      const est = d.exact ? "" : ` <span class="est">estimate${h.owner === "opp" && facts.opp_deck ? ", from " + esc(facts.opp_deck) : ""}</span>`;
      if (d.inkable == null) return `<div class="t">${whose} deck · ${d.count ?? "?"} cards</div><div>No deck list for this side yet.</div>`;
      return `<div class="t">${whose} deck · ${d.count} cards${est}</div>`
        + `<div>Inkable <b>${num(d.inkable, d.exact)}</b> · uninkable <b>${num(d.uninkable, d.exact)}</b></div>`
        + `<div>Chance the next draw is inkable: <b>${pct(d.p_inkable)}</b></div>`
        + (d.songs != null ? `<div>Songs left: <b>${num(d.songs, d.exact)}</b> <span class="muted">(of ${d.list_songs} in the list)</span></div>` : "");
    }
    if (h.kind === "inkwell") {
      if (h.owner !== "opp") return "";
      const w = side.inkwell || { count: 0, known: 0, cards: [] };
      return `<div class="t">Opponent's inkwell · ${w.count} cards</div>`
        + (w.known ? `<div>Seen going in this game (${w.known} of ${w.count}):</div>`
          + w.cards.map((c) => `<div>${esc(c.name)}${c.count > 1 ? ` <b>×${c.count}</b>` : ""}</div>`).join("")
          : `<div>No inked cards seen yet this game.</div>`);
    }
    if (h.kind === "discard") {
      const d = side.discard || { count: 0, types: {} };
      const t = d.types || {};
      return `<div class="t">${whose} discard · ${d.count} cards</div>`
        + `<div>Characters <b>${t.character || 0}</b> · actions <b>${t.action || 0}</b> · items <b>${t.item || 0}</b> · locations <b>${t.location || 0}</b></div>`;
    }
    return "";
  }

  function showTip() {
    hoverRaf = 0;
    const html = settings.hover && hoverEl ? tipHtml(hoverEl) : "";
    if (!html) { if (tipHost) tipHost.style.display = "none"; return; }
    if (!tipHost) {
      tipHost = document.createElement("div");
      tipHost.id = "lorcana-advisor-tip";
      tipShadow = tipHost.attachShadow({ mode: "open" });
    }
    if (tipHost.parentNode !== hostParent()) hostParent().appendChild(tipHost);
    const x = Math.min(lastMouse.x + 16, innerWidth - 300), y = Math.min(lastMouse.y + 16, innerHeight - 120);
    tipHost.style.cssText = `position:fixed;left:${x}px;top:${y}px;pointer-events:none;z-index:2147483647;display:block`;
    tipShadow.innerHTML = `<style>
  .tip{font:13px/1.4 system-ui,sans-serif;color:#eee;background:rgba(20,22,35,.96);border:1px solid #556;border-radius:8px;
       padding:6px 9px;max-width:280px;box-shadow:0 4px 16px rgba(0,0,0,.55)}
  .t{font-weight:700;color:#ffe082;margin-bottom:2px} b{color:#fff} .muted{color:#99a;font-weight:400;font-size:11px}
  .est{color:#ffcc80;font-size:11px;font-weight:400}
</style><div class="tip">${html}</div>`;
  }

  document.addEventListener("mousemove", (e) => {
    lastMouse = { x: e.clientX, y: e.clientY };
    if (!settings.hover || !lastState || !lastState.duels) { hoverEl = null; if (tipHost) tipHost.style.display = "none"; return; }
    if (!hoverRaf) hoverRaf = requestAnimationFrame(() => { hoverEl = identify(e.target); showTip(); });
  }, true);
  document.addEventListener("mouseleave", () => { hoverEl = null; showTip(); });

  // a slim outline of the page's card-like elements, saved with a capture, to fix hover/badge matching
  function domOutline() {
    const out = [];
    const rect = (el) => { const r = el.getBoundingClientRect(); return [r.left, r.top, r.width, r.height].map(Math.round); };
    for (const el of document.querySelectorAll("body *")) {
      if (out.length >= 600) break;
      if (el === host || el === badgeHost || el === tipHost) continue;
      const t = attrText(el);
      const isImg = el.tagName === "IMG";
      if (!isImg && !/card|deck|discard|ink|hand|play|field|zone|pile|opponent|player/.test(t)) continue;
      const r = rect(el);
      if (r[2] < 8 || r[3] < 8) continue;
      out.push({ tag: el.tagName.toLowerCase(), attrs: t.slice(0, 300), src: isImg ? picKey(el.currentSrc || el.src) : undefined, rect: r });
    }
    return out;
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
    const tools = s && s.duels && facts && facts.tools;
    if (tools) {
      if (tools.my_lethal) body += `<div class="lethal mine">You have lethal: ${esc(tools.my_lethal.lore)} lore + ${esc(tools.my_lethal.can_quest)} from questing = ${esc(tools.my_lethal.total)}.</div>`;
      if (tools.opp_lethal) body += `<div class="lethal">Opponent lethal next turn: ${esc(tools.opp_lethal.lore)} lore + ${esc(tools.opp_lethal.can_quest)} from questing = ${esc(tools.opp_lethal.total)}.</div>`;
      if (tools.not_inked) body += `<div class="inkwarn">You haven't inked this turn.</div>`;
    }
    // the opponent's mulligan, until both players have taken their first turn
    if (s && s.duels && oppMull != null && (s.phase === "mulligan" || s.phase === "wait" || (facts && facts.sim_turn > 0 && facts.sim_turn <= 2)))
      body += `<div class="mullnote">Opponent put back ${oppMull} card${oppMull === 1 ? "" : "s"} in their mulligan.</div>`;
    if (busy) body += `<div class="muted">Thinking…</div>`;
    if (error) body += `<div class="err">${esc(error)}</div>`;
    if (s && s._meta && s._meta.prompt) {
      body += `<div class="note">Finish the choice on screen first.</div>`;
      const bp = brainPrompt;
      if (bp && bp.options && bp.options.length)
        body += `<div class="brain"><b>BRAIN</b> <span class="muted">(${esc(bp.kind || bp.prompt || "choice")}${bp.source ? " from " + esc(bp.source) : ""})</span><ol>${bp.options.slice(0, 3).map((o) =>
          `<li>${esc(o.option)} <span class="muted">${Math.round(100 * o.p)}%</span></li>`).join("")}</ol></div>`;
      else if (bp && (bp.wait || bp.error)) body += `<div class="muted">BRAIN: ${esc(bp.wait || bp.error)}</div>`;
    }
    else if (s && s.phase !== "mulligan" && s.active !== s.me && s.phase !== "finished") body += `<div class="note">Opponent's turn: next suggestion when your turn starts.</div>`;
    if (advice) {
      const stale = busy || adviceStale ? " stale" : "";
      if (adviceStale && !busy) body += `<div class="muted">Last suggestion (the board has changed since):</div>`;
      // the whole suggestion is for an older board while we think (or after it moved on): dim all of it, not just
      // the headline, so a plan that replays cards already played doesn't read as current
      body += `<div class="adv${stale}">`;
      body += `<div class="best">${esc(advice.best?.text)}</div>`;
      // BRAIN's view (server started with --brain): its top moves by chance and its win chance; shown beside the advice, never in its place
      const br = advice.brain;
      if (br && br.moves && br.moves.length) {
        body += `<div class="brain"><b>BRAIN</b> <span class="muted">(win ${Math.round(100 * br.win)}%${br.hand === false ? ", no hand shown: board moves only" : ""})</span><ol>${br.moves.slice(0, 3).map((m) =>
          `<li>${esc(m.move)} <span class="muted">${Math.round(100 * m.p)}%</span></li>`).join("")}</ol></div>`;
      } else if (br && br.mulligan) {
        const back = br.put_back || [];
        body += `<div class="brain"><b>BRAIN</b> <span class="muted">(mulligan)</span> ${back.length ? "Put back: " + back.map(esc).join(", ") : "Keep all"}${br.hand && br.hand.length ? `<table class="mull">${br.hand.map((c) =>
          `<tr><td class="${c.p_back > 0.5 ? "back" : "keep"}">${c.p_back > 0.5 ? "Put back" : "Keep"}</td><td>${esc(c.card)} <span class="muted">${Math.round(100 * c.p_back)}% back</span></td></tr>`).join("")}</table>` : ""}</div>`;
      } else if (br && (br.error || (br.wait && s && s.phase === "mulligan"))) body += `<div class="muted">BRAIN: ${esc(br.error || br.wait)}</div>`;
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
          `<tr><td>${r.score == null ? "" : esc(r.score) + (advice.score_kind ? "%" : "")}</td><td>${esc(r.text)}</td></tr>`).join("")}</table></details>`;
      }
      if (advice.unknown_cards && advice.unknown_cards.length) body += `<div class="warn">Cards the sim doesn't know yet: ${esc(advice.unknown_cards.join(", "))}</div>`;
      if (s && !(s._meta && s._meta.activeKnown) && tracker.source === "generic") body += `<div class="warn">Couldn't tell whose turn it is from the game data; assuming yours.</div>`;
      if (advice.matchup_tips && advice.matchup_tips.length) {
        body += `<details class="tips" ${settings.tips ? "open" : ""} id="tipsBox"><summary>Matchup tips <span class="muted">(learned from sims: ${esc(advice.my_deck || "?")}${advice.opp_deck ? " vs " + esc(advice.opp_deck) : ""})</span></summary><ul>${advice.matchup_tips.map((t) =>
          `<li><b>${esc(t.topic)}:</b> ${esc(t.text)}</li>`).join("")}</ul></details>`;
      }
      if (advice.opp_deck_guess) body += `<div class="muted">Opponent looks like: ${esc(advice.opp_deck_guess)}</div>`;
      body += `<div class="muted">${esc(advice.ms ?? "")} ms</div>`;
      body += `</div>`;
    }
    const ex = tools && tools.expect;
    if (ex && ex.cards && ex.cards.length) {
      body += `<details class="expect" ${settings.expect === false ? "" : "open"} id="expectBox"><summary>Cards to expect next turn <span class="muted">(estimate: ${esc(ex.ink)} ink, ${esc(ex.hand)} cards in hand, from ${esc(ex.deck)})</span></summary><table>${ex.cards.map((c) =>
        `<tr><td>${pct(c.p_in_hand)}</td><td>${esc(c.name)} <span class="muted">${esc(c.cost)} ink</span></td></tr>`).join("")}</table><div class="muted">Chance they hold at least one now, among cards they can afford next turn.</div></details>`;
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
  .best{font-size:18px;font-weight:700;color:#ffe082;margin:6px 0} .brain{margin:4px 0 6px;padding:4px 6px;border-left:3px solid #80cbc4} .brain ol{margin:2px 0 0 18px;padding:0} .adv.stale{opacity:.45} .note{color:#c5e1a5;margin:4px 0}
  .race{font-size:12px;color:#b3c7ff;margin-bottom:4px} ul{margin:4px 0 0 16px;padding:0;font-size:13px}
  .lbl{color:#aab;font-size:11px;text-transform:uppercase;margin-top:6px} ol{margin:4px 0 0 18px;padding:0}
  table{font-size:12px;border-collapse:collapse} td{padding:1px 4px;vertical-align:top} td:first-child{color:#99a;text-align:right}
  .row{display:flex;gap:6px;align-items:center;margin-top:6px;flex-wrap:wrap} select,button.b{background:#33395a;color:#eee;border:1px solid #556;border-radius:5px;padding:2px 6px;font-size:12px}
  button.b{cursor:pointer} label{font-size:12px;color:#ccd}
  .lethal{background:#b71c1c;color:#fff;font-weight:700;border-radius:6px;padding:4px 8px;margin:6px 0} .lethal.mine{background:#2e7d32}
  .mullnote{color:#b3e5fc;font-weight:600;margin:4px 0}
  .inkwarn{background:#6d4c00;color:#ffe082;font-weight:700;border-radius:6px;padding:4px 8px;margin:6px 0}
  .expect{margin-top:6px;border-left:3px solid #ffb74d;padding:2px 8px;background:rgba(255,183,77,.08)} .expect summary{font-weight:700;color:#ffe0b2;cursor:pointer}
</style>
<div class="box">
  <div class="hdr"><span>Lorcana advisor</span><span><button id="smaller" title="Smaller text">A−</button><button id="bigger" title="Bigger text">A+</button><button id="col">${settings.collapsed ? "▸" : "▾"}</button></span></div>
  ${settings.collapsed ? "" : `<div class="c">
    <div class="muted">${spectating() ? "Spectating: logging both players, no advice. " : ""}${status}</div>
    ${decoySeen ? `<div class="note">duels.ink is showing spectators a decoy of this game (fake cards, no live updates), so it isn't logged. Use replay downloads for real games.</div>` : ""}
    ${nextNote ? `<div class="note">${esc(nextNote)}</div>` : ""}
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
      <div class="row"><label title="Watching someone else's game: log both players for the human-opponent model, no advice"><input type="checkbox" id="spectate" ${settings.spectate ? "checked" : ""}> Spectating (log only)</label></div>
      <div class="row"><label title="On a duels.ink spectate page: when the game ends, open the highest-rated live game that has just started"><input type="checkbox" id="autoWatch" ${settings.autoWatch ? "checked" : ""}> Auto-watch top games</label>
        <label>min rating <input id="minElo" type="number" step="50" min="0" value="${Number(settings.minElo) || 0}" style="width:64px"></label>
        <label title="only games whose duels.ink queue starts with this, e.g. S14 = Core Set 14; empty = any">format <input id="queue" type="text" value="${String(settings.queue ?? "").replace(/"/g, "")}" style="width:48px"></label></div>
      <div class="row"><label><input type="checkbox" id="badges" ${settings.badges ? "checked" : ""}> Keep / put back badges on the cards in my mulligan</label></div>
      <div class="row"><label><input type="checkbox" id="hover" ${settings.hover ? "checked" : ""}> Hover info on cards, decks and discard piles</label></div>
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
    $("spectate").onchange = (e) => { settings.spectate = e.target.checked; saveSettings(); render(); };
    $("autoWatch").onchange = (e) => {
      settings.autoWatch = e.target.checked; saveSettings();
      if (settings.autoWatch && onSpectatePage && lastState && lastState._meta && lastState._meta.ended) scheduleNextGame();
      if (!settings.autoWatch && nextTimer) { clearTimeout(nextTimer); nextTimer = null; nextNote = ""; render(); }
    };
    $("minElo").onchange = (e) => { settings.minElo = Number(e.target.value) || 0; saveSettings(); };
    $("queue").onchange = (e) => { settings.queue = e.target.value.trim(); saveSettings(); };
    $("myDeck").onchange = (e) => { settings.myDeck = e.target.value; saveSettings(); requestAdvice(true); };
    $("oppDeck").onchange = (e) => { settings.oppDeck = e.target.value; saveSettings(); requestAdvice(true); };
    $("myDeck").onchange = (e) => { settings.myDeck = e.target.value; saveSettings(); requestAdvice(true); requestFacts(); };
    $("oppDeck").onchange = (e) => { settings.oppDeck = e.target.value; saveSettings(); requestAdvice(true); requestFacts(); };
    $("hover").onchange = (e) => { settings.hover = e.target.checked; saveSettings(); showTip(); };
    const eb = $("expectBox");
    if (eb) eb.ontoggle = () => { if (settings.expect !== eb.open) { settings.expect = eb.open; saveSettings(); } };
    $("badges").onchange = (e) => { settings.badges = e.target.checked; saveSettings(); updateBadges(); };
    $("me").onchange = (e) => { settings.me = e.target.value; saveSettings(); requestAdvice(true); };
    $("cap").onclick = downloadCapture;
  }

  // https://duels.ink/?autowatch : a starting tab for Auto-watch. It turns Auto-watch on and opens the best live game
  // no other tab is watching; open it in several tabs to watch several games. The plain home page is left alone.
  if (location.pathname === "/" && new URLSearchParams(location.search).has("autowatch")) {
    setTimeout(() => { settings.autoWatch = true; saveSettings(); scheduleNextGame(); }, 1500);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", render, { once: true });
  else render();
})();
