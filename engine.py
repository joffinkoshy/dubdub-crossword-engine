"""One-day pipeline: fetch news -> create puzzle -> play it -> verify it.

run_day() returns (puzzle, info). The puzzle is verified against
check_puzzle.check before it is returned; a puzzle that fails the checker
is never written out.
"""
import copy
import json
import sys
import os
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import check_puzzle
import creator
import mock_news
import news
import params as P
import player


SEEN_DATES_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                               "seen_dates.json")


def _load_seen(path=SEEN_DATES_PATH):
    """Dates the creator has already learned from (loop + final runs)."""
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return set(json.load(f))
    return set()


def _record_seen(dates, path=SEEN_DATES_PATH):
    seen = _load_seen(path) | {d.isoformat() for d in dates}
    with open(path, "w", encoding="utf-8") as f:
        json.dump(sorted(seen), f, indent=2, sort_keys=True)
    return seen


def _check_unseen(dates, path=SEEN_DATES_PATH):
    """The final run must use days the loop never saw. Enforced here so a
    re-used date is a loud error, not silent leakage: the creator tuned its
    dials on the loop days' solves, so testing it on those same days would
    measure memorised difficulty, not generalisation."""
    seen = _load_seen(path)
    overlap = sorted({d.isoformat() for d in dates} & seen)
    if overlap:
        raise ValueError(
            f"final run dates already seen in the loop: {overlap}. "
            f"Use fresh days the creator has not learned from.")


def run_day(news_date, parameters, puzzle_id, seed, mode,
            allow_mock_news=True, prefetched=None):
    """Build and play one day's puzzle. Returns (puzzle, info).

    prefetched: an optional {"articles": [...], "fetch_stats": {...},
    "news_source": "rss"|"mock"} dict for one day's news, fetched once by
    the caller (the A/B driver fetches each day once and reuses the same
    articles for every condition, so conditions differ only in the code
    under test, not in what the news feed returned that minute)."""
    info = {"date": news_date.isoformat(), "puzzle_id": puzzle_id,
            "mode": mode}
    if prefetched is not None:
        articles = prefetched["articles"]
        fetch_stats = prefetched["fetch_stats"]
        news_source = prefetched["news_source"]
        if not articles:
            raise ValueError("prefetched articles empty for this date")
    else:
        try:
            articles, fetch_stats = news.fetch_day(news_date)
            news_source = "rss"
            if not articles:
                raise ValueError("RSS returned no articles for this date")
        except Exception as e:
            if not allow_mock_news:
                raise
            info["fetch_error"] = f"{type(e).__name__}: {e}"
            articles = mock_news.mock_articles_for(news_date)
            fetch_stats = {"queries": 0, "items": 0, "kept": len(articles),
                           "bodies_fetched": 0, "bodies_failed": 0}
            news_source = "mock"
    info["fetch_stats"] = fetch_stats
    info["news_source"] = news_source

    candidates = news.extract_candidates(articles)
    info["candidates"] = {t: len(v) for t, v in candidates.items()}
    puzzle, build_info = creator.create_puzzle(
        articles, candidates, parameters, puzzle_id, news_date, seed, mode)
    puzzle["news_source"] = news_source
    info.update(build_info)

    articles_by_title = {a.title: a for a in articles}
    puzzle["plays"] = player.play_puzzle(puzzle, articles_by_title,
                                         parameters, mode)
    info["solves"] = {p["persona"]: p["words_solved"]
                      for p in puzzle["plays"]}
    info["gave_up"] = {p["persona"]: p["gave_up"] for p in puzzle["plays"]}

    errs = check_puzzle.check(puzzle)
    if errs:
        raise ValueError(f"checker failed for {news_date}: {errs}")
    info["checker"] = "PASS"
    return puzzle, info


def run_loop(start_date, days, mode, out_dir, quickwins=False,
             crossing=False, articles_by_date=None):
    """5-round self-improvement loop. Returns (log, best_params).

    quickwins / crossing are the A/B feature flags (see params.py); the
    loop starts from fresh parameters with those flags set, and the flags
    ride along in the params dict through every round. articles_by_date
    is an optional {date: prefetched dict} (see run_day) so the A/B driver
    can give every condition the same news for the same day.

    Keep-best: the learned parameters are the ones that played the best
    round (most personas in the 5-6 target, then closest average to 5.5),
    not the settings the controller extrapolated after the last round —
    see P.score_round. The last round's parameters are recorded in the
    log for transparency but are not used.
    """
    os.makedirs(out_dir, exist_ok=True)
    parameters = P.fresh(quickwins=quickwins, crossing=crossing)
    log = []
    best_score = None
    best_round = None
    best_params = None
    cur = start_date
    for rnd in range(1, days + 1):
        seed = int(cur.strftime("%Y%m%d"))
        prefetched = (articles_by_date.get(cur) if articles_by_date
                      else None)
        puzzle, info = run_day(cur, parameters, f"loop-{rnd}", seed, mode,
                               prefetched=prefetched)
        solves = info["solves"]
        score = P.score_round(solves)
        if best_score is None or score > best_score:
            best_score, best_round = score, rnd
            # the parameters that actually played this round
            best_params = copy.deepcopy(parameters)
        new_params, changes = P.adjust_params(parameters, solves)
        entry = {
            "round": rnd,
            "news_date": cur.isoformat(),
            "solves": solves,
            "in_target": score[0],
            "params_before": parameters,
            "params_after": new_params,
            "changes": changes,
            "checker": info["checker"],
            "topics": info["topics"],
            "headline_answers": info["headline_answers"],
            "body_answers": info["body_answers"],
            "placement_fallback": info.get("placement_fallback", False),
            "news_source": info["news_source"],
            "candidates": info["candidates"],
        }
        log.append(entry)
        with open(os.path.join(out_dir, f"loop-{rnd}.json"), "w",
                  encoding="utf-8") as f:
            json.dump(puzzle, f, indent=2, sort_keys=True, ensure_ascii=False)
        print(f"round {rnd} {cur}: solves={solves} "
              f"params {parameters['headline_share']}/"
              f"{parameters['clue_directness']} -> "
              f"{new_params['headline_share']}/"
              f"{new_params['clue_directness']}")
        for c in changes:
            print(f"    - {c}")
        parameters = new_params
        cur = cur.fromordinal(cur.toordinal() + 1)
    print(f"best round: {best_round} ({best_score[0]}/3 personas in "
          f"target) — its parameters are the learned ones")
    P.save_learned(best_params)
    _record_seen([start_date.fromordinal(start_date.toordinal() + i)
                  for i in range(days)])
    with open(os.path.join(out_dir, "improvement_log.json"), "w",
              encoding="utf-8") as f:
        json.dump({"best_round": best_round, "best_params": best_params,
                   "best_in_target": best_score[0],
                   "last_params": parameters, "rounds": log}, f, indent=2,
                  sort_keys=True)
    with open(os.path.join(out_dir, "improvement_log.md"), "w",
              encoding="utf-8") as f:
        f.write("# Improvement log\n\n")
        f.write("One entry per round: what each persona solved and exactly "
                "what the creator changed and why.\n\n")
        for e in log:
            f.write(f"## Round {e['round']} — {e['news_date']}\n\n")
            f.write("Solves: " + ", ".join(
                f"{p} {s}/8" for p, s in e["solves"].items()) + "\n\n")
            f.write(f"Topics: {e['topics']}; answers from headlines: "
                    f"{e['headline_answers']}, from story bodies: "
                    f"{e['body_answers']}; news: {e['news_source']}; "
                    f"checker: {e['checker']}\n\n")
            f.write("Changes:\n\n")
            for c in e["changes"]:
                f.write(f"- {c}\n")
            f.write("\n")
        f.write(f"## Best round: {best_round} — its parameters are the "
                f"learned ones\n\n"
                f"Round {best_round} had {best_score[0]}/3 personas in the "
                f"5-6 target (the most of any round); on ties, the round "
                f"whose average was closest to 5.5. The final run uses "
                f"these parameters — the settings that actually produced "
                f"the best round — not the settings the controller "
                f"extrapolated after the last round.\n\n")
        f.write(f"## Learned parameters (saved to learned_params.json)\n\n"
                f"```json\n{json.dumps(best_params, indent=2)}\n```\n")
        f.write(f"\nLast round's parameters (for reference, not used): "
                f"`{json.dumps(parameters, sort_keys=True)}`\n")
    return log, best_params


def run_final(dates, mode, out_dir, quickwins=False, crossing=False):
    """Final run: the improved creator on 3 unseen days. No tuning here.

    Uses the learned parameters (which carry the flags of the loop that
    produced them); the quickwins/crossing arguments only override those
    flags when set, e.g. to run the final with the upgrades on top of
    parameters learned without them. Mock news is refused here: if the
    RSS fetch fails, the run must fail loudly instead of building the
    submitted puzzles from clearly-labelled fake data."""
    _check_unseen(dates)
    os.makedirs(out_dir, exist_ok=True)
    learned = P.load_learned()
    parameters = learned if learned else P.fresh(quickwins=quickwins,
                                                 crossing=crossing)
    if quickwins:
        parameters["quickwins"] = True
        # keep the upgrade coherent: the quick-wins mix applies too,
        # unless the loop already moved the mix somewhere else
        if parameters.get("topic_mix") == {"sports": 3, "entertainment": 3,
                                           "current_affairs": 2}:
            parameters["topic_mix"] = dict(P.QUICKWINS_MIX)
    if crossing:
        parameters["crossing"] = True
    print(f"final run with params: {parameters}")
    results = []
    for i, d in enumerate(dates, start=1):
        seed = int(d.strftime("%Y%m%d"))
        puzzle, info = run_day(d, parameters, f"final-{i}", seed, mode,
                               allow_mock_news=False)
        path = os.path.join(out_dir, f"final-{i}.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(puzzle, f, indent=2, sort_keys=True, ensure_ascii=False)
        print(f"final-{i} {d}: solves={info['solves']} checker="
              f"{info['checker']} -> {path}")
        results.append((path, info))
    _record_seen(dates)
    return results, parameters
