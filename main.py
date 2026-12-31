"""CLI for the dubdub crossword engine.

  python3 main.py one   --date 2026-12-30 [--mode mock|live]
  python3 main.py loop  --start 2026-12-27 --days 5 [--mode mock|live]
  python3 main.py final --dates 2026-12-24,2026-12-25,2026-12-26 [--mode mock|live]

Modes: mock = deterministic template clues + rule-based player (no key
needed). live = Groq (openai/gpt-oss-120b), Mistral
(mistral-medium-latest) or Gemini (gemini-3.5-flash-lite) for clues and
persona reasoning, picked by LLM_PROVIDER or whichever key is set
(GROQ_API_KEY / MISTRAL_API_KEY / GEMINI_API_KEY). News is real Google
News RSS in both modes; only the reasoning changes.
"""
import argparse
import json
import os
import sys
from datetime import date, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import check_puzzle
import engine
import llm
import params as P


def parse_date(s):
    return date.fromisoformat(s)


def main():
    ap = argparse.ArgumentParser(description="dubdub crossword engine")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p_one = sub.add_parser("one", help="build + play one day's puzzle")
    p_one.add_argument("--date", required=True, help="YYYY-MM-DD")
    p_one.add_argument("--mode", default="mock", choices=["mock", "live"])
    p_one.add_argument("--out", default=None)
    p_one.add_argument("--quickwins", action="store_true",
                       help="quick-wins upgrade: mix {3,2,3}, anchored "
                            "clues, masked inflections")
    p_one.add_argument("--crossing", action="store_true",
                       help="crossing-aware player: top-k guesses, "
                            "pattern re-prompts, skip-and-return")
    p_loop = sub.add_parser("loop", help="5-round self-improvement loop")
    p_loop.add_argument("--start", required=True, help="YYYY-MM-DD")
    p_loop.add_argument("--days", type=int, default=5)
    p_loop.add_argument("--mode", default="mock", choices=["mock", "live"])
    p_loop.add_argument("--out-dir", default="runs/loop")
    p_loop.add_argument("--quickwins", action="store_true")
    p_loop.add_argument("--crossing", action="store_true")
    p_fin = sub.add_parser("final", help="final run on 3 unseen days")
    p_fin.add_argument("--dates", required=True,
                       help="YYYY-MM-DD,YYYY-MM-DD,YYYY-MM-DD")
    p_fin.add_argument("--mode", default="mock", choices=["mock", "live"])
    p_fin.add_argument("--out-dir", default="final")
    p_fin.add_argument("--quickwins", action="store_true")
    p_fin.add_argument("--crossing", action="store_true")
    p_fin.add_argument("--fresh", action="store_true",
                       help="ignore learned_params.json; run the untuned "
                            "creator (baseline for the improvement "
                            "comparison)")
    p_cmp = sub.add_parser("compare", help="compare two final runs "
                           "(learned vs fresh baseline)")
    p_cmp.add_argument("--real", required=True,
                       help="out-dir of the learned-params final run")
    p_cmp.add_argument("--baseline", required=True,
                       help="out-dir of the fresh-params final run")
    p_cmp.add_argument("--out", default=None,
                       help="where to write the comparison (default: "
                            "<real>/comparison.md)")
    args = ap.parse_args()

    if args.cmd in ("one", "loop", "final"):
        if args.mode == "live" and not llm.llm_available():
            print("live mode needs GROQ_API_KEY in the environment; "
                  "falling back to mock mode.")
            args.mode = "mock"
        print(f"mode: {args.mode} "
              f"({llm.provider_name() if args.mode == 'live' else 'rule/template fallback'})")

    if args.cmd == "one":
        d = parse_date(args.date)
        puzzle, info = engine.run_day(
            d, P.fresh(quickwins=args.quickwins, crossing=args.crossing),
            "one-day", 12345, args.mode)
        print(json.dumps(info, indent=2, sort_keys=True))
        if args.out:
            with open(args.out, "w", encoding="utf-8") as f:
                json.dump(puzzle, f, indent=2, sort_keys=True,
                          ensure_ascii=False)
            print(f"wrote {args.out}")

    elif args.cmd == "loop":
        start = parse_date(args.start)
        log, final_params = engine.run_loop(
            start, args.days, args.mode, args.out_dir,
            quickwins=args.quickwins, crossing=args.crossing)
        print(f"\nloop done. learned params (best round's) saved to learned_params.json:")
        print(json.dumps(final_params, indent=2))

    elif args.cmd == "final":
        dates = [parse_date(s) for s in args.dates.split(",")]
        if len(dates) != 3:
            ap.error("--dates needs exactly 3 dates")
        results, parameters = engine.run_final(
            dates, args.mode, args.out_dir, quickwins=args.quickwins,
            crossing=args.crossing, fresh=args.fresh)
        print("\nverifying with the standalone checker:")
        import subprocess
        files = [p for p, _ in results]
        r = subprocess.run([sys.executable, "check_puzzle.py"] + files,
                           capture_output=True, text=True)
        print(r.stdout, end="")
        if r.stderr:
            print(r.stderr, end="")
        print("all final puzzles PASS" if r.returncode == 0
              else "CHECKER FAILED - do not submit")

    elif args.cmd == "compare":
        out = args.out or os.path.join(args.real, "comparison.md")
        engine.compare_final_runs(args.real, args.baseline, out)


if __name__ == "__main__":
    main()
