# Lorcana strategy notes (from free guides) and how the sim AI uses them

Read 2026-12-06. Sources:
- Frank Karsten, "Lorcana beginner's guide: 5 tips" (Ultimate Guard): https://ultimateguard.com/de/blog/lorcana-beginners-guide-5-tips-become-better-frank-karsten
- Geeky Domain, "Lorcana Tempo Strategy — Winning the Lore Race": https://geekydomain.com/blogs/guides/lorcana-tempo-lore-race
- Geeky Domain, "Lorcana Mulligan Guide": https://geekydomain.com/blogs/guides/lorcana-mulligan-guide
- Disney Lorcana official "Beginner's tips" (Aug 2026): https://www.disneylorcana.com/en-US/news/2026/08/beginners-tips
- TCG Protectors, "Card advantage guide": https://tcgprotectors.com/blogs/disney-lorcana/lorcana-card-advantage-guide
- Antsy Labs, "Advanced strategies and deck building tips": https://www.antsylabs.com/blogs/the-ant-hill/advanced-strategies-and-deck-building-tips-for-disney-lorcana-tcg-trading-card-game
- (CoolStuffInc's Stefen Delgado series on tempo, ink/curve and quest/sing decisions looks like the best free material, but their site was down today. Retry later.)

## Mulligan
- Two questions: can I ink every turn, and do I have a real play by turn 3? If both yes, keep and only trim obvious excess.
- Inkables in the 7: 2 or fewer is the danger zone, 3-4 healthy, 5+ fine if there are plays.
- Bottom uninkables when there are more than 2 (Karsten); bottom expensive cards beyond one; bottom duplicate copies of the same cost slot, aim for a 1-2-3-4 curve.
- Keep the base character for a Shift card in hand. Song decks need both singers and songs.
- On the play (no first draw): favor proactive hands more strictly. On the draw, slightly greedier is fine.

## Inking
- Ink one card every turn for roughly the first 5 turns; after 5-7 ink you can stop unless the deck has 6+ drops or lots of draw.
- Plan the next few turns first, then ink the weakest card you won't need for that curve (often a spare high-cost duplicate, or the cheapest card if the top end is a 6-drop).
- Keep spare cheap cards to fill later gaps. Don't ink evasive or Bodyguard characters or key removal you'll need.

## Quest vs challenge (the lore race)
- Every turn, count turns-to-20 for both players and steer toward the smaller number for you. Many games are lost by the player winning the board while the opponent was two turns from 20.
- Default is to quest. Challenge when it helps the race: remove an (evasive) quester racing you, clear a blocker so a bigger character can quest safely, or kill a runaway value engine.
- Don't quest a character into a bigger ready character that kills it for free, unless you're far ahead in the race (then keep questing even at the cost of a character).
- Don't make even trades against characters that weren't threatening your race while your own lore stalls.
- Identify who is the beatdown. If you lose a straight sprint, switch to control: challenge their questers and win on cards.

## Card advantage and sequencing
- Play card draw first in the turn ("information is power").
- Free plays and discounts are the best value. Shift costs a card but buys tempo.
- Evasive and Bodyguard characters protect the race; willpower matters slightly more than strength or lore early.
- Answer a game-winning bomb immediately even at 1-for-1.

## What changed in the AI
- Mulligan follows the two-question test and the inkable/curve rules above.
- Inking plans the next turns' curve and inks the card least needed for it; inking slows after 6-7 ink unless the hand holds expensive cards.
- Board evaluation adds a lore-race clock term (turns-to-20 for both sides), so the AI challenges questers when it's losing the race and keeps questing when it's ahead.
- Quest safety: exerted characters that the opponent can kill for free are discounted, more so when we're not ahead in the race.
