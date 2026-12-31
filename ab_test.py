"""A/B test for the two 31 Dec 2026 upgrades (mock mode).

Four conditions, same 5 days (27-31 Dec 2026), same news: each day's
articles are fetched ONCE here and handed to every condition, so the
conditions differ only in the code under test, not in what the news feed
returned that minute.

  baseline   — original engine (both flags off)
  quickwins  — creator upgrade only (mix {3,2,3}, anchored clues, masked
               inflections)
  crossing   — player upgrade only (crossing-aware mock player)
  both       — both upgrades

Each condition runs the 5-round self-improvement loop into its own
out-dir (runs/ab-baseline, runs/ab-quickwins, runs/ab-crossing,
runs/ab-both) and every puzzle is verified against check_puzzle.py.
Results (table + per-condition final params) go to runs/ab-results.md
and runs/ab-results.json. Nothing here touches live mode (no key in the
VM), the Mac, email, or the submission.

Usage: python3 ab_test.py
"""
import json
import os
import shutil
import sys
from datetime import date, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import check_puzzle
import engine
import mock_news
import news
import params as P

HERE = os.path.dirname(os.path.abspath(__file__))
START = date(2026, 12, 27)
DAYS = 5

CONDITIONS = [
    ("baseline", False, False),
    ("quickwins", True, False),
    ("crossing", False, True),
    ("both", True, True),
]


def fetch_all():
    """Fetch each day's news once. Returns {date: prefetched dict}."""
    by_date = {}
    cur = START
    for _ in range(DAYS):
        try:
            articles, stats = news.fetch_day(cur)
            source = "rss"
            if not articles:
                raise ValueError("RSS returned no articles")
        except Exception as e:
            print(f"  {cur}: RSS failed ({type(e).__name__}: {e}); "
                  f"using labelled mock news")
            articles = mock_news.mock_articles_for(cur)
            stats = {"queries": 0, "items": 0, "kept": len(articles),
                     "bodies_fetched": 0, "bodies_failed": 0}
            source = "mock"
        print(f"  {cur}: {len(articles)} articles kept, "
              f"source={source}, items={stats['items']}")
        by_date[cur] = {"articles": articles, "fetch_stats": stats,
                        "news_source": source}
        cur = cur.fromordinal(cur.toordinal() + 1)
    return by_date


def verify(out_dir, days=DAYS):
    """Verify every loop puzzle in out_dir with the checker."""
    bad = []
    for rnd in range(1, days + 1):
        path = os.path.join(out_dir, f"loop-{rnd}.json")
        with open(path, encoding="utf-8") as f:
            errs = check_puzzle.check(json.load(f))
        if errs:
            bad.append((path, errs))
    return bad


def summarise(log):
    """Per-condition summary from a loop log."""
    solves = [e["solves"] for e in log]
    per = {"sports_fan": [], "entertainment_fan": [],
           "current_affairs_fan": []}
    for s in solves:
        for p in per:
            per[p].append(s[p])
    avg = {p: round(sum(v) / len(v), 2) for p, v in per.items()}
    overall = round(sum(sum(v) for v in per.values()) /
                    (len(per) * len(solves)), 2)
    in_target = sum(1 for s in solves for v in s.values()
                    if 5 <= v <= 6)
    return {"rounds": solves, "per_persona_avg": avg,
            "overall_avg": overall, "in_target": in_target,
            "final_params": log[-1]["params_after"]}


def main():
    learned_path = os.path.join(HERE, "learned_params.json")
    if os.path.exists(learned_path):
        bak = learned_path + ".pre-ab"
        shutil.copy(learned_path, bak)
        print(f"backed up learned_params.json -> {bak}")

    print("fetching 27-31 Dec 2026 news once (shared by all conditions):")
    by_date = fetch_all()

    results = {}
    for name, qw, cr in CONDITIONS:
        out_dir = os.path.join(HERE, "runs", f"ab-{name}")
        print(f"\n=== {name} (quickwins={qw}, crossing={cr}) -> {out_dir} ===")
        log, _final = engine.run_loop(
            START, DAYS, "mock", out_dir, quickwins=qw, crossing=cr,
            articles_by_date=by_date)
        bad = verify(out_dir)
        if bad:
            print(f"  CHECKER FAILURES: {bad}")
        else:
            print(f"  all {DAYS} puzzles PASS check_puzzle.py")
        results[name] = summarise(log)
        results[name]["checker_failures"] = [b[0] for b in bad]
        print(f"  per-persona avg: {results[name]['per_persona_avg']}, "
              f"overall {results[name]['overall_avg']}, "
              f"in target {results[name]['in_target']}/15")

    base = results["baseline"]["overall_avg"]
    print("\n=== A/B results (overall avg solves /8, 5 rounds x 3 personas) ===")
    for name in ("baseline", "quickwins", "crossing", "both"):
        r = results[name]
        print(f"  {name:10s} {r['overall_avg']:.2f} "
              f"(sports {r['per_persona_avg']['sports_fan']:.2f}, "
              f"ent {r['per_persona_avg']['entertainment_fan']:.2f}, "
              f"CA {r['per_persona_avg']['current_affairs_fan']:.2f}) "
              f"in-target {r['in_target']}/15 "
              f"delta vs baseline {r['overall_avg'] - base:+.2f}")

    with open(os.path.join(HERE, "runs", "ab-results.json"), "w",
              encoding="utf-8") as f:
        json.dump(results, f, indent=2, sort_keys=True)
    with open(os.path.join(HERE, "runs", "ab-results.md"), "w",
              encoding="utf-8") as f:
        f.write("# A/B results — mock mode, 5-round loop, 27-31 Dec 2026\n\n")
        f.write("Same news for every condition (each day fetched once and "
                "shared). Averages are solves out of 8 per persona, over "
                "5 rounds. In-target = persona-rounds with 5-6 solves "
                "(of 15).\n\n")
        f.write("| Condition | Sports | Entert. | Curr. aff. | Overall | "
                "In target | Delta vs baseline |\n")
        f.write("|---|---:|---:|---:|---:|---:|---:|\n")
        for name in ("baseline", "quickwins", "crossing", "both"):
            r = results[name]
            p = r["per_persona_avg"]
            f.write(f"| {name} | {p['sports_fan']:.2f} | "
                    f"{p['entertainment_fan']:.2f} | "
                    f"{p['current_affairs_fan']:.2f} | "
                    f"{r['overall_avg']:.2f} | {r['in_target']}/15 | "
                    f"{r['overall_avg'] - base:+.2f} |\n")
        f.write("\n## Per-round solves\n\n")
        for name in ("baseline", "quickwins", "crossing", "both"):
            r = results[name]
            f.write(f"### {name}\n\n")
            for i, s in enumerate(r["rounds"], start=1):
                f.write(f"- Round {i}: sports {s['sports_fan']}, "
                        f"entertainment {s['entertainment_fan']}, "
                        f"current affairs {s['current_affairs_fan']}\n")
            f.write(f"\nFinal params: "
                    f"`{json.dumps(r['final_params'], sort_keys=True)}`\n\n")
        f.write("Checker failures: " +
                (", ".join(b for r in results.values()
                           for b in r["checker_failures"]) or "none") +
                "\n")
    print("\nwrote runs/ab-results.json and runs/ab-results.md")


if __name__ == "__main__":
    main()
