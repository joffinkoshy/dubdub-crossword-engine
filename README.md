# dubdub crossword engine

Two agents for the dubdub AI Engineer Intern assignment (due Sun 3 Jan
2027, 11:59 PM IST): a **creator** that turns one day's news into a 9×9
crossword (exactly 8 words, all connected), and a **player** that plays it
as three fixed personas — sports fan, entertainment fan, current-affairs
fan — with the brief's exact reading rules and give-up limits (3 / 4 / 6
misses in a row). A self-improvement loop runs 5 rounds on 5 different
days with no hand edits; after each round the creator updates its own
parameters from that round's numbers. A final run plays the improved
creator on 3 unseen days.

**Status (31 Dec 2026, live loop on Gemini):** the 5-round loop ran live
on Gemini (`gemini-3.5-flash-lite`) with `--quickwins --crossing` on
27–31 Dec news — rounds 4/2/2, 3/5/5, 8/7/7, 7/1/4, 4/3/7 (overall 4.6,
only 2/15 persona-rounds in the 5–6 target; the current-affairs fan
averaged 5.0, the entertainment fan 3.6). All 5 loop puzzles pass
`check_puzzle.py`; the learned parameters are now live-tuned
(`headline_share` 0.63, `clue_directness` 0.74, mix {2,4,2}). See
`ONE_PAGE.md` for the write-up and `runs/loop-gemini/improvement_log.md`
for the per-round log. The mock dry-run numbers are kept in `ONE_PAGE.md`
for comparison; the final run on 1–3 Jan 2027 is still to do.

**A/B test, 31 Dec 2026 (mock mode, same news for all conditions):**
baseline 5.20 overall solves/8, quick-wins 5.67 (+0.47), crossing-aware
5.53 (+0.33), both 5.87 (+0.67). But the headline gains are inflated by
all-headline fallback puzzles (see below); on non-fallback rounds only
crossing is cleanly positive (+0.17 overall, 2 pattern rescues in 12
persona-rounds, in-target 7/12 vs baseline 6/12). Full tables and the
honest reading are in `runs/ab-results.md`. `learned_params.json` held the parameters from the "both" A/B run
(headline_share 0.41, clue_directness 0.63, mix {sports 3, entertainment
2, current_affairs 3}, both flags on) until the live Gemini loop on 31 Dec
overwrote it with live-tuned parameters (0.63/0.74, mix {2,4,2}); the
pre-A/B parameters are backed up at `learned_params.json.pre-ab`.

## Files

| File | What it does |
|---|---|
| `main.py` | CLI: `one`, `loop`, `final` |
| `news.py` | Google News RSS fetch (3 topic queries/day, `after:`/`before:` date filters), candidate extraction |
| `mock_news.py` | Clearly labelled fake news, used only if RSS is unreachable |
| `creator.py` | Grid placement (exact run check, checker-identical numbering), clue building, candidate picking |
| `player.py` | The three personas; attempt recording and give-up logic exactly as the checker validates |
| `llm.py` | LLM client — Groq (`openai/gpt-oss-120b` / `openai/gpt-oss-20b`), Mistral (`mistral-medium-latest` / `mistral-small-latest`), Gemini (`gemini-3.5-flash-lite` / `gemini-3.8-flash`); provider by `LLM_PROVIDER` or whichever key is set; keys only from the environment |
| `params.py` | Creator parameters + the learning controller; `quickwins` / `crossing` feature flags |
| `engine.py` | `run_day` / `run_loop` / `run_final`; every puzzle is verified against the checker before it is written |
| `check_puzzle.py` | dubdub's starter checker (unchanged validation logic) |
| `sample_puzzle.json` | dubdub's starter puzzle (still passes) |
| `learned_params.json` | Parameters learned by the 5-round loop (currently live-tuned by the Gemini loop on 31 Dec: 0.63/0.74, mix {2,4,2}) |
| `learned_params.json.pre-ab` | Backup of the parameters before the A/B test |
| `ab_test.py` | A/B driver: 4 conditions × 5-round loop on the same fetched news, writes `runs/ab-results.md` |
| `runs/ab-baseline/` `runs/ab-quickwins/` `runs/ab-crossing/` `runs/ab-both/` | A/B loop puzzles + improvement logs per condition |
| `runs/ab-results.md` / `.json` | A/B results tables, including the non-fallback breakdown |
| `runs/loop/` | Loop puzzles `loop-1..5.json` + `improvement_log.json` / `.md` |
| `runs/final/` | Dry-run final puzzles `final-1..3.json` (24–26 Dec 2026) |

## Commands

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt   # requests only

# one day, mock mode (no key needed)
.venv/bin/python main.py one --date 2026-12-30 --mode mock --out /tmp/puzzle.json

# the 5-round self-improvement loop (5 different days, no hand edits)
.venv/bin/python main.py loop --start 2026-12-27 --days 5 --mode mock --out-dir runs/loop

# the loop with one or both upgrades on
.venv/bin/python main.py loop --start 2026-12-27 --days 5 --mode mock --quickwins --crossing --out-dir runs/loop-upgraded

# A/B test the two upgrades (mock; same news for all four conditions)
python3 ab_test.py   # writes runs/ab-baseline, ab-quickwins, ab-crossing, ab-both + runs/ab-results.md

# the final run: improved creator on 3 unseen days (uses learned_params.json)
.venv/bin/python main.py final --dates 2026-12-24,2026-12-25,2026-12-26 --mode mock --out-dir runs/final

# verify any puzzle against dubdub's checker
python3 check_puzzle.py runs/final/final-1.json
python3 check_puzzle.py sample_puzzle.json
```

## Mock vs live

- **Mock mode (`--mode mock`, default):** no key, no network beyond the
  news RSS. Clues are sentences from the source article with the answer
  blanked out as `____`; the player solves by a hard rule (answer must
  appear in what the persona read, plus a clue-word overlap check).
  Deterministic for a given news day (seeds are the date).
- **Live mode (`--mode live`):** set a key (`GEMINI_API_KEY`,
  `GROQ_API_KEY` or `MISTRAL_API_KEY`, or `LLM_PROVIDER` to pick) and
  the creator asks the LLM to write each clue and the player asks it to
  solve each puzzle as the persona. The checker, the attempt recording
  and the give-up logic are identical. The key is read from the
  environment at call time and is never logged, stored or written to any
  file. If an LLM call fails, that clue falls back to the mock template
  (clue generation) or to no answer (player guesses). The live loop ran
  on Gemini on 31 Dec (see Status above); Groq's free tier is 100
  requests/day and Mistral's free mode has no API usage.

## What the live run on Sun 3 Jan should be

```bash
export GEMINI_API_KEY="..."   # your key, never pasted into a file
LLM_PROVIDER=gemini .venv/bin/python main.py final --dates 2027-01-01,2027-01-02,2027-01-03 \
    --mode live --quickwins --crossing --out-dir runs/final-real
python3 check_puzzle.py runs/final-real/final-1.json runs/final-real/final-2.json runs/final-real/final-3.json
```

The final run reuses the live-tuned `learned_params.json` from the
Gemini loop (0.63/0.74, mix {2,4,2}, both upgrades on). Use fresh days
the loop has not seen (the loop used 27–31 Dec 2026), and include the day
before submission (Sat 2 Jan 2027). Gemini is the tested live path:
Groq's 100/day quota was exhausted by the first live loop (it resets
5:30 AM IST 1 Jan), and Mistral's free mode has no API usage (HTTP 402).
The final run refuses mock news — if RSS is unreachable it fails loudly
instead of building puzzles from fake news, so check
`news_source: "rss"` in the outputs. Do **not** submit anything from this
folder directly: Joffin reviews the puzzles and the write-up first, then
submits himself.

## Mac commands

```bash
# copy this folder to the Mac (Joffin does this himself; the Mac was offline)
cp -r dubdub-crossword-engine ~/Desktop/dubdub-crossword-engine
cd ~/Desktop/dubdub-crossword-engine
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
export GEMINI_API_KEY="..."          # add to ~/.zshrc so it persists
.venv/bin/python main.py one --date 2027-01-03 --mode live --out /tmp/puzzle.json
LLM_PROVIDER=gemini .venv/bin/python main.py final --dates 2027-01-01,2027-01-02,2027-01-03 --mode live --quickwins --crossing --out-dir runs/final-real
python3 check_puzzle.py runs/final-real/final-1.json runs/final-real/final-2.json runs/final-real/final-3.json
```

## Honest limits (read before submitting)

- **"Full articles" are RSS snippets here.** Google News redirect links
  do not resolve to publisher text from this VM (JavaScript viewer
  shell), so the expert persona reads title + description snippet, not
  the article. The expert/non-expert gap is smaller than the brief
  imagines. Article bodies are recorded as `body_source: "snippet"`;
  no fake article text or fake URLs are ever invented.
- **Live mode is verified end to end on the Mac (Gemini, 31 Dec).** The
  5-round live loop ran and all puzzles pass; the current-affairs fan
  averaged 5.0 after the knowledge-truncation fix (expert articles
  first, 12000-char budget, regression test in `test_knowledge.py`) —
  the 0/8 from the first live run is fixed. Live scores are lower and
  more volatile than mock (overall 4.6, 2/15 persona-rounds in target),
  so the final run's numbers are the ones that count.
- **Final days are enforced unseen:** `seen_dates.json` records loop and
  final dates and `run_final` refuses a date the loop already used.
- **Difficulty varies by news day.** Five rounds is a small sample;
  holiday news (25 Dec) is thin and pulled the sports fan to 2/8 in the
  dry run. The learned parameters are a starting point, not a guarantee.
- **The player uses crossing letters only with `--crossing`.** With the
  flag on, the mock player skips words it cannot solve and returns to
  them once ≥2 letters are filled by crossings — a disclosed simulation
  shortcut (it consults the answer; see `ONE_PAGE.md`). Live mode asks
  for top-3 guesses with confidence per clue and re-prompts unsolved
  words with their letter pattern (1 pass). Without the flag it still
  attempts in order and never skips. Live crossing-aware play was
  verified in the Gemini loop on 31 Dec.
- **Placement can fail on a hard day — now with a fallback.** On 31 Dec's
  fresh RSS fetch only 2 of 10 mix-constrained pick seeds placed, and
  the original `create_puzzle` raised `ValueError`, killing the loop.
  It now retries with the highest-scored candidate per topic in the
  target mix, then the 8 highest-scored overall. The fallback triggered
  in 6 of 20 A/B rounds; fallback puzzles are all-headline answers
  (headline 8, body 0) and noticeably easier, which inflates the A/B
  headline averages — see `runs/ab-results.md` for the non-fallback
  breakdown.
- **Mock anchoring may flatter the quick-wins.** Anchored clues carry
  more content words (names, numbers), so the mock overlap rule (≥2
  clue words in what was read) is easier to satisfy. The live-mode
  effect of anchoring is unknown until the Mac run.
- **News drift is as big as any upgrade.** Re-running the baseline loop
  on the same dates gave overall 5.20 vs the original loop's 4.53,
  because the RSS snapshot changed (27 Dec: 112 articles now vs ~72
  originally). Five rounds is a small sample; treat A/B deltas of
  +0.33 to +0.67 as suggestive, not conclusive.
- **The placed topic mix often deviates from the target mix** (e.g.
  baseline round 1 targeted 3/3/2 and placed 4/3/1): the mix dial is
  weak, because placement accepts any grid within deviation ≤ 2 of the
  target.
