"""Creator parameters the self-improvement loop tunes.

- headline_share: fraction of word slots whose answer is taken from the
  headline (knowable by every persona) vs from the story body only
  (knowable only by that topic's expert reader). Higher = easier.
- clue_directness: fraction of a clue's words copied from the headline vs
  paraphrased from the story. Higher = easier for headline-only readers.
- min_clue_overlap: how many of the clue's content words must appear in
  what a persona read before it can link the clue to the story.
- topic_mix: how many of the 8 words come from each topic.

The loop starts deliberately a touch hard (headline_share 0.35) so the first
rounds teach it something, then adapts from the measured solves.
"""
import json
import os

DEFAULT_PARAMS = {
    "headline_share": 0.35,
    "clue_directness": 0.6,
    "min_clue_overlap": 2,
    "topic_mix": {"sports": 3, "entertainment": 3, "current_affairs": 2},
    # Feature flags for the A/B upgrades (31 Dec 2026). Both default off,
    # so the baseline is exactly the original engine.
    # quickwins: rebalanced topic mix {3, 2, 3} + anchored clues + masked
    #   inflections (creator side).
    # crossing: crossing-aware player — top-k guesses, pattern re-prompts,
    #   skip-and-return (player side).
    "quickwins": False,
    "crossing": False,
}

# Topic mix when the quick-wins upgrade is on: the current-affairs fan
# gets 3 expert words instead of 2 (it had the fewest), entertainment
# drops to 2. Sports stays at 3.
QUICKWINS_MIX = {"sports": 3, "entertainment": 2, "current_affairs": 3}

TARGET_LOW = 5
TARGET_HIGH = 6
TARGET_MID = 5.5

LEARNED_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                            "learned_params.json")


def load_learned():
    if os.path.exists(LEARNED_PATH):
        with open(LEARNED_PATH, encoding="utf-8") as f:
            return json.load(f)
    return None


def save_learned(params):
    with open(LEARNED_PATH, "w", encoding="utf-8") as f:
        json.dump(params, f, indent=2, sort_keys=True)
    return LEARNED_PATH


def fresh(quickwins=False, crossing=False):
    p = json.loads(json.dumps(DEFAULT_PARAMS))
    p["quickwins"] = bool(quickwins)
    p["crossing"] = bool(crossing)
    if quickwins:
        p["topic_mix"] = dict(QUICKWINS_MIX)
    return p


def score_round(solves):
    """Score one round's solves: how close it came to the 5-6 target band.

    Primary: how many personas solved 5-6 (in target). Tie-break: how
    close the average is to the band midpoint (5.5). Returns a tuple
    that compares better-is-greater: (in_target, -abs(avg - 5.5)).

    The loop used to end on whatever the last round's adjustment
    produced — untested settings extrapolated after the final round.
    On noisy news days that oscillates (a too-easy round hardens the
    dials, the next round collapses), so the final run now uses the
    parameters of the best round actually played, not the last guess.
    """
    in_target = sum(1 for s in solves.values()
                    if TARGET_LOW <= s <= TARGET_HIGH)
    avg = sum(solves.values()) / len(solves)
    return (in_target, -abs(avg - TARGET_MID))


def adjust_params(params, solves):
    """Update the creator's parameters from one round's measured solves.

    solves: {persona: words_solved}. Target is 5-6 per persona.
    One direction per round, driven by the average: a proportional step on
    headline_share (and half that on clue_directness) toward the target,
    plus a topic-mix shift when the spread is wide (one persona under 5
    while another is over 6). Returns (new_params, changes).
    """
    import copy
    new = copy.deepcopy(params)
    changes = []
    low_persona = min(solves, key=lambda p: solves[p])
    high_persona = max(solves, key=lambda p: solves[p])
    low, high = solves[low_persona], solves[high_persona]
    avg = sum(solves.values()) / len(solves)
    # proportional step, applied only when the average is outside the
    # 5-6 band: inside the band the settings are already in range and
    # chasing the midpoint would just chase day-to-day news variance.
    if avg > TARGET_HIGH:
        dh = round(max(-0.10, -0.10 * (avg - TARGET_MID)), 2)
    elif avg < TARGET_LOW:
        dh = round(min(0.10, 0.10 * (TARGET_MID - avg)), 2)
    else:
        dh = 0.0
    if abs(dh) >= 0.02:
        old_h, old_d = new["headline_share"], new["clue_directness"]
        new["headline_share"] = round(
            max(0.1, min(0.9, old_h + dh)), 2)
        new["clue_directness"] = round(
            max(0.3, min(1.0, old_d + dh / 2)), 2)
        direction = "easier" if dh > 0 else "harder"
        changes.append(
            f"Average solves {avg:.1f}/8 (target 5-6, {direction} overall; "
            f"low {low_persona} {low}, high {high_persona} {high}): "
            f"headline_share {old_h} -> {new['headline_share']} and clue "
            f"directness {old_d} -> {new['clue_directness']}.")
    if low < TARGET_LOW and high > TARGET_HIGH:
        # spread: rebalance the topic mix toward the struggling persona
        low_topic = {"sports_fan": "sports",
                     "entertainment_fan": "entertainment",
                     "current_affairs_fan": "current_affairs"}[low_persona]
        high_topic = {"sports_fan": "sports",
                      "entertainment_fan": "entertainment",
                      "current_affairs_fan": "current_affairs"}[high_persona]
        mix = new["topic_mix"]
        if low_topic != high_topic and mix.get(high_topic, 0) > 1 \
                and mix.get(low_topic, 0) < 5:
            mix[high_topic] -= 1
            mix[low_topic] += 1
            changes.append(
                f"Spread too wide ({low_persona} {low} vs {high_persona} "
                f"{high}): moved one word slot from {high_topic} to "
                f"{low_topic} (mix now {mix}).")
    if not changes:
        changes.append(
            f"All personas solved {low}-{high} (target 5-6), average "
            f"{avg:.1f}: no parameter change; the current settings are "
            f"already in range.")
    return new, changes
