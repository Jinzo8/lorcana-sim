// Turns duels.ink network frames into the advisor's game-state format (see advisor/state.py).
//
// duels.ink's live protocol is undocumented, so this reader is generic: it decodes JSON,
// Socket.IO ("42[...]") and MessagePack frames, looks for an object holding two players with
// zones (hand / inkwell / play / discard / deck) and reads cards by their duels.ink ids
// ("14-9", "10-D23-14"). Once we have a captured game, a dedicated mapping for duels.ink's
// exact format goes in `KNOWN_FORMATS` below and wins over the generic reader. duels.ink's own
// snapshot + JSON-Patch format (seen in its replays) is recognised first; see "duels.ink" below.
(function (root) {
  const ID_RE = /^\d{1,3}-(?:[A-Za-z0-9]{1,6}-)?[A-Za-z0-9]{1,6}$/;
  const ZONES = {
    hand: /^(hand|handcards|cardsinhand)$/i,
    deck: /^(deck|library|drawpile)$/i,
    inkwell: /^(inkwell|ink|inkcards|inkzone)$/i,
    play: /^(play|board|field|inplay|battlefield|characters|inplaycards|playarea|cardsinplay)$/i,
    discard: /^(discard|discardpile|graveyard|trash)$/i,
  };
  const KNOWN_FORMATS = []; // [{test(msg) -> bool, toState(msg, settings) -> state}]

  // ------------------------------------------------------------------ decoding
  function b64bytes(b64) {
    const s = atob(b64);
    const out = new Uint8Array(s.length);
    for (let i = 0; i < s.length; i++) out[i] = s.charCodeAt(i);
    return out;
  }

  function parseText(text) {
    const t = text.trim();
    if (!t) return [];
    try { return [JSON.parse(t)]; } catch (e) {}
    // Socket.IO / Engine.IO: leading packet type digits, optional "/namespace,", then JSON
    const m = t.match(/^\d+(?:\/[^,]*,)?(\d*)([\[{].*)$/s);
    if (m) { try { return [JSON.parse(m[2])]; } catch (e) {} }
    return [];
  }

  function decodeFrame(frame) {
    if (frame.text != null) return parseText(frame.text);
    if (frame.b64 != null) {
      const bytes = b64bytes(frame.b64);
      try { const t = new TextDecoder("utf-8", { fatal: true }).decode(bytes); const r = parseText(t); if (r.length) return r; } catch (e) {}
      const mp = root.LorcanaMsgpack;
      if (mp) {
        for (const skip of [0, 1, 2]) {   // some protocols prefix a type byte or two
          const v = mp.decode(bytes.subarray(skip));
          if (v !== undefined && typeof v === "object") return [v];
        }
      }
    }
    return [];
  }

  // ------------------------------------------------------------------ helpers
  const isObj = (x) => x && typeof x === "object" && !Array.isArray(x);
  function keyMatch(o, re) {
    for (const k of Object.keys(o)) if (re.test(k)) return k;
    return null;
  }
  function pick(o, names) {
    for (const k of Object.keys(o)) if (names.includes(k.toLowerCase())) return o[k];
    return undefined;
  }

  function findCardId(c, depth = 0) {
    if (typeof c === "string") return ID_RE.test(c) ? c : null;
    if (!isObj(c) || depth > 2) return null;
    const pref = ["cardid", "card_id", "defid", "definitionid", "carddefid", "code", "cardcode", "setid", "id", "templateid", "blueprintid"];
    for (const name of pref) {
      const v = pick(c, [name]);
      if (typeof v === "string" && ID_RE.test(v)) return v;
    }
    for (const [k, v] of Object.entries(c)) {
      if (typeof v === "string" && ID_RE.test(v)) return v;
      if (isObj(v) && /card|def|template|data/i.test(k)) { const r = findCardId(v, depth + 1); if (r) return r; }
    }
    return null;
  }

  function cardName(c) {
    if (!isObj(c)) return null;
    const inner = isObj(c.card) ? c.card : isObj(c.definition) ? c.definition : c;
    const n = pick(inner, ["fullname", "full_name", "name", "title"]);
    const v = pick(inner, ["version", "subtitle", "subname"]);
    if (typeof n !== "string") return null;
    return v && !n.includes(" - ") ? `${n} - ${v}` : n;
  }

  function normCard(c, zone) {
    const id = findCardId(c);
    const out = {};
    if (id) out.id = id;
    const name = cardName(c);
    if (name) out.name = name;
    if (!out.id && !out.name) return null;   // hidden (face-down) card
    if (isObj(c)) {
      const ref = pick(c, ["instanceid", "instance_id", "uid", "uuid", "iid", "key"]) ?? (typeof c.id !== "undefined" && c.id !== id ? c.id : undefined);
      if (ref !== undefined) out.ref = ref;
      const ex = pick(c, ["exerted", "isexerted", "tapped", "istapped"]);
      const ready = pick(c, ["ready", "isready"]);
      out.exerted = ex !== undefined ? !!ex : ready !== undefined ? !ready : false;
      if (zone === "play") {
        const dmg = pick(c, ["damage", "damagecounters", "dmg", "damagecount"]);
        out.damage = typeof dmg === "number" ? dmg : 0;
        const drying = pick(c, ["drying", "isdrying", "summoningsick", "wet", "iswet", "fresh", "playedthisturn"]);
        const dry = pick(c, ["dry", "isdry"]);
        out.dry = drying !== undefined ? !drying : dry !== undefined ? !!dry : true;
        const under = pick(c, ["under", "cardsunder", "stack", "shiftedonto", "attached"]);
        if (Array.isArray(under)) out.under = under.map((u) => normCard(u)).filter(Boolean).map((u) => u.id || u.name);
      }
    }
    return out;
  }

  function zoneOf(p, zone) {
    const k = keyMatch(p, ZONES[zone]);
    if (!k) return { cards: null, count: undefined };
    let v = p[k];
    if (isObj(v)) v = v.cards || v.items || Object.values(v).find(Array.isArray) || null;
    if (typeof v === "number") return { cards: null, count: v };
    if (!Array.isArray(v)) return { cards: null, count: undefined };
    return { cards: v, count: v.length };
  }

  function playerScore(p) {
    if (!isObj(p)) return 0;
    let n = 0;
    for (const z of Object.keys(ZONES)) if (keyMatch(p, ZONES[z])) n++;
    if (keyMatch(p, /^(lore|score|lorecount)$/i)) n++;
    return n;
  }

  // Find the object that holds both players. Returns {game, players:[p0,p1]} or null.
  function findGame(v, depth = 0, best = { s: 0, r: null }) {
    if (!v || typeof v !== "object" || depth > 8) return best.r;
    const kids = Array.isArray(v) ? v : Object.values(v);
    const players = kids.filter((k) => playerScore(k) >= 3);
    if (players.length === 2) {
      const s = playerScore(players[0]) + playerScore(players[1]);
      if (s > best.s) { best.s = s; best.r = { game: v, players }; }
    }
    // players nested one level down (e.g. {players: [...]}, {players: {id1: {...}, id2: {...}}})
    for (const k of kids) if (k && typeof k === "object") findGame(k, depth + 1, best);
    return best.r;
  }

  // ------------------------------------------------------------------ mapping
  function genericToState(msg, settings) {
    const found = findGame(msg);
    if (!found) return null;
    let { game, players } = found;
    // when the players sit in an array/object inside a bigger game object, look for game-level fields above it
    const top = isObj(msg) ? findParent(msg, game) || game : game;
    const gameFields = Object.assign({}, isObj(top) ? top : {}, isObj(game) ? game : {});

    const ps = players.map((p) => {
      const hand = zoneOf(p, "hand"), deck = zoneOf(p, "deck"), ink = zoneOf(p, "inkwell");
      const play = zoneOf(p, "play"), disc = zoneOf(p, "discard");
      const handCards = (hand.cards || []).map((c) => normCard(c, "hand"));
      const visibleHand = handCards.length > 0 && handCards.every(Boolean);
      const out = {
        lore: Number(pick(p, ["lore", "score", "lorecount"]) ?? 0),
        inked: !!pick(p, ["inked", "hasinked", "inkedthisturn", "hasplayedink", "inkplayed", "hasinkedthisturn"]),
        deck_count: deck.count ?? Number(pick(p, ["deckcount", "decksize", "librarycount", "deck_count"]) ?? 30),
        play: (play.cards || []).map((c) => normCard(c, "play")).filter(Boolean),
        discard: (disc.cards || []).map((c) => normCard(c, "discard")).filter(Boolean).map((c) => c.id || c.name),
      };
      if (visibleHand) out.hand = handCards;
      else out.hand_count = hand.count ?? Number(pick(p, ["handcount", "handsize", "hand_count"]) ?? 0);
      if (ink.cards) {
        const inkCards = ink.cards.map((c) => normCard(c, "inkwell"));
        if (inkCards.every(Boolean)) out.inkwell = inkCards;
        else {
          out.inkwell_count = ink.cards.length;
          out.ink_ready = ink.cards.filter((c) => !(isObj(c) && (c.exerted || c.isExerted || c.tapped || c.ready === false))).length;
        }
      } else {
        out.inkwell_count = ink.count ?? 0;
        const ready = pick(p, ["availableink", "inkavailable", "readyink", "ink_ready", "unspentink"]);
        out.ink_ready = typeof ready === "number" ? ready : out.inkwell_count;
      }
      out._pid = pick(p, ["id", "playerid", "userid", "uid", "seat", "index"]);
      out._me = pick(p, ["isme", "me", "self", "isself", "you", "islocal", "local"]);
      return out;
    });

    // who am I: explicit setting, an "isMe"-style flag, or the player whose hand we can see
    let me = settings.me === 0 || settings.me === 1 ? settings.me : -1;
    if (me < 0) me = ps.findIndex((p) => p._me === true);
    if (me < 0) me = ps.findIndex((p) => p.hand);
    if (me < 0) me = 0;

    let active = pick(gameFields, ["activeplayer", "currentplayer", "turnplayer", "activeplayerindex", "currentplayerindex",
      "whoseturn", "activeplayerid", "currentplayerid", "turnplayerid", "active", "activeseat"]);
    let activeIdx = -1;
    if (typeof active === "number" && (active === 0 || active === 1) && !ps.some((p) => p._pid === active)) activeIdx = active;
    else if (active !== undefined) activeIdx = ps.findIndex((p) => p._pid === active || (isObj(active) && p._pid === (active.id ?? active.playerId)));
    if (activeIdx < 0) {
      const flag = players.findIndex((p) => pick(p, ["isactive", "active", "isturn", "myturn", "ismyturn", "hasturn"]) === true);
      activeIdx = flag;
    }
    const meta = { activeKnown: activeIdx >= 0 };
    if (activeIdx < 0) activeIdx = me;

    const phaseRaw = String(pick(gameFields, ["phase", "step", "stage", "state", "status"]) ?? "");
    const state = {
      me, active: activeIdx,
      turn: Number(pick(gameFields, ["turn", "turnnumber", "turncount", "round"]) ?? 0) || undefined,
      phase: /mull/i.test(phaseRaw) ? "mulligan" : "main",
      players: ps.map(({ _pid, _me, ...rest }) => rest),
      _meta: meta,
    };
    if (/(over|ended|finished|complete)/i.test(phaseRaw)) state._meta.ended = true;
    const winner = pick(gameFields, ["winner", "winnerid", "winnerindex"]);
    if (winner !== undefined && winner !== null) state._meta.winner = winner;
    return state;
  }

  function findParent(root, target, depth = 0) {
    if (!root || typeof root !== "object" || depth > 8) return null;
    for (const v of Object.values(root)) {
      if (v === target) return root;
      const r = findParent(v, target, depth + 1);
      if (r) return r;
    }
    return null;
  }

  // JSON Patch support (RFC 6902 "replace/add/remove" ops) for delta-style protocols
  function applyPatch(doc, ops) {
    const d = structuredClone(doc);
    for (const op of ops) {
      const parts = op.path.split("/").slice(1).map((s) => s.replace(/~1/g, "/").replace(/~0/g, "~"));
      let o = d;
      for (const k of parts.slice(0, -1)) { if (o[k] == null) o[k] = {}; o = o[k]; }
      const last = parts[parts.length - 1];
      if (op.op === "remove") Array.isArray(o) ? o.splice(+last, 1) : delete o[last];
      else if (op.op === "add" && Array.isArray(o)) last === "-" ? o.push(op.value) : o.splice(+last, 0, op.value);
      else o[last] = op.value;
    }
    return d;
  }
  const isPatch = (v) => Array.isArray(v) && v.length && v.every((o) => isObj(o) && typeof o.op === "string" && typeof o.path === "string");

  // ------------------------------------------------------------------ duels.ink
  // duels.ink sends a per-player snapshot ({viewingAs, currentPlayer, myPlayer, opponent, ...})
  // and then JSON-Patch arrays that update it (format read from a real .replay.gz, Dec 2026).
  // The extension keeps the snapshot current and sends it to the advice server, which does the
  // mapping into the sim (advisor/duels.py), so mapping fixes don't need an extension update.
  const isDuelsSnap = (o) => isObj(o) && isObj(o.myPlayer) && isObj(o.opponent) && ("currentPlayer" in o || "viewingAs" in o);
  function deepFind(v, pred, depth = 0) {
    if (!v || typeof v !== "object" || depth > 6) return null;
    if (pred(v)) return v;
    for (const k of Array.isArray(v) ? v : Object.values(v)) {
      const r = deepFind(k, pred, depth + 1);
      if (r) return r;
    }
    return null;
  }
  function patchIn(v, depth = 0) {
    if (isPatch(v)) return v;
    if (Array.isArray(v) && depth <= 5) {
      for (const x of v) { const r = x && typeof x === "object" ? patchIn(x, depth + 1) : null; if (r) return r; }
      return null;
    }
    if (!isObj(v) || depth > 5) return null;
    for (const k of ["patch", "patches", "ops", "operations", "diff", "delta"]) if (isPatch(v[k])) return v[k];
    for (const x of Object.values(v)) { const r = isObj(x) ? patchIn(x, depth + 1) : null; if (r) return r; }
    return null;
  }
  function applyPatchInPlace(d, ops) {
    for (const op of ops) {
      const parts = op.path.split("/").slice(1).map((s) => s.replace(/~1/g, "/").replace(/~0/g, "~"));
      let o = d;
      for (const k of parts.slice(0, -1)) { if (o[k] == null) o[k] = {}; o = o[k]; }
      const last = parts[parts.length - 1];
      if (op.op === "remove") Array.isArray(o) ? o.splice(+last, 1) : delete o[last];
      else if (op.op === "add" && Array.isArray(o)) last === "-" ? o.push(op.value) : o.splice(+last, 0, op.value);
      else o[last] = op.value;
    }
  }
  function duelsSummary(snap) {
    const meId = snap.viewingAs || 1;
    const me = meId - 1;
    const players = [{}, {}];
    players[me] = { lore: snap.myPlayer.lore || 0 };
    players[1 - me] = { lore: snap.opponent.lore || 0 };
    const ms = snap.mulliganState || {};
    let phase = "main";
    if (snap.status === "mulligan") phase = ms.currentMulliganPlayer === meId && !ms.myDone ? "mulligan" : "wait";
    else if (snap.status === "finished") phase = "finished";
    const prompt = (snap.pendingPrompts || []).some((p) => p.player === meId);
    return { duels: snap, me, active: (snap.currentPlayer || meId) - 1, turn: snap.turnNumber, phase, players,
      _meta: { activeKnown: true, prompt, gameId: snap.id, ended: snap.status === "finished",
               winner: snap.winner != null ? snap.winner - 1 : undefined } };
  }

  // ------------------------------------------------------------------ duels.ink spectating
  // A spectator gets {type: "spectator_init" | "spectator_update", game, takenAction?}: the whole game from
  // no seat (player1 / player2, both hands hidden). It is turned into the same per-player snapshot as a
  // played game, from the watched seat, with the move that led to it as `lastAction`.
  const isSpectatorMsg = (o) => isObj(o) && (o.type === "spectator_init" || o.type === "spectator_update") &&
    isObj(o.game) && isObj(o.game.player1) && isObj(o.game.player2);
  // "Player 2 will go first!" (or a log entry about going first, with the player's id)
  function firstFromLogs(logs) {
    for (const l of logs || []) {
      const m = String((l && l.message) || "");
      if (!/go(es)? first/i.test(m)) continue;
      const n = m.match(/player\s*([12])/i);
      if (n) return Number(n[1]);
      if (l.player === 1 || l.player === 2) return l.player;
    }
    return undefined;
  }
  function spectatorSnap(msg, seat, prev) {
    const g = msg.game;
    const me = seat === 2 ? 2 : 1;
    const snap = {
      id: g.id, stateVersion: g.stateVersion, viewingAs: me, currentPlayer: g.currentPlayer,
      turnNumber: g.turnNumber, status: g.status, winner: g.winner,
      firstPlayer: g.firstPlayer ?? (prev && prev.firstPlayer) ?? firstFromLogs(g.logs) ??
        (g.turnNumber === 1 && g.status === "playing" ? g.currentPlayer : undefined),
      myPlayer: me === 1 ? g.player1 : g.player2,
      opponent: me === 1 ? g.player2 : g.player1,
      hasInkedThisTurn: (g.logs || []).some((l) => l && l.type === "CARD_INKED" && l.player === g.currentPlayer &&
        l.turnNumber === g.turnNumber),
      pendingPrompts: [], playerNames: g.playerNames, spectator: true,
      // the move that led here (an update without one is a resync or an undo)
      lastAction: msg.takenAction ?? null,
    };
    return snap;   // the game log is left out: it only grows, and the overlay reads it from the frames
  }

  // ------------------------------------------------------------------ tracker
  class Tracker {
    constructor() { this.doc = null; this.state = null; this.source = null; this.duels = null; this.spectateSeat = 1; }
    // returns the new state if this frame changed it, else null
    ingest(frame, settings) {
      for (let msg of decodeFrame(frame)) {
        if (isSpectatorMsg(msg)) {
          const seat = settings && (settings.me === 0 || settings.me === 1) ? settings.me + 1 : this.spectateSeat;
          const prev = this.duels && this.duels.id === msg.game.id ? this.duels : null;
          this.duels = spectatorSnap(msg, seat, prev); this.source = "duels.ink-spectate";
          return (this.state = duelsSummary(this.duels));
        }
        const snap = deepFind(msg, isDuelsSnap);
        if (snap) {
          this.duels = structuredClone(snap); this.source = "duels.ink";
          return (this.state = duelsSummary(this.duels));
        }
        if (this.duels) {
          const ops = patchIn(msg);
          if (ops) {
            try { applyPatchInPlace(this.duels, ops); } catch (e) { console.debug("[lorcana-advisor] patch failed", e); }
            return (this.state = duelsSummary(this.duels));
          }
          continue;
        }
        // Socket.IO style [event, payload]
        const payloads = Array.isArray(msg) && typeof msg[0] === "string" && !isPatch(msg) ? msg.slice(1) : [msg];
        for (const p of payloads) {
          if (isPatch(p) && this.doc) { this.doc = applyPatch(this.doc, p); }
          else if (isObj(p) && isPatch(p.patch || p.ops || p.patches) && this.doc) { this.doc = applyPatch(this.doc, p.patch || p.ops || p.patches); }
          else {
            for (const f of KNOWN_FORMATS) {
              if (f.test(p)) { const s = f.toState(p, settings); if (s) { this.doc = p; this.source = f.name; return (this.state = s); } }
            }
            if (!findGame(p)) continue;
            this.doc = p;
          }
          const s = genericToState(this.doc, settings);
          if (s) { this.source = "generic"; this.state = s; return s; }
        }
      }
      return null;
    }
  }

  root.LorcanaAdapter = { Tracker, decodeFrame, genericToState, findGame, KNOWN_FORMATS, ID_RE, duelsSummary, isDuelsSnap,
    isSpectatorMsg, spectatorSnap };
})(typeof globalThis !== "undefined" ? globalThis : this);
