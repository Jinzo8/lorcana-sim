// Refresh lorcana/data/duels_matchups.json from duels.ink (human Bo1 matchup win rates).
// Open https://duels.ink/stats in a browser, paste into the console, copy the printed JSON's fields into the file.
// DECKS: our decklists as {card id: copies} (python -c "from lorcana.decks import DECKS; from collections import Counter; import json; print(json.dumps({k: Counter(v) for k, v in DECKS.items()}))").
const DECKS = {/* paste here */};
const c = await fetch("/api/stats/cards?queue=core-bo1&era=current").then(r => r.json());
const slug = {}; for (const x of c.cards) slug[x.cardId] = x.slug;
const m = await fetch("/api/stats/meta?queue=core-bo1&period=all_time&era=current").then(r => r.json());
const vec = o => { const v = {}; for (const [k, n] of Object.entries(o)) { const s = slug[k] || k; v[s] = (v[s] || 0) + n; } return v; };
const cos = (a, b) => { let d = 0, na = 0, nb = 0; for (const k in a) { na += a[k] ** 2; if (b[k]) d += a[k] * b[k]; } for (const k in b) nb += b[k] ** 2; return d / Math.sqrt(na * nb); };
const P = m.profiles.map(p => ({ ...p, v: vec(p.centroidCounts) }));
const name = {}; for (const p of m.profiles) name[p.archetypeId] = p.archetypeName;
const profOf = {}; for (const p of m.profiles) profOf[p.id] = p.archetypeId;   // archetypeMatchups are keyed by profile id
const map = {};
for (const [d, o] of Object.entries(DECKS)) {
  const v = vec(o); const [s, p] = P.map(p => [cos(v, p.v), p]).sort((a, b) => b[0] - a[0])[0];
  map[d] = { archetype: p.archetypeName, colors: p.colors.join("/"), similarity: +s.toFixed(3) };
}
const agg = {}, add = (k, w, g) => { agg[k] = agg[k] || [0, 0]; agg[k][0] += w; agg[k][1] += g; };
for (const x of m.archetypeMatchups) {
  const A = name[profOf[x.archetypeIdA]], B = name[profOf[x.archetypeIdB]];
  if (!A || !B || A === B) continue;
  add(A + "|" + B, x.winsA, x.games); add(B + "|" + A, x.games - x.winsA, x.games);
}
const want = new Set(Object.values(map).map(x => x.archetype));
const mu = {}, ov = {};
for (const [k, v] of Object.entries(agg)) {
  const [a, b] = k.split("|"); if (want.has(a)) { ov[a] = ov[a] || [0, 0]; ov[a][0] += v[0]; ov[a][1] += v[1]; }
  if (want.has(a) && want.has(b)) mu[k] = v;
}
JSON.stringify({ updated: m.updatedAt, map, archetype_matchups: mu, archetype_overall_non_mirror: ov });
