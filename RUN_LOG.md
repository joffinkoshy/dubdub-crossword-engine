# RUN_LOG.md — dubdub crossword engine build

Chronological log of what was run and what happened. All times IST,
31 Dec 2026, in the VM (`~/workspace/dubdub-crossword-engine/`).
No `GROQ_API_KEY` was set in the VM at any point, so everything below
is mock mode unless stated otherwise.

## Setup and verification

- Read the assignment brief PDF in full
  (`~/workspace/your_files/dubdub AI intern assignment - crossword engine.pdf`).
- `python3 check_puzzle.py sample_puzzle.json` → **PASS** (the starter
  files were already in place; the checker's `gave_up` line already had
  the parentheses fix from the earlier transcription).
- Environment: Python 3.12.3, requests 2.31.0.

## News fetching — what works, what does not

- Google News RSS search works, including `after:`/`before:` date
  filters for specific days. Verified: a cricket query returned 108
  recent items; a 26 Dec query returned 100 items.
- Google News article redirect links (`news.google.com/rss/articles/...`)
  do **not** resolve to publisher text from the VM (JavaScript viewer
  shell, ~612 KB, 0 paragraphs; one proxy error). The `CBMi` token is an
  opaque article ID, not a URL. Article bodies are therefore the RSS
  title + description snippet, recorded as `body_source: "snippet"`.
- Bing News RSS timed out. BBC RSS works with direct article URLs
  (world 28 items, sport 70 items, ~30–31 Dec only). NDTV's feed is
  malformed XML.
- Google News 429 rate-limiting hit during development: fixed with
  429 retry + backoff and a 1.5 s sleep between the 3 topic queries.

## Bugs found and fixed during the build

1. **Duplicate answers across topics** — the same name (e.g. a paper's
   name) appeared in two topic feeds. Fixed with a global dedupe in
   extraction and in picking.
2. **Placement failures** — pool-based greedy placement with spares and
   8 pick/place retry attempts; topic-mix deviation check (≤ 2).
3. **A new word could swallow an existing word's start cell** by
   extending its run. Fixed with an exact `_runs_of` check in
   `can_place`: after tentative placement, every maximal run must equal
   a placed word.
4. **Same-start overwrite (found 31 Dec, ~06:29 IST).** `INDIA` and
   `INDIAN` were placed at the same cell, same direction: the exact-run
   check's `expect` dict is keyed by (row, col, direction), so the
   second word silently overwrote the first and the check passed
   vacuously. The puzzle then failed the numbering assertion. Fixed by
   rejecting any placement whose (row, col, direction) matches a placed
   word. Reproduced with seed 12345 before fixing; consistent after.
5. **Clue quality** — first version built clues from headline word
   salad; replaced with sentence-based blank clues (answer → `____`).
6. **One article filling the puzzle** — per-article cap of top 2
   headline + top 2 body-only candidates.
7. **Title byline leak** — Google News titles carry ` - Publisher` /
   ` | Author` suffixes that became answers and clue text (e.g.
   "Geoff Lemon", "The Guardian"). Stripped from titles *and*
   descriptions. Clue windowing now cuts at word boundaries (was
   cutting mid-word, e.g. "…om January").
8. **Controller cancellation (found 31 Dec, ~06:33 IST).** First
   controller raised the dials for a struggling persona and lowered
   them for an over-solving one in the same round — the two changes
   cancelled out (round 2: 0.25 → 0.35 → 0.25). Replaced with a single
   proportional step on the *average* solve count, plus a topic-mix
   shift only when one persona is under 5 while another is over 6.
9. **Placement drift (found 31 Dec, ~06:33 IST).** Shuffling the whole
   pool destroyed the pick's composition: headline count was 3–5
   regardless of `headline_share`. Fixed by trying picked candidates
   first (shuffled within the group), spares only to fill gaps. After
   the fix the headline count tracks the dial (2 at 0.35, 4 at 0.55).
10. **Non-deterministic `hash()` seed in `build_clue`** — replaced with
    an MD5-based seed so mock runs are reproducible.

## Runs

### One-day mock run, 2026-12-30 (~06:29 IST, before fixes 8–10)

- First attempt crashed on bug 4 (numbering mismatch for 5A).
- After fixing bug 4: checker PASS, solves 3/5/3 (sports 3, gave up;
  entertainment 5; current affairs 3), headline 2 / body 6. Too hard —
  which is what the loop is for.

### First 5-round loop, 27–31 Dec 2026 (~06:33 IST, before fixes 8–9)

- Ran end to end, no crashes, all 5 puzzles PASS.
- Solves: R1 7/6/5, R2 3/7/4, R3 4/3/5, R4 7/4/5, R5 7/6/5.
- Showed the controller-cancellation and placement-drift bugs (see
  above). Discarded; re-ran after the fixes.

### Second 5-round loop, 27–31 Dec 2026 (~06:34 IST)

- `python3 main.py loop --start 2026-12-27 --days 5 --mode mock --out-dir runs/loop` — 41 s, no crashes, all 5 puzzles PASS.
- R1 27 Dec: 5/3/3 (avg 3.7) → headline_share 0.35 → 0.45, directness 0.60 → 0.65
- R2 28 Dec: 3/4/3 (avg 3.3) → headline_share 0.45 → 0.55, directness 0.65 → 0.70
- R3 29 Dec: 5/5/6 (avg 5.3) → no change, all in range
- R4 30 Dec: 6/5/5 (avg 5.3) → no change, all in range
- R5 31 Dec: 5/6/3 (avg 4.7) → headline_share 0.55 → 0.63, directness 0.70 → 0.74
- Learned params saved to `learned_params.json`: headline_share 0.63,
  clue_directness 0.74, min_clue_overlap 2, mix {sports 3,
  entertainment 3, current_affairs 2}. Log at
  `runs/loop/improvement_log.json` and `runs/loop/improvement_log.md`.

### Final dry run, 24–26 Dec 2026 (~06:35 IST)

- `python3 main.py final --dates 2026-12-24,2026-12-25,2026-12-26 --mode mock --out-dir runs/final` — 25 s, all 3 PASS.
- final-1 (24 Dec): 7/5/6 — sports 7, just over target.
- final-2 (25 Dec): 2/6/6 — Christmas Day news is thin; the puzzle had
  only 2 sports words, the sports fan solved both, then hit its 3-miss
  limit on non-sports words before reaching solvable ones.
- final-3 (26 Dec): 6/6/6 — all three in target.
- `python3 check_puzzle.py runs/final/final-1.json runs/final/final-2.json runs/final/final-3.json` → PASS × 3.
- `python3 check_puzzle.py sample_puzzle.json` → PASS (unchanged).

## Verification checks (all done 31 Dec 2026)

- (a) `check_puzzle.py` still PASSES `sample_puzzle.json`. Yes.
- (b) Full 5-round loop in mock mode on 5 recent days of real fetched
  news, no hand edits, no crashes. Yes (second run above).
- (c) Final-run command on 3 other days as a dry run, all 3 PASS. Yes.
- (d) Improvement log shows real per-round numbers and genuine
  parameter changes. Yes — headline_share moved 0.35 → 0.45 → 0.55 →
  0.63 and directness 0.60 → 0.65 → 0.70 → 0.74; two rounds made no
  change because all personas were in range, which the log says.
- (e) No key/token/credential in any file. Grep for `sk-`,
  `tvly-`, Groq key patterns → zero hits. `GROQ_API_KEY` appears only
  as `os.environ.get("GROQ_API_KEY")` in `llm.py`; no key value exists
  anywhere in the folder.

## Not done / needs Joffin

- Live mode (Groq) not exercised end to end — no key in this VM. The
  real final run on Sun 3 Jan needs his `GROQ_API_KEY` on his Mac and
  fresh days (e.g. 1, 2, 3 Jan 2027, including Sat 2 Jan).
- `ONE_PAGE.md` is a draft from the mock dry-run numbers; he should
  review it before it goes in the submission.
- Nothing was emailed, submitted, or pushed to GitHub. Nothing was
  copied to the Mac (it is offline; he copies files himself).
