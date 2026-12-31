# Crossword engine — one-page write-up

**What it is.** A creator agent turns one day's news into a 9×9 crossword (8 words, all connected); a player agent plays it as three fixed personas — sports fan, entertainment fan, current-affairs fan — with the brief's reading rules and give-up limits (3 / 4 / 6 misses in a row). A 5-round loop on 5 different days tunes the creator from how the player played, with no hand edits between rounds. Target: each persona solves 5 or 6 of 8 words.

## Key choices

- **News: Google News RSS, no key.** Three queries per day (sports / entertainment / current affairs), date-filtered to a single day. Every answer is a capitalised word from that day's headlines and snippets, tied to its source article, whose published date must match the puzzle date.
- **Grid: greedy placement with an exact run check,** using the checker's own numbering, so every maximal run on the grid equals a placed word. Every puzzle is verified against `check_puzzle.py` before it is written.
- **Player: top-3 guesses with confidence per clue;** a guess contradicting a confirmed crossing letter is discarded, unsolved words are re-prompted with their letter pattern (1 pass), and a word no guess fits is skipped and returned to. Live mode runs on Gemini (`gemini-3.5-flash-lite`); Groq and Mistral are wired too. Mock mode (template clues, rule-based player) is a fallback, not the submitted path.
- **Learning: one proportional controller** on the average solve count — it moves `headline_share` (and half as much `clue_directness`) toward the 5–6 band, and shifts one topic slot when the spread is wide. And the final run uses the **best round's** parameters, not the last round's: following every round's average ends on untested settings extrapolated after the final round, and on noisy news days that oscillates.

## What was rejected

- **Bing News RSS** (timed out) and **NDTV's feed** (malformed XML). BBC RSS covers too few days to be the main source.
- **Fetching full article text.** Google News links resolve to a JavaScript viewer shell, not publisher text — so "full articles" are RSS title + snippet, and the expert's advantage is smaller than the brief imagines.
- **Per-persona parameter rules.** Raising the dials for a struggling persona while lowering them for an over-solver in the same round cancelled out; replaced by the single step on the average.
- **Shuffling the placement pool.** It drifted the puzzle away from the creator's pick, so picked candidates are tried first and spares only fill gaps.

## What the creator learned

Live loop, Gemini, 27–31 Dec, `--quickwins --crossing`:

| Round | Sports | Entert. | Curr. aff. | Avg |
|---|---|---|---|---|
| 1 | 4 | 2 | 2 | 2.7 |
| 2 | 3 | 5 | 5 | 4.3 |
| 3 | 8 | 7 | 7 | 7.3 |
| 4 | 7 | 1 | 4 | 4.0 |
| 5 | 4 | 3 | 7 | 4.7 |

Averages: sports 5.2, entertainment 3.6, current affairs 5.0, overall 4.6. Best round: **round 2 (3/5/5)** — the only round with two personas in target — played at `headline_share` 0.45, `clue_directness` 0.65, mix {sports 3, entertainment 2, current_affairs 3}; those are the parameters the final run uses. Two transient Gemini 503s (rounds 1–2) were absorbed by the fallback chain. All 5 puzzles pass `check_puzzle.py`.

## Did it improve?

Yes, then it hit day-to-day variance. The average rose from 2.7 to 4.7, and the current-affairs fan — 0/8 in the first live run, before a knowledge-truncation bug was fixed (expert articles first, 12,000-char budget) — averaged 5.0. But only 2 of 15 persona-rounds landed in the 5–6 band: round 3 was too easy for everyone (8/7/7) and round 4 collapsed the entertainment fan to 1/8. The news day matters more than the tuning. Final run (1–3 Jan, unseen days): *[results to be added after the run]*.

## Where the player differs from a real person

- It only knows what it read that day — no general knowledge. A real sports fan knows a cricket county without reading that day's news.
- It links clues by word overlap with what it read; a real person understands paraphrase and synonyms.
- In mock mode the solve test reads the answer — a disclosed simulation shortcut. The live player never sees the answers, only the clues and its reading.
- Its difficulty is one global dial: it cannot be hard for one persona and easy for another, which is why the entertainment fan stays the weak spot.
