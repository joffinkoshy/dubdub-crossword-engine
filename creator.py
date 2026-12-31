"""Creator agent: turns one day's news into a 9x9 crossword.

Placement rules (chosen to match check_puzzle.py exactly):
- a new word must cross at least one existing word at a shared letter;
- a new letter's perpendicular neighbours must be empty, so no accidental
  2-letter run appears in the grid;
- the cells just before / after a word must be empty or off-grid.
Numbering is a row-major scan; one number per start cell, shared by an
across and a down word starting there (exactly like the checker).
"""
import random
import re

import llm
from news import content_words

SIZE = 9


def _cells(r0, c0, direction, length):
    dr, dc = (0, 1) if direction == "across" else (1, 0)
    return [(r0 + k * dr, c0 + k * dc) for k in range(length)]


def _in_bounds(r, c):
    return 0 <= r < SIZE and 0 <= c < SIZE


def _runs_of(grid):
    """Every maximal letter-run (length >= 2) in the grid, as
    {(row, col, direction): answer}."""
    runs = {}
    for r in range(SIZE):
        for c in range(SIZE):
            if grid[r][c] == "#":
                continue
            if (c == 0 or grid[r][c - 1] == "#") and \
                    c + 1 < SIZE and grid[r][c + 1] != "#":
                w, x = "", c
                while x < SIZE and grid[r][x] != "#":
                    w += grid[r][x]
                    x += 1
                runs[(r, c, "across")] = w
            if (r == 0 or grid[r - 1][c] == "#") and \
                    r + 1 < SIZE and grid[r + 1][c] != "#":
                w, y = "", r
                while y < SIZE and grid[y][c] != "#":
                    w += grid[y][c]
                    y += 1
                runs[(r, c, "down")] = w
    return runs


def can_place(grid, word, r0, c0, direction, need_cross=True, placed=None):
    dr, dc = (0, 1) if direction == "across" else (1, 0)
    pr, pc = dc, dr  # perpendicular step
    cells = _cells(r0, c0, direction, len(word))
    if not all(_in_bounds(r, c) for r, c in cells):
        return False
    br, bc = r0 - dr, c0 - dc
    if _in_bounds(br, bc) and grid[br][bc] != "#":
        return False
    ar, ac = r0 + len(word) * dr, c0 + len(word) * dc
    if _in_bounds(ar, ac) and grid[ar][ac] != "#":
        return False
    crossing = False
    for k, (r, c) in enumerate(cells):
        ch = grid[r][c]
        if ch == "#":
            for nr, nc in ((r - pr, c - pc), (r + pr, c + pc)):
                if _in_bounds(nr, nc) and grid[nr][nc] != "#":
                    return False
        elif ch == word[k]:
            crossing = True
        else:
            return False
    if need_cross and not crossing:
        return False
    # Two different words may never start at the same cell in the same
    # direction (e.g. INDIA then INDIAN over it): the runs dict below is
    # keyed by (row, col, direction), so the second would silently hide
    # the first and the check would pass vacuously.
    for p in (placed or []):
        if (p["row"], p["col"], p["direction"]) == (r0, c0, direction):
            return False
    # Exact check: after this placement, every maximal run in the grid must
    # be exactly one of the placed words (plus this one). This catches the
    # case a new word swallows an existing word's start cell by extending
    # its run, which the local checks above cannot see.
    tmp = [row[:] for row in grid]
    _do_place(tmp, word, r0, c0, direction)
    runs = _runs_of(tmp)
    expect = {(p["row"], p["col"], p["direction"]): p["answer"]
              for p in (placed or [])}
    expect[(r0, c0, direction)] = word
    return runs == expect


def _do_place(grid, word, r0, c0, direction):
    for k, (r, c) in enumerate(_cells(r0, c0, direction, len(word))):
        grid[r][c] = word[k]


def _options(grid, word, placed):
    opts = []
    for r in range(SIZE):
        for c in range(SIZE):
            ch = grid[r][c]
            if ch == "#":
                continue
            for i, letter in enumerate(word):
                if letter != ch:
                    continue
                for direction in ("across", "down"):
                    dr, dc = (0, 1) if direction == "across" else (1, 0)
                    r0, c0 = r - i * dr, c - i * dc
                    if can_place(grid, word, r0, c0, direction,
                                 placed=placed):
                        opts.append((r0, c0, direction))
    return opts


def place_words(pool, seed, target=8):
    """Place `target` words from a pool larger than the target.

    pool is a (picked, spares) tuple: picked candidates are tried first (in
    shuffled order), spares only fill gaps, so the placed set keeps the
    pick's topic mix and headline/body split. Greedy with restarts: each
    attempt puts a medium word across the middle row, then places whatever
    else fits at a random valid crossing. Returns (placed, grid) or None.
    placed: list of dicts {answer, row, col, direction, cand}.
    """
    rng = random.Random(seed)
    for _attempt in range(60):
        grid = [["#"] * SIZE for _ in range(SIZE)]
        placed = []
        # The pool is ordered: picked candidates first, spares after. Shuffle
        # within each group only, so the placed set keeps the pick's topic
        # mix and headline/body split instead of drifting to whatever fits.
        picked, spares = pool
        order = list(picked)
        rng.shuffle(order)
        spare_order = list(spares)
        rng.shuffle(spare_order)
        order += spare_order
        # first word: prefer 5-7 letters across the middle row
        first = next((c for c in order if 5 <= len(c["answer"]) <= 7),
                     order[0])
        order.remove(first)
        order.insert(0, first)
        for cand in order:
            if len(placed) >= target:
                break
            ans = cand["answer"]
            if any(p["answer"] == ans for p in placed):
                continue
            if not placed:
                r0, c0 = 4, (SIZE - len(ans)) // 2
                if not can_place(grid, ans, r0, c0, "across",
                                 need_cross=False, placed=placed):
                    continue
                _do_place(grid, ans, r0, c0, "across")
                placed.append({"answer": ans, "row": r0, "col": c0,
                               "direction": "across", "cand": cand})
                continue
            opts = _options(grid, ans, placed)
            if not opts:
                continue
            r0, c0, direction = rng.choice(opts)
            _do_place(grid, ans, r0, c0, direction)
            placed.append({"answer": ans, "row": r0, "col": c0,
                           "direction": direction, "cand": cand})
        if len(placed) == target:
            return placed, grid
    return None


def number_grid(grid):
    """Return (numbers, runs): numbers maps (r,c) -> int; runs maps word id
    -> (direction, row1, col1, answer), exactly like check_puzzle.py."""
    numbers, runs, n = {}, {}, 0
    at = lambda r, c: grid[r][c] if _in_bounds(r, c) else "#"
    for r in range(SIZE):
        for c in range(SIZE):
            if at(r, c) == "#":
                continue
            starts = []
            for d, dr, dc in (("across", 0, 1), ("down", 1, 0)):
                if at(r - dr, c - dc) == "#" and at(r + dr, c + dc) != "#":
                    w, y, x = "", r, c
                    while at(y, x) != "#":
                        w += at(y, x)
                        y += dr
                        x += dc
                    starts.append((d, w))
            if starts:
                n += 1
                numbers[(r, c)] = n
                for d, w in starts:
                    runs[f"{n}{d[0].upper()}"] = (d, r + 1, c + 1, w)
    return numbers, runs


def _mask_answer(clue, ans):
    """Blank the answer AND any word containing it as a substring.

    The checker rejects a clue whose letters contain the answer anywhere,
    so "BUDGETS" or "BUDGETARY" in a clue for BUDGET fails the same way
    the bare answer does. Masking only the exact word leaks the answer
    through its inflections. Any word whose letters-only form contains
    the answer (case-insensitive) becomes "____".
    """
    low = ans.lower()
    def repl(m):
        word = m.group(0)
        letters = re.sub(r"[^a-z]", "", word.lower())
        return "____" if low in letters else word
    return re.sub(r"[A-Za-z]+", repl, clue)


def _anchor_score(sent, ans):
    """How strongly a sentence anchors on a specific fact: +2 per named
    entity (capitalised word that is not the answer), +2 for any digit
    (a number, a date, a score). A clue anchored on a fact fits one
    answer; a generic definition fits several synonyms (BUDGET could be
    PLAN, SPENDING, ESTIMATE...)."""
    score = 0
    for w in re.findall(r"[A-Za-z]+", sent):
        if re.match(r"[A-Z][a-z]{2,}$", w) and w.upper() != ans:
            score += 2
    if re.search(r"\d", sent):
        score += 2
    return score


def build_clue(cand, directness, use_llm=False, anchor=False,
               batch_clues=None):
    """A clue for `cand` (answer + source article).

    Template mode: take a real sentence from the story that contains the
    answer and blank the answer out ("The captain scored an unbeaten ____
    to seal the series"). Direct clues use the headline sentence; indirect
    ones use a sentence from the story text, so a headline-only reader
    cannot link them. LLM mode asks Groq and falls back to the template on
    any failure or validation miss.

    anchor=True (quick-wins upgrade): prefer sentences anchored on a
    named entity or a digit/date, and mask inflections of the answer too,
    so the clue points at one specific story, not a generic definition.

    batch_clues: {ANSWER: clue} from one make_clues_batch call for the
    whole puzzle (see create_puzzle). A word in there uses its batched
    clue; a word missing from it falls through to the single make_clue
    call, then the template, exactly as before.
    """
    art = cand["article"]
    ans = cand["answer"]
    if use_llm and batch_clues and ans.upper() in batch_clues:
        return batch_clues[ans.upper()]
    if use_llm:
        clue = llm.make_clue(ans, art.title, art.text(), directness,
                             anchor=anchor)
        if clue:
            return clue
    import hashlib
    rng = random.Random(int(hashlib.md5(
        (ans + "|" + art.title).encode()).hexdigest()[:8], 16))
    title_sents = [art.title] if art.title else []
    desc_sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+",
                                              art.description) if s.strip()]
    def has_ans(s):
        return re.search(rf"\b{re.escape(ans)}\b", s, re.I) is not None
    direct_pool = [s for s in title_sents if has_ans(s)]
    indirect_pool = [s for s in desc_sents if has_ans(s)]
    pool = direct_pool if rng.random() < directness else indirect_pool
    if not pool:
        pool = indirect_pool or direct_pool
    if pool:
        if anchor:
            # prefer the sentence anchored on a named entity or a number;
            # stable sort keeps the original order on ties
            sent = sorted(pool, key=lambda s: -_anchor_score(s, ans))[0]
        else:
            sent = pool[0]
        clue = _mask_answer(sent, ans)
        clue = clue.strip()
        # keep a window around the blank so the clue stays short, cut at
        # word boundaries so it never starts or ends mid-word
        if len(clue) > 90:
            b = clue.find("____")
            start = max(0, b - 35)
            if start > 0:
                sp = clue.find(" ", start)
                start = sp + 1 if sp != -1 else start
            end = min(len(clue), b + 55)
            if end < len(clue):
                sp = clue.rfind(" ", 0, end)
                end = sp if sp > b else end
            clue = ("…" if start > 0 else "") + clue[start:end].strip() + \
                ("…" if end < len(clue) else "")
        letters = re.sub(r"[^a-z]", "", clue.lower())
        if ans.lower() not in letters and len(clue) >= 3:
            return clue
    # fallback: headline content words minus the answer (and minus any
    # word containing the answer, e.g. BUDGETS for BUDGET — the checker
    # rejects those too, so they must not leak into the clue)
    head = [w for w in content_words(art.title)
            if ans.lower() not in re.sub(r"[^a-z]", "", w.lower())]
    body = [w for w in content_words(art.description + " " + art.body)
            if ans.lower() not in re.sub(r"[^a-z]", "", w.lower())
            and w not in head]
    n_target = 4
    k = max(1, round(directness * n_target))
    words = head[:k] + body[: max(0, n_target - k)]
    clue = _mask_answer(_clean_clue(words, ans), ans)
    if not clue:
        clue = f"From the news: {art.topic.replace('_', ' ')}"
    return clue


def _clean_clue(words, ans):
    """Join words into a clue with the answer nowhere in it (checker rule)."""
    words = list(words)
    while words:
        clue = " ".join(words)
        clue = clue[0].upper() + clue[1:] if clue else clue
        letters = re.sub(r"[^a-z]", "", clue.lower())
        if ans.lower() not in letters and len(clue) >= 3:
            return clue
        words.pop()
    return ""


def pick_candidates(candidates_by_topic, topic_mix, headline_share, seed):
    """Pick 8 primary candidates honouring the topic mix and headline_share,
    plus spares (next-best per topic) in case a primary will not place.

    headline_share: fraction of non-expert slots whose answer is taken from
    the headline (knowable by every persona) vs from the story body only
    (knowable only by that topic's expert reader).
    Returns (picked, spares).
    """
    rng = random.Random(seed)
    picked, spares = [], []
    used = set()
    for topic, count in topic_mix.items():
        pool = [c for c in candidates_by_topic.get(topic, [])
                if c["answer"] not in used]
        head = [c for c in pool if c["in_title"]]
        body = [c for c in pool if not c["in_title"]]
        for _ in range(count):
            use_head = rng.random() < headline_share
            src = head if use_head else body
            if not src:
                src = body if head else head
            if not src:
                break
            c = src.pop(0)
            picked.append(c)
            used.add(c["answer"])
        for c in head[:2] + body[:2]:
            if c["answer"] not in used:
                spares.append(c)
                used.add(c["answer"])
    # fill any shortfall from whatever is left, keeping answers unique
    if len(picked) < 8:
        rest = [c for t in candidates_by_topic.values() for c in t
                if c["answer"] not in used]
        rest.sort(key=lambda c: -c["score"])
        for c in rest[: 8 - len(picked)]:
            picked.append(c)
            used.add(c["answer"])
    return picked[:8], spares


def create_puzzle(articles, candidates_by_topic, params, puzzle_id, news_date,
                  seed, mode):
    """Build one puzzle (grid + words, no plays yet). Returns (puzzle, info).

    info records how the puzzle was built (candidates seen, topic counts,
    headline/body split) for the improvement log.
    """
    use_llm = (mode == "live")
    result = None
    best = None  # closest-to-mix attempt, used only if no attempt matches
    fallback_used = False
    for attempt in range(8):
        picked, spares = pick_candidates(
            candidates_by_topic, params["topic_mix"],
            params["headline_share"], seed + attempt)
        if len(picked) < 8:
            continue
        res = place_words((picked, spares), seed + attempt)
        if res is None:
            continue
        placed, grid = res
        counts = {}
        for p in placed:
            counts[p["cand"]["article"].topic] = \
                counts.get(p["cand"]["article"].topic, 0) + 1
        deviation = sum(abs(counts.get(t, 0) - n)
                        for t, n in params["topic_mix"].items())
        if best is None or deviation < best[0]:
            best = (deviation, placed, grid)
        if deviation <= 2:
            result = (placed, grid)
            break
    if result is None:
        if best is not None:
            _, placed, grid = best
            result = (placed, grid)
    if result is None:
        # Relaxed fallback: the mix-constrained picks would not place on
        # this day's news at all (on 31 Dec's fresh fetch only 2 of 10
        # pick seeds placed — the drawn words share too few letters for
        # a connected 9x9). First retry with the highest-scored candidate
        # per topic in the target mix (top-scored words are shorter and
        # share letters, so they place); if even that fails, take the 8
        # highest-scored candidates across topics regardless of mix. A
        # puzzle with a different topic mix beats no puzzle — and a crash
        # that kills the whole loop. Deterministic (score-sorted pools,
        # fixed seeds).
        flat = sorted((c for t in candidates_by_topic.values() for c in t),
                      key=lambda c: -c["score"])
        mix_pick, mix_spares, used = [], [], set()
        for topic, n in params["topic_mix"].items():
            pool = sorted(
                (c for c in candidates_by_topic.get(topic, [])
                 if c["answer"] not in used),
                key=lambda c: -c["score"])
            for c in pool[:n]:
                mix_pick.append(c)
                used.add(c["answer"])
            for c in pool[n:n + 3]:
                mix_spares.append(c)
                used.add(c["answer"])
        for picked, spares, seed_base in (
                (mix_pick, mix_spares, 1000),
                (flat[:8], flat[8:20], 2000)):
            for attempt in range(8):
                res = place_words((picked, spares), seed + seed_base + attempt)
                if res is not None:
                    result = res
                    fallback_used = True
                    break
            if result is not None:
                break
    if result is None:
        raise ValueError(
            f"could not place 8 words on the grid for {news_date}")
    placed, grid = result
    numbers, runs = number_grid(grid)
    words = []
    # One batched clue call for the whole puzzle instead of 8 separate
    # ones (call-volume cut, 31 Dec 2026): a 5-round loop drops from ~85
    # LLM calls to ~35. Any word the batch misses falls back to a single
    # make_clue call, then the template, inside build_clue.
    batch_clues = {}
    if use_llm:
        items = [{"answer": p["answer"],
                  "headline": p["cand"]["article"].title,
                  "article_text": p["cand"]["article"].text()}
                 for p in placed]
        batch_clues = llm.make_clues_batch(
            items, params["clue_directness"],
            anchor=params.get("quickwins", False))
        if len(batch_clues) < len(placed):
            print(f"[creator] batch clues gave {len(batch_clues)}/"
                  f"{len(placed)}; falling back per-word for the rest")
    for p in placed:
        num = numbers[(p["row"], p["col"])]
        wid = f"{num}{'A' if p['direction'] == 'across' else 'D'}"
        exp_dir, exp_row, exp_col, exp_ans = runs[wid]
        assert (exp_dir, exp_row, exp_col, exp_ans) == (
            p["direction"], p["row"] + 1, p["col"] + 1, p["answer"]), \
            f"numbering mismatch for {wid}"
        clue = build_clue(p["cand"], params["clue_directness"], use_llm,
                          anchor=params.get("quickwins", False),
                          batch_clues=batch_clues)
        art = p["cand"]["article"]
        words.append({
            "id": wid, "direction": p["direction"], "row": p["row"] + 1,
            "col": p["col"] + 1, "answer": p["answer"], "clue": clue,
            "topic": art.topic,
            "source": {"title": art.title, "url": art.url,
                       "published_date": art.pub_date.isoformat()},
        })
    words.sort(key=lambda w: w["id"])
    puzzle = {
        "puzzle_id": puzzle_id,
        "news_date": news_date.isoformat(),
        "grid": ["".join(row) for row in grid],
        "words": words,
        "plays": [],
        "mode": mode,
        "news_source": "rss",
    }
    info = {
        "topics": {t: sum(1 for w in words if w["topic"] == t)
                   for t in params["topic_mix"]},
        "headline_answers": sum(1 for p in placed if p["cand"]["in_title"]),
        "body_answers": sum(1 for p in placed if not p["cand"]["in_title"]),
        "placement_fallback": fallback_used,
    }
    return puzzle, info
