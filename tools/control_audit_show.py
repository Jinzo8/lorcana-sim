"""Print a control_audit JSON file (rust/src/bin/control_audit.rs) as tables: python tools/control_audit_show.py FILE... [-c] (-c: totals only)."""
import json,sys
for f in sys.argv[1:]:
    d=json.load(open(f))
    print(f"\n=== {d['deck']}  hero={d['hero']} opp={d['opp']}")
    for v,t in d['vs'].items():
        print(f"  vs {v:24s} n={t['games']:4d} win {100*t['win']:5.1f}%  turns {t['turns']:.1f} lore {t['hero_lore']:.1f}-{t['opp_lore']:.1f} unspent/turn {t['unspent_ink_per_turn']:.2f} no-ink {100*t['turns_without_ink']:.0f}% freekill passed {t['free_kill_passed']}/{t['free_kill_turns']} lethal-left/game {t['turns_left_on_lethal']:.2f} opplore@3/5/7 {[round(x,1) for x in t['opp_lore_after_own_turn_3_5_7']]}")
    if '-c' in sys.argv: continue
    print(f"  {'card':44s} seen  ink% play% disc% stuck% removed/play")
    for r in sorted(d['vs']['ALL']['cards'], key=lambda r:-r['seen']):
        s=max(r['seen'],1)
        print(f"  {r['card'][:44]:44s} {r['seen']:4d} {100*r['inked']/s:5.0f} {100*r['played']/s:5.0f} {100*r['discarded']/s:5.0f} {100*r['stuck']/s:5.0f}   {r['removed']/max(r['played'],1):.2f}")
