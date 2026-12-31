# A/B results — mock mode, 5-round loop, 27-31 Dec 2026

Same news for every condition (each day fetched once and shared). Averages are solves out of 8 per persona, over 5 rounds. In-target = persona-rounds with 5-6 solves (of 15).

| Condition | Sports | Entert. | Curr. aff. | Overall | In target | Delta vs baseline |
|---|---:|---:|---:|---:|---:|---:|
| baseline | 5.80 | 4.80 | 5.00 | 5.20 | 6/15 | +0.00 |
| quickwins | 6.20 | 5.20 | 5.60 | 5.67 | 4/15 | +0.47 |
| crossing | 6.20 | 5.20 | 5.20 | 5.53 | 7/15 | +0.33 |
| both | 6.40 | 5.40 | 5.80 | 5.87 | 4/15 | +0.67 |

## Per-round solves

### baseline

- Round 1: sports 5, entertainment 3, current affairs 3
- Round 2: sports 4, entertainment 4, current affairs 4
- Round 3: sports 5, entertainment 5, current affairs 6
- Round 4: sports 8, entertainment 5, current affairs 5
- Round 5: sports 7, entertainment 7, current affairs 7

Final params: `{"clue_directness": 0.65, "crossing": false, "headline_share": 0.45, "min_clue_overlap": 2, "quickwins": false, "topic_mix": {"current_affairs": 2, "entertainment": 3, "sports": 3}}`

### quickwins

- Round 1: sports 8, entertainment 8, current affairs 8
- Round 2: sports 6, entertainment 5, current affairs 3
- Round 3: sports 4, entertainment 4, current affairs 6
- Round 4: sports 6, entertainment 2, current affairs 4
- Round 5: sports 7, entertainment 7, current affairs 7

Final params: `{"clue_directness": 0.63, "crossing": false, "headline_share": 0.41, "min_clue_overlap": 2, "quickwins": true, "topic_mix": {"current_affairs": 3, "entertainment": 2, "sports": 3}}`

### crossing

- Round 1: sports 5, entertainment 4, current affairs 3
- Round 2: sports 5, entertainment 4, current affairs 4
- Round 3: sports 5, entertainment 5, current affairs 6
- Round 4: sports 8, entertainment 5, current affairs 5
- Round 5: sports 8, entertainment 8, current affairs 8

Final params: `{"clue_directness": 0.65, "crossing": true, "headline_share": 0.45, "min_clue_overlap": 2, "quickwins": false, "topic_mix": {"current_affairs": 2, "entertainment": 3, "sports": 3}}`

### both

- Round 1: sports 8, entertainment 8, current affairs 8
- Round 2: sports 6, entertainment 5, current affairs 3
- Round 3: sports 4, entertainment 4, current affairs 6
- Round 4: sports 6, entertainment 2, current affairs 4
- Round 5: sports 8, entertainment 8, current affairs 8

Final params: `{"clue_directness": 0.63, "crossing": true, "headline_share": 0.41, "min_clue_overlap": 2, "quickwins": true, "topic_mix": {"current_affairs": 3, "entertainment": 2, "sports": 3}}`

Checker failures: none

## Non-fallback rounds only (the clean comparison)

The placement fallback (see below) produces all-headline puzzles (headline answers 8, body 0), which every persona can solve from headlines alone — so fallback rounds are much easier and inflate the averages above. Excluding them:

| Condition | Rounds kept | Sports | Entert. | Curr. aff. | Overall | In target | Fallback rounds |
|---|---:|---:|---:|---:|---:|---:|---|
| baseline | 4 | 5.50 | 4.25 | 4.50 | 4.75 | 6/12 | [5] |
| quickwins | 3 | 5.33 | 3.67 | 4.33 | 4.44 | 4/9 | [1, 5] |
| crossing | 4 | 5.75 | 4.50 | 4.50 | 4.92 | 7/12 | [5] |
| both | 3 | 5.33 | 3.67 | 4.33 | 4.44 | 4/9 | [1, 5] |

## What the numbers actually say

- **Crossing is the only upgrade with a clean positive effect.** Baseline and crossing played IDENTICAL puzzles in rounds 1-4 (same grid, words and clues — the creator side is unchanged and the parameter trajectories matched), so the comparison is a pure player test: crossing rescued 2 words the baseline missed (entertainment R1 word 8A TEST, sports R2 word 6D CRORE), +0.17 overall, in-target 7/12 vs 6/12. It also rescued one word per persona in the round-5 fallback puzzle (3D REVIEW, 7/7/7 -> 8/8/8).
- **Quick-wins' headline gain is a fallback artefact.** Its two fallback rounds scored 8/8/8 and 7/7/7; on its three non-fallback rounds it averaged 4.44, BELOW baseline's 4.75 (rounds 1-4) and 5.11 (same rounds 2-4). The round-1 fallback 8/8/8 also drove the controller to harden the dials (headline_share 0.35 -> 0.25), which depressed rounds 2-4. Anchored clues may also inflate mock scores: they carry more content words (names, numbers), so the mock overlap rule (>= 2 clue words in what was read) is easier to satisfy. That is a mock artefact — the live-mode effect is unknown.
- **Both = quick-wins plus crossing's round-5 rescues.** On non-fallback rounds both is identical to quick-wins (crossing rescued nothing in rounds 2-4); the +0.20 headline gain over quick-wins alone is the three round-5 pattern rescues.
- **News drift is as big as any upgrade.** The re-run baseline (overall 5.20) differs from the original 31 Dec loop (4.53) on the same dates — round 1 reproduces exactly (5/3/3), but later rounds differ because the RSS snapshot drifted (27 Dec: 112 articles now vs ~72 originally) and round 5 used the fallback. Upgrade deltas of +0.33 to +0.67 are within that drift; only the crossing-vs-baseline identical-puzzle comparison (+0.17, 2 rescues in 12 persona-rounds) is drift-free.

## Placement fallback (incidental fix, shared by all conditions)

The A/B exposed a pre-existing crash: `create_puzzle` raised `ValueError: could not place 8 words` when the drawn picks shared too few letters — on 31 Dec's fresh fetch only 2 of 10 pick seeds placed. Fix (in `creator.py`, same code for all conditions): if no mix-constrained attempt places, retry with the highest-scored candidate per topic in the target mix, then with the 8 highest-scored overall. It triggered in 6 of 20 A/B rounds (baseline R5; quickwins R1, R5; crossing R5; both R1, R5). Fallback puzzles are all-headline answers (headline 8, body 0) and noticeably easier. Without this fix the A/B — and the real final run — could crash on an unplaceable day.
The placed topic mix also often deviates from the target mix (e.g. baseline R1 target 3/3/2 placed 4/3/1): the mix dial is weak, because placement accepts any grid within deviation <= 2 of the target.
