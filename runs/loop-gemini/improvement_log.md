# Improvement log

One entry per round: what each persona solved and exactly what the creator changed and why.

## Round 1 — 2026-12-27

Solves: sports_fan 2/8, entertainment_fan 4/8, current_affairs_fan 4/8

Topics: {'sports': 3, 'entertainment': 2, 'current_affairs': 3}; answers from headlines: 4, from story bodies: 4; news: rss; checker: PASS

Changes:

- Average solves 3.3/8 (target 5-6, easier overall; low sports_fan 2, high entertainment_fan 4): headline_share 0.35 -> 0.45 and clue directness 0.6 -> 0.65.

## Round 2 — 2026-12-28

Solves: sports_fan 3/8, entertainment_fan 5/8, current_affairs_fan 5/8

Topics: {'sports': 2, 'entertainment': 3, 'current_affairs': 3}; answers from headlines: 2, from story bodies: 6; news: rss; checker: PASS

Changes:

- Average solves 4.3/8 (target 5-6, easier overall; low sports_fan 3, high entertainment_fan 5): headline_share 0.45 -> 0.55 and clue directness 0.65 -> 0.7.

## Round 3 — 2026-12-29

Solves: sports_fan 8/8, entertainment_fan 4/8, current_affairs_fan 6/8

Topics: {'sports': 3, 'entertainment': 1, 'current_affairs': 4}; answers from headlines: 4, from story bodies: 4; news: rss; checker: PASS

Changes:

- Spread too wide (entertainment_fan 4 vs sports_fan 8): moved one word slot from sports to entertainment (mix now {'sports': 2, 'entertainment': 3, 'current_affairs': 3}).

## Round 4 — 2026-12-30

Solves: sports_fan 5/8, entertainment_fan 7/8, current_affairs_fan 5/8

Topics: {'sports': 3, 'entertainment': 3, 'current_affairs': 2}; answers from headlines: 4, from story bodies: 4; news: rss; checker: PASS

Changes:

- All personas solved 5-7 (target 5-6), average 5.7: no parameter change; the current settings are already in range.

## Round 5 — 2026-12-31

Solves: sports_fan 6/8, entertainment_fan 7/8, current_affairs_fan 7/8

Topics: {'sports': 2, 'entertainment': 3, 'current_affairs': 3}; answers from headlines: 5, from story bodies: 3; news: rss; checker: PASS

Changes:

- Average solves 6.7/8 (target 5-6, harder overall; low sports_fan 6, high entertainment_fan 7): headline_share 0.55 -> 0.45 and clue directness 0.7 -> 0.65.

## Best round: 4 — its parameters are the learned ones

Round 4 had 2/3 personas in the 5-6 target (the most of any round); on ties, the round whose average was closest to 5.5. The final run uses these parameters — the settings that actually produced the best round — not the settings the controller extrapolated after the last round.

## Learned parameters (saved to learned_params.json)

```json
{
  "headline_share": 0.55,
  "clue_directness": 0.7,
  "min_clue_overlap": 2,
  "topic_mix": {
    "sports": 2,
    "entertainment": 3,
    "current_affairs": 3
  },
  "quickwins": true,
  "crossing": true
}
```

Last round's parameters (for reference, not used): `{"clue_directness": 0.65, "crossing": true, "headline_share": 0.45, "min_clue_overlap": 2, "quickwins": true, "topic_mix": {"current_affairs": 3, "entertainment": 3, "sports": 2}}`
