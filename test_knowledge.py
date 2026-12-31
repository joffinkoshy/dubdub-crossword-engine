"""Regression tests for the live-mode knowledge bug and the final-days guard.

No network, no API key: everything here is constructed in memory.

Bug (found 31 Dec 2026): in live mode the player's knowledge string was
built in fetch order (sports, entertainment, current affairs) and then cut
to 4000 chars in llm.play_puzzle. The current-affairs fan's own reading
came last, so it was cut off and the fan solved 0/8 in the live run on
30 Dec news while sports solved 5 and entertainment 4. Fix: expert
articles first (player.build_knowledge) and a 12000-char budget.
"""
import os
import sys
import tempfile
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import engine
import player


class FakeArticle:
    def __init__(self, topic, marker):
        self.topic = topic
        self.title = f"{marker} headline about the day"
        self.description = (f"{marker} story " + "detail " * 40).strip()
        self.body = ""

    def text(self):
        return " ".join(p for p in
                        (self.title, self.description, self.body) if p)


def make_day():
    """61 articles in fetch order: 17 sports, 20 entertainment, 24 CA."""
    arts = {}
    for i in range(17):
        a = FakeArticle("sports", f"SPORT{i:02d}")
        arts[a.title] = a
    for i in range(20):
        a = FakeArticle("entertainment", f"ENT{i:02d}")
        arts[a.title] = a
    for i in range(24):
        a = FakeArticle("current_affairs", f"CA{i:02d}")
        arts[a.title] = a
    return arts


def test_expert_first():
    arts = make_day()
    know = player.build_knowledge(arts, "current_affairs")
    # the CA fan's own articles come first, not last
    assert know.startswith("CA00"), "expert articles must come first"
    # every CA article survives inside the LLM's 12000-char budget
    within_budget = know[:12000]
    missing = [f"CA{i:02d}" for i in range(24)
               if f"CA{i:02d}" not in within_budget]
    assert not missing, f"CA articles cut off by the cap: {missing}"
    print(f"expert-first OK: knowledge {len(know)} chars, "
          f"all 24 CA articles inside the 12000 budget")


def test_old_order_would_truncate():
    arts = make_day()
    old = " ".join(
        (a.title + ". " + a.description + " " + a.body)
        if a.topic == "current_affairs" else a.title
        for a in arts.values())
    cut = old[:4000]
    missing = [f"CA{i:02d}" for i in range(24) if f"CA{i:02d}" not in cut]
    assert missing, "old order+cap should have cut CA content (bug repro)"
    print(f"bug repro OK: old order+4000 cap dropped {len(missing)}/24 "
          f"CA articles")


def test_seen_dates_guard():
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "seen.json")
        engine._record_seen([date(2026, 12, 27), date(2026, 12, 28)],
                            path=path)
        try:
            engine._check_unseen([date(2026, 12, 28)], path=path)
        except ValueError as e:
            assert "already seen" in str(e)
        else:
            raise AssertionError("re-used date must raise")
        engine._check_unseen([date(2027, 1, 1)], path=path)  # fresh: OK
    print("seen-dates guard OK: re-used date raises, fresh date passes")


if __name__ == "__main__":
    test_expert_first()
    test_old_order_would_truncate()
    test_seen_dates_guard()
    print("ALL TESTS PASSED")
