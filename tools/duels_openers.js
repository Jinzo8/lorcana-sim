// Refresh lorcana/data/duels_openers.json from duels.ink.
// Open https://duels.ink/stats in a browser, paste this into the console, and save the printed JSON's
// "decks" and "archetypes" into lorcana/data/duels_openers.json. Update DECKS/SLUGS when decklists change.
// SLUGS: our card id -> duels.ink card slug (duels.ink lists reprints/promos under other ids; same slug = same card).
const DECKS = {
  "porfiry": ["10-12","10-137","10-207","10-217","10-235","10-5","10-7","10-D23-14","11-10","12-11","12-140","13-15","14-14","14-16","14-206","14-9","14-PD1-13","14-RPH-5","9-21"],
  "amber-steel-worlds": ["10-DIS-6","11-1","11-11","11-13","11-195","11-2","11-20","11-3","12-22","12-26","13-18","13-180","13-31","14-15","14-182","14-23","9-P3-8"],
  "circle-of-life-worlds": ["10-17","10-97","11-25","11-29","11-77","11-94","12-79","12-82","13-101","13-16","13-81","13-85","14-88","14-89","4-25","9-26","9-73","9-75","9-77"],
  "detectives-worlds": ["10-137","10-19","10-235","10-5","10-D23-14","11-10","11-145","11-158","12-22","12-26","13-15","13-34","14-14","14-148","14-16","14-206","14-9","14-PD1-13","14-RPH-5","9-21"],
};
const SLUGS = {"10-12":"bagheera-cautious-explorer", "10-137":"judy-hopps-on-the-case", "10-17":"ariel-ethereal-voice", "10-19":"mowgli-man-cub", "10-207":"the-horseman-strikes", "10-217":"daisy-duck-ghost-finder", "10-235":"judy-hopps-lead-detective", "10-5":"higgins-undercover-officer", "10-7":"eilonwy-princess-of-llyr", "10-97":"malicious-mean-and-scary", "10-D23-14":"judy-hopps-uncovering-clues", "10-DIS-6":"mickey-mouse-amber-champion", "11-1":"thomas-wide-eyed-recruit", "11-10":"fangmeyer-icy-officer", "11-11":"chief-powhatan-protective-leader", "11-13":"grandmother-willow-ancient-advisor", "11-145":"darkwing-duck-drake-mallard", "11-158":"belle-snowfield-strategist", "11-195":"lilo-bundled-up", "11-2":"lilo-snow-artist", "11-20":"nani-stage-manager", "11-25":"angel-siren-singer", "11-29":"akood-et-emuti", "11-3":"pudge-controls-the-weather", "11-77":"chernabog-unnatural-force", "11-94":"strike-a-good-match", "12-11":"hamm-piggy-bank", "12-140":"fauna-good-natured-fairy", "12-22":"dale-ready-for-his-shot", "12-26":"mickey-mouse-expedition-leader", "12-79":"lenny-toy-binoculars", "12-82":"milo-thatch-getting-his-hands-dirty", "13-101":"to-wither-a-flower", "13-15":"gaston-superior-archer", "13-16":"meilin-lee-losing-control", "13-18":"mike-wazowski-heroic-climber", "13-180":"stitch-protector-of-frogs", "13-31":"lilo-stitch-fun-loving-friends", "13-34":"besties-assemble", "13-81":"tod-clever-fox", "13-85":"aladdin-doing-his-part", "14-14":"nick-wilde-toy-drive-officer", "14-148":"priscilla-efficient-clerk", "14-15":"clawhauser-safety-officer", "14-16":"elisa-maza-hardworking-detective", "14-182":"toulouse-rough-and-tumble", "14-206":"judy-hopps-always-vigilant", "14-23":"mickey-mouse-best-in-town", "14-88":"don-karnage-debonair-pirate", "14-89":"max-goof-karaoke-star", "14-9":"judy-hopps-helpful-officer", "14-PD1-13":"judy-hopps-day-camp-instructor", "14-RPH-5":"nick-wilde-providing-backup", "4-25":"ursula-vanessa", "9-21":"pluto-friendly-pooch", "9-26":"circle-of-life", "9-73":"prince-phillip-vanquisher-of-foes", "9-75":"max-goof-rebellious-teen", "9-77":"max-goof-chart-topper", "9-P3-8":"strength-of-a-raging-fire"};
const q = "queue=core-bo1&period=all_time&era=current";
const m = await fetch("/api/stats/meta?" + q).then(r => r.json());
const c = await fetch("/api/stats/cards?queue=core-bo1&era=current").then(r => r.json());
const bySlug = {}; for (const x of c.cards) (bySlug[x.slug] = bySlug[x.slug] || []).push(x.cardId);
const A = {}; for (const ids of Object.values(DECKS)) for (const id of ids) A[id] = [...new Set([id, ...(bySlug[SLUGS[id]] || [])])];
const F = ["inOpenerN", "keptN", "keptWonN", "tossedN", "tossedWonN"];
const col = id => { const p = m.profiles.find(p => p.id === id); return p && p.colors.join("/"); };
const get = (side, aid, cid) => { let s = [0,0,0,0,0]; for (const a of A[cid]) { const v = (m.archetypeOpening[side][aid] || {})[a]; if (v) s = s.map((x, i) => x + v[F[i]]); } return s; };
const out = {}, arch = {};
for (const [d, ids] of Object.entries(DECKS)) {
  const al = new Set(ids.flatMap(i => A[i])); let b = null;
  for (const [aid, cards] of Object.entries(m.archetypeOpening.cardsOnPlay)) {
    let tot = 0, n = 0; for (const [cid, v] of Object.entries(cards)) { tot += v.inOpenerN; if (al.has(cid)) n += v.inOpenerN; }
    if (tot > 2000 && (!b || n / tot > b[1])) b = [aid, n / tot];
  }
  arch[d] = [(m.profiles.find(p => p.id === b[0]) || {}).archetypeName, +b[1].toFixed(3)];
  out[d] = {};
  for (const cid of ids) out[d][cid] = ["cardsOnPlay", "cardsOnDraw"].flatMap(side => {
    const x = get(side, b[0], cid); if (x[0] >= 150) return ["a", ...x];
    let s = [0,0,0,0,0]; for (const a2 in m.archetypeOpening[side]) if (col(a2) === col(b[0])) { const g = get(side, a2, cid); s = s.map((v, i) => v + g[i]); }
    return ["p", ...s];
  });
}
JSON.stringify({ updated: m.updatedAt, archetypes: arch, decks: out });
