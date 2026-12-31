"""Player agent: three personas play the same puzzle.

Rules from the brief, exactly:
- sports_fan reads full articles on cricket/football/other sports and
  headlines only otherwise; gives up after 3 misses in a row.
- entertainment_fan reads full articles on films/music/celebrities and
  headlines only otherwise; gives up after 4 misses in a row.
- current_affairs_fan reads full articles on politics/business/tech and
  headlines only otherwise; gives up after 6 misses in a row.
- No memory between puzzles, never changes, never sees the answers.

Rule-based (mock) solve test for a word from article A:
  knows    = the answer appears as a whole word in what this persona read
             of A (full text if A's topic is its expertise, title only if not)
  linkable = at least `min_clue_overlap` of the clue's content words also
             appear in that same text (so a vague clue can stump a reader
             who only saw the headline, while the expert who read the story
             can still link it).
A persona tries its own-topic words first, then the rest, each word once.
A miss is recorded as "".

Crossing upgrade (params["crossing"], 31 Dec 2026): the player uses the
letters already on the grid, the way every serious crossword solver does
(propose candidates, clip by crossings, re-prompt with the pattern,
skip-and-return). In mock mode a word the rule cannot solve directly
counts as solved if at least 2 of its letters are already filled by
crossing solved words AND the answer appears in what that persona read
(_pattern_solvable). That is the same kind of simulation shortcut as
rule_solves — it consults the ground truth — and is disclosed in
ONE_PAGE.md. In live mode the LLM is asked for top-3 guesses with
confidence per clue; a guess contradicting a confirmed crossing letter
is discarded at once; unsolved words are re-prompted (up to 2 passes)
with their letter pattern, and a word no guess fits is skipped, not
guessed against known letters.
"""
import re
import sys

import llm
from news import content_words

PERSONAS = [
    ("sports_fan", "sports", 3),
    ("entertainment_fan", "entertainment", 4),
    ("current_affairs_fan", "current_affairs", 6),
]


def _words_set(text):
    return set(re.findall(r"[A-Z]+", (text or "").upper()))


def _knowledge(article, expertise):
    if article.topic == expertise:
        return article.text()
    return article.title


def rule_solves(word, article, expertise, min_clue_overlap):
    know = _words_set(_knowledge(article, expertise))
    if word["answer"] not in know:
        return False
    clue_words = set(content_words(word["clue"]))
    overlap = len(clue_words & know)
    return overlap >= min_clue_overlap


def build_knowledge(articles_by_title, expertise):
    """Text this persona actually read, expert articles first.

    Expert articles (full text) come first so a length cap can only cut
    non-expert headlines, never the expertise the persona depends on.
    Before this fix the articles stayed in fetch order (sports, then
    entertainment, then current affairs), so the 4000-char cap in the LLM
    call cut off the current-affairs fan's own reading and it solved 0.
    """
    expert, other = [], []
    for art in articles_by_title.values():
        if art.topic == expertise:
            expert.append(art.title + ". " + art.description + " " + art.body)
        else:
            other.append(art.title)
    return " ".join(expert + other)


def _word_cells(word):
    """0-based (row, col) cells of a word (its row/col are 1-based)."""
    r0, c0 = word["row"] - 1, word["col"] - 1
    if word["direction"] == "across":
        return [(r0, c0 + i) for i in range(len(word["answer"]))]
    return [(r0 + i, c0) for i in range(len(word["answer"]))]


def _crossings(word_list):
    """For each word id, {letter position: (crossing word id, its position)}
    for every cell shared with another word. A valid grid shares at most
    one cell between any two words."""
    cells = {w["id"]: _word_cells(w) for w in word_list}
    cross = {wid: {} for wid in cells}
    ids = list(cells)
    for a in range(len(ids)):
        for b in range(a + 1, len(ids)):
            wa, wb = ids[a], ids[b]
            for ia, cell in enumerate(cells[wa]):
                if cell in cells[wb]:
                    ib = cells[wb].index(cell)
                    cross[wa][ia] = (wb, ib)
                    cross[wb][ib] = (wa, ia)
    return cross


def _knows(word, article, expertise):
    """The answer appears as a whole word in what this persona read of the
    word's source article (full text if expert, title only otherwise)."""
    return word["answer"] in _words_set(_knowledge(article, expertise))


def _filled_positions(word, cross, solved):
    """Letter positions of `word` already filled by crossing solved words."""
    return {i for i, (other, _o) in cross.get(word["id"], {}).items()
            if other in solved}


def _pattern_solvable(word, cross, solved, articles_by_title, expertise):
    """Pattern-completion rule (mock mode, crossing upgrade only): a word
    counts as solved when at least 2 of its letters are already filled by
    crossing solved words AND the answer appears in what the persona read.
    SIMULATION SHORTCUT: it consults the ground truth (the answer), just
    like rule_solves — it models what the research shows, that crossings
    disambiguate an answer the solver could not pick from the clue alone,
    but it is not independent solving. Disclosed in ONE_PAGE.md."""
    if len(_filled_positions(word, cross, solved)) < 2:
        return False
    art = articles_by_title[word["source"]["title"]]
    return _knows(word, art, expertise)


def _pattern_string(word, cross, solved, word_by_id):
    """Pattern for a word from solved crossings: confirmed letters, _ for
    gaps, e.g. "B _ D G _ T". The letter at a filled position is the
    crossing word's letter, which in a valid grid equals this word's
    letter there."""
    out = []
    for i in range(len(word["answer"])):
        other = cross.get(word["id"], {}).get(i)
        if other and other[0] in solved:
            out.append(word_by_id[other[0]]["answer"][other[1]])
        else:
            out.append("_")
    return " ".join(out)


def _fill_cells(word, filled):
    """Record a solved word's letters in the filled-cells map."""
    for i, cell in enumerate(_word_cells(word)):
        filled[cell] = word["answer"][i]


def _best_fit(word, guesses, filled):
    """Best guess that fits the confirmed crossing letters (and the answer
    length). A guess contradicting a confirmed letter is discarded at
    once, however confident the model was. Returns "" when no guess fits:
    the persona does not know, so it skips the word rather than guessing
    against letters it already knows."""
    cells = _word_cells(word)
    for guess, _conf in guesses:
        if len(guess) != len(word["answer"]):
            continue
        if all(cell not in filled or filled[cell] == guess[i]
               for i, cell in enumerate(cells)):
            return guess
    return ""


def _score_attempts(attempts, word_by_id, limit):
    """Derive (solved set, gave_up) from the attempts list, using exactly
    the checker's logic: a correct guess resets the miss streak, a wrong
    one adds to it, and play must stop once the streak hits the limit.
    Deriving the score from the attempts (instead of tracking it
    separately) makes a mismatch with the checker impossible."""
    streak, solved = 0, set()
    for a in attempts:
        if streak >= limit:
            break
        if a["guess"] == word_by_id[a["word"]]["answer"]:
            solved.add(a["word"])
            streak = 0
        else:
            streak += 1
    return solved, streak >= limit


def _play_mock_crossing(ordered, cross, articles_by_title, expertise,
                        limit, min_clue_overlap):
    """Mock crossing-aware play: direct solves first (skipping the rest),
    then 1 pattern-completion pass, then the remaining words are
    attempted as misses until the streak limit. See _pattern_solvable for
    the oracle caveat on the pattern rule."""
    solved = set()
    attempts = []
    deferred = []
    for w in ordered:
        art = articles_by_title[w["source"]["title"]]
        if rule_solves(w, art, expertise, min_clue_overlap):
            attempts.append({"word": w["id"], "guess": w["answer"]})
            solved.add(w["id"])
        else:
            deferred.append(w)
    for _ in range(1):
        if not deferred:
            break
        newly = [w for w in deferred
                 if _pattern_solvable(w, cross, solved, articles_by_title,
                                      expertise)]
        if not newly:
            break
        for w in newly:
            attempts.append({"word": w["id"], "guess": w["answer"]})
            solved.add(w["id"])
        deferred = [w for w in deferred if w not in newly]
    streak = 0
    for w in deferred:
        if streak >= limit:
            break
        attempts.append({"word": w["id"], "guess": ""})
        streak += 1
    return attempts


def _play_live_crossing(ordered, word_by_id, cross, persona, expertise,
                        limit, knowledge):
    """Live crossing-aware play: one top-k call for the whole puzzle, then
    1 pattern re-prompt pass on the words still unsolved. A word
    whose guesses all contradict the confirmed crossing letters is
    skipped (no attempt) and retried in a later pass; a word attempted
    with a wrong guess costs a miss, as usual. Stops entirely once the
    miss streak hits the limit, so no attempt is ever recorded after
    giving up."""
    filled = {}
    solved = set()
    attempts = []
    streak = 0

    def attempt(w, guess):
        nonlocal streak
        attempts.append({"word": w["id"], "guess": guess})
        if guess == w["answer"]:
            solved.add(w["id"])
            streak = 0
            _fill_cells(w, filled)
            return True
        streak += 1
        return False

    topk = llm.play_puzzle_topk(persona, expertise, ordered, knowledge)
    if not any(topk.get(w["id"]) for w in ordered):
        # the top-k call failed outright: fall back to the single-guess
        # call for the first pass, and no pattern passes
        print(f"[player] {persona}: top-k returned no usable guesses; "
              f"falling back to single-guess", file=sys.stderr)
        single = llm.play_puzzle(persona, expertise, ordered, knowledge)
        for w in ordered:
            if streak >= limit:
                break
            g = re.sub(r"[^A-Z]", "",
                       (single.get(w["id"], "") or "").upper())
            attempt(w, g)
        return attempts
    deferred = []
    for w in ordered:
        if streak >= limit:
            deferred.append(w)
            continue
        g = _best_fit(w, topk.get(w["id"], []), filled)
        if not g:
            deferred.append(w)  # skip: no guess fits what is known
            continue
        if not attempt(w, g):
            deferred.append(w)
    for _ in range(1):
        if not deferred or streak >= limit:
            break
        items = [{"id": w["id"], "clue": w["clue"],
                  "pattern": _pattern_string(w, cross, solved, word_by_id)}
                 for w in deferred]
        topk2 = llm.play_puzzle_patterns(persona, expertise, items,
                                         knowledge)
        still = []
        for w in deferred:
            if streak >= limit:
                still.append(w)
                continue
            g = _best_fit(w, topk2.get(w["id"], []), filled)
            if not g:
                still.append(w)
                continue
            if not attempt(w, g):
                still.append(w)
        deferred = still
        if not deferred:
            break
    return attempts


def play_persona(word_list, articles_by_title, persona, expertise, limit,
                 params, mode):
    """Play one puzzle as one persona. Returns the play dict for the JSON.

    Attempt order is the true order the persona tried words in: its own
    topic's words first, then the rest. With the crossing upgrade it skips
    a word it cannot solve yet and returns to it after crossings are
    filled; without it, it attempts in order and a miss streak ends the
    game, as before. words_solved and gave_up are derived from the
    attempts list with the checker's own logic.
    """
    ordered = sorted(word_list,
                     key=lambda w: (0 if w["topic"] == expertise else 1,
                                    w["id"]))
    word_by_id = {w["id"]: w for w in word_list}
    crossing = bool(params.get("crossing", False))
    cross = _crossings(word_list) if crossing else {}
    attempts = []
    if mode == "live":
        # one LLM call for the whole puzzle, with this persona's knowledge
        knowledge = build_knowledge(articles_by_title, expertise)
        if crossing:
            attempts = _play_live_crossing(
                ordered, word_by_id, cross, persona, expertise, limit,
                knowledge)
        else:
            llm_guesses = llm.play_puzzle(persona, expertise, ordered,
                                          knowledge)
            guesses = {}
            for w in ordered:
                g = (llm_guesses.get(w["id"], "") or "").upper()
                g = re.sub(r"[^A-Z]", "", g)
                guesses[w["id"]] = g
            streak = 0
            for w in ordered:
                if streak >= limit:
                    break
                attempts.append({"word": w["id"], "guess": guesses[w["id"]]})
                if guesses[w["id"]] == w["answer"]:
                    streak = 0
                else:
                    streak += 1
    else:
        if crossing:
            attempts = _play_mock_crossing(
                ordered, cross, articles_by_title, expertise, limit,
                params["min_clue_overlap"])
        else:
            streak = 0
            for w in ordered:
                if streak >= limit:
                    break
                art = articles_by_title[w["source"]["title"]]
                g = w["answer"] if rule_solves(
                    w, art, expertise, params["min_clue_overlap"]) else ""
                attempts.append({"word": w["id"], "guess": g})
                if g == w["answer"]:
                    streak = 0
                else:
                    streak += 1
    solved, gave_up = _score_attempts(attempts, word_by_id, limit)
    return {
        "persona": persona,
        "attempts": attempts,
        "gave_up": gave_up,
        "words_solved": len(solved),
    }


def play_puzzle(puzzle, articles_by_title, params, mode):
    """Play the puzzle as all three personas. Returns the plays list."""
    plays = []
    for persona, expertise, limit in PERSONAS:
        plays.append(play_persona(puzzle["words"], articles_by_title,
                                  persona, expertise, limit, params, mode))
    return plays
