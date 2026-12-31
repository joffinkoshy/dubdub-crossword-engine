"""LLM access (Groq, Mistral or Gemini). Keys ONLY from environment
variables (GROQ_API_KEY / MISTRAL_API_KEY / GEMINI_API_KEY). Never logged,
never stored, never pasted anywhere.

Provider: LLM_PROVIDER env ("groq", "mistral" or "gemini"); otherwise
Groq when its key is set, else Mistral, else Gemini. All three APIs are
OpenAI-compatible chat completions, so one code path serves all three
(Gemini's OpenAI-compatible endpoint is
generativelanguage.googleapis.com/v1beta/openai/chat/completions).

Why three providers: Groq's free tier (Dec 2026) is 10 req/min, 100/day,
8,000 tokens/min — a 5-round loop used to need ~85 calls and ~3,000 tokens
per player call, so it 429s constantly; after the call-volume cut (clues
batched 8->1 per puzzle, 1 pattern pass instead of 2) a loop needs ~35
calls. Mistral's Free mode has no API usage at all (HTTP 402). Gemini's free tier (Google AI Studio, no card) gives
Flash-Lite ~1,000 requests/day, which fits the loop. The 2.5 models are
retired for new users; the engine uses gemini-3.5-flash-lite (primary)
and gemini-3.8-flash (fallback). There is no gemini-3.5-flash — the 3.5
generation only has Flash-Lite, so the original fallback would have
404'd; fixed after reading the docs 31 Dec. When no key is set,
llm_available() is False and the engine uses the deterministic
rule/template fallback, honestly labelled mock mode.
"""
import json
import os
import re
import sys
import time

import requests

GROQ_ENDPOINT = "https://api.groq.com/openai/v1/chat/completions"
GROQ_PRIMARY_MODEL = "openai/gpt-oss-120b"
GROQ_FALLBACK_MODEL = "openai/gpt-oss-20b"
MISTRAL_ENDPOINT = "https://api.mistral.ai/v1/chat/completions"
MISTRAL_PRIMARY_MODEL = "mistral-medium-latest"
MISTRAL_FALLBACK_MODEL = "mistral-small-latest"
GEMINI_ENDPOINT = ("https://generativelanguage.googleapis.com"
                   "/v1beta/openai/chat/completions")
GEMINI_PRIMARY_MODEL = "gemini-3.5-flash-lite"
GEMINI_FALLBACK_MODEL = "gemini-3.8-flash"
HEADERS = {"User-Agent": "dubdub-crossword-engine/1.0"}

# Backwards-compatible aliases (nothing outside llm.py uses them, but
# keep the old names valid).
ENDPOINT = GROQ_ENDPOINT
PRIMARY_MODEL = GROQ_PRIMARY_MODEL
FALLBACK_MODEL = GROQ_FALLBACK_MODEL


def _provider():
    """groq | mistral | gemini | None, from LLM_PROVIDER or whichever
    key is set."""
    want = os.environ.get("LLM_PROVIDER", "").strip().lower()
    if want in ("groq", "mistral", "gemini"):
        return want
    if os.environ.get("GROQ_API_KEY"):
        return "groq"
    if os.environ.get("MISTRAL_API_KEY"):
        return "mistral"
    if os.environ.get("GEMINI_API_KEY"):
        return "gemini"
    return None


def _provider_config(provider):
    """(endpoint, key env var, [models]) for a provider."""
    if provider == "mistral":
        return (MISTRAL_ENDPOINT, "MISTRAL_API_KEY",
                [os.environ.get("MISTRAL_MODEL",
                                MISTRAL_PRIMARY_MODEL),
                 MISTRAL_FALLBACK_MODEL])
    if provider == "gemini":
        return (GEMINI_ENDPOINT, "GEMINI_API_KEY",
                [os.environ.get("GEMINI_MODEL",
                                GEMINI_PRIMARY_MODEL),
                 GEMINI_FALLBACK_MODEL])
    return (GROQ_ENDPOINT, "GROQ_API_KEY",
            [os.environ.get("GROQ_MODEL", GROQ_PRIMARY_MODEL),
             GROQ_FALLBACK_MODEL])


def llm_available():
    return _provider() is not None


def provider_name():
    """'Groq (model)' / 'Mistral (model)' / 'Gemini (model)' / None,
    for display."""
    provider = _provider()
    if not provider:
        return None
    _endpoint, _key_env, models = _provider_config(provider)
    return f"{provider.capitalize()} ({models[0]})"


def chat(messages, temperature=0.7, timeout=45):
    """One chat completion. Returns the assistant text, or None on failure.

    Retries with backoff on HTTP 429 (rate limit) and 503 (service
    temporarily unavailable — a transient Google-side blip, not a quota
    error; two hit the Gemini loop on 31 Dec, one call each in rounds
    1–2, both models refusing the same call at the same moment, and the
    fallback chain absorbed them). Mistral's free tier
    allows ~1 request/second, so Mistral calls are paced 1.1s apart;
    Groq's free tier is 10 req/min and 100/day, so bursts 429 fast and
    the retry waits 5s then 20s before falling back to the smaller model.
    A refused call used to vanish silently as an empty guess, which made
    a rate limit look like a player that could not solve anything (live
    loop 31 Dec 2026: rounds of 0/0/0 with every attempt ""). Failures
    are logged to stderr (provider + model + status) so a run's log shows
    whether the model or the API was the problem. Keys are read from the
    environment at call time and never written anywhere.
    """
    provider = _provider()
    if not provider:
        return None
    endpoint, key_env, models = _provider_config(provider)
    key = os.environ.get(key_env)
    if not key:
        return None
    if provider == "mistral":
        # free-tier pace: ~1 request/second per model
        time.sleep(1.1)
    headers = dict(HEADERS)
    headers["Authorization"] = "Bearer " + key
    headers["Content-Type"] = "application/json"
    for model in models:
        for attempt in range(3):
            try:
                r = requests.post(
                    endpoint,
                    headers=headers,
                    json={"model": model, "messages": messages,
                          "temperature": temperature},
                    timeout=timeout,
                )
            except Exception as e:
                print(f"[llm] {provider} {model} request failed: {e}",
                      file=sys.stderr)
                break
            if r.status_code == 200:
                try:
                    data = r.json()
                    text = data["choices"][0]["message"]["content"]
                    return text.strip() if text else None
                except Exception as e:
                    print(f"[llm] {provider} {model} bad response: {e}",
                          file=sys.stderr)
                    break
            if r.status_code in (429, 503) and attempt < 2:
                wait = (5, 20)[attempt]
                why = ("rate-limited (429)" if r.status_code == 429
                       else "unavailable (503)")
                print(f"[llm] {provider} {model} {why}, "
                      f"retrying in {wait}s", file=sys.stderr)
                time.sleep(wait)
                continue
            print(f"[llm] {provider} {model} HTTP {r.status_code}",
                  file=sys.stderr)
            break
    return None


def _clue_style(directness, anchor=False):
    """The style line shared by the single- and batched-clue prompts."""
    style = ("Stay close to the headline wording; the solver should be able "
             "to connect the clue to the story quickly."
             if directness >= 0.6 else
             "Paraphrase the story in your own words; do not reuse the "
             "headline's phrasing. The solver must know the story, not just "
             "the headline.")
    if anchor:
        style += (" Anchor the clue on one specific fact from the story — "
                  "a name, a number, or a date — not a definition of the "
                  "answer.")
    return style


def make_clue(answer, headline, article_text, directness, anchor=False):
    """Ask the LLM for a crossword clue for `answer` from this news.

    directness 0..1: high = clue stays close to the headline wording,
    low = paraphrase so the solver must know the story, not just the headline.
    anchor=True (quick-wins upgrade): the clue must anchor on one specific
    fact from the story — a name, a number, or a date — not a generic
    definition, so it fits one answer instead of several synonyms.
    Returns a clue string, or None (caller falls back to templates).
    """
    style = _clue_style(directness, anchor)
    prompt = (
        f"Write one short crossword clue (under 10 words) for the answer "
        f"'{answer}'.\nHeadline: {headline}\nStory: {article_text[:600]}\n"
        f"{style}\nRules: the clue must NOT contain the answer or any word "
        f"containing it. Reply with the clue only, no quotes, no explanation."
    )
    text = chat([{"role": "user", "content": prompt}], temperature=0.7)
    if not text:
        return None
    clue = text.strip().strip('"').strip()
    # safety: one line, no answer leak
    clue = clue.split("\n")[0].strip()
    import re
    letters = re.sub(r"[^a-z]", "", clue.lower())
    if answer.lower() in letters or len(clue) < 3 or len(clue) > 120:
        return None
    return clue


def _parse_clue_batch(text, answers):
    """Parse a batched clue reply into {ANSWER: clue}.

    Accepts a JSON list of {"answer": ..., "clue": ...} (or a dict with
    such a list inside), with or without markdown fences and prose around
    it — the same tolerant parsing as _parse_topk, because a model that
    wraps its JSON in ```json fences used to yield nothing at all.
    Only entries whose answer is one of the requested words and whose clue
    passes the same checks as make_clue (one line, no answer leak, 3-120
    chars) are kept; anything else is dropped, so the caller can fall back
    to a single make_clue call for just those words.
    """
    out = {}
    if not text:
        return out
    cleaned = re.sub(r"```(?:json)?", "", text)
    items = None
    for cand in (cleaned, cleaned[cleaned.find("["):cleaned.rfind("]") + 1]
                 if "[" in cleaned and "]" in cleaned else ""):
        if not cand:
            continue
        try:
            items = json.loads(cand)
            break
        except Exception:
            continue
    if isinstance(items, dict):
        items = next((v for v in items.values() if isinstance(v, list)),
                     None)
    if not isinstance(items, list):
        return out
    wanted = {a.upper() for a in answers}
    for item in items:
        if not isinstance(item, dict):
            continue
        ans = re.sub(r"[^A-Z]", "", str(item.get("answer", "")).upper())
        clue = str(item.get("clue", "") or "").strip().strip('"').strip()
        clue = clue.split("\n")[0].strip()
        if ans not in wanted or not clue:
            continue
        letters = re.sub(r"[^a-z]", "", clue.lower())
        if ans.lower() in letters or len(clue) < 3 or len(clue) > 120:
            continue
        out[ans] = clue
    return out


def make_clues_batch(items, directness, anchor=False):
    """Ask the LLM for all 8 clues in ONE call instead of 8.

    items: [{answer, headline, article_text}]. Returns {ANSWER: clue}
    for the entries the model answered well; the caller falls back to a
    single make_clue call (then the template) for any missing word, so a
    bad batch reply costs nothing but the one call. One call instead of
    eight cuts a 5-round loop from ~85 LLM calls to ~35, which is what
    makes the loop survivable on Groq's 100-requests-a-day free tier.
    """
    if not items:
        return {}
    lines = []
    for i, it in enumerate(items, start=1):
        lines.append(
            f"{i}. Answer '{it['answer']}'.\nHeadline: {it['headline']}\n"
            f"Story: {it['article_text'][:600]}")
    prompt = (
        "Write one short crossword clue (under 10 words) for each answer "
        "below, from that answer's news story.\n\n" + "\n\n".join(lines) +
        f"\n\n{_clue_style(directness, anchor)}\nRules: no clue may "
        f"contain its answer or any word containing it. Reply as JSON only, "
        f'a list like [{{"answer": "TRAILER", "clue": "..."}}], one entry '
        f"per answer, in the same order."
    )
    text = chat([{"role": "user", "content": prompt}], temperature=0.7)
    return _parse_clue_batch(text, [it["answer"] for it in items])


def play_puzzle(persona, expertise, words, knowledge):
    """Ask the LLM to play one puzzle as a persona.

    words: list of dicts {id, clue, topic}. knowledge: the text this persona
    actually read (full articles on its expertise, headlines only otherwise).
    Returns {word_id: guess} where guess is an A-Z word or "" for no answer.
    """
    import re
    lines = "\n".join(f'{w["id"]}: {w["clue"]}' for w in words)
    prompt = (
        f"You are a {persona.replace('_', ' ')} solving a crossword. "
        f"You know {expertise} well because you read full articles about it; "
        f"for everything else you only saw headlines.\n\n"
        # Budget must cover the persona's expert articles (which
        # build_knowledge puts first): ~24 expert articles at ~250 chars
        # plus the other topics' headlines is under ~9000 chars. The old
        # 4000-char cap cut off the current-affairs fan's own reading
        # (its expertise came last in the string) and it solved 0.
        f"WHAT YOU READ:\n{knowledge[:12000]}\n\n"
        f"CLUES:\n{lines}\n\n"
        f"For each clue, give your best one-word answer in capital letters, "
        f"or DON'T KNOW if you cannot work it out from what you read. "
        f"Do not guess wildly. Reply as JSON only, a list like "
        f'[{{"id": "1D", "answer": "TRAILER"}}], one entry per clue.'
    )
    text = chat([{"role": "user", "content": prompt}], temperature=0.3)
    out = {}
    if text:
        try:
            start = text.index("[")
            end = text.rindex("]") + 1
            for item in json.loads(text[start:end]):
                wid = item.get("id", "")
                ans = re.sub(r"[^A-Z]", "", str(item.get("answer", "")).upper())
                if ans == "DONTKNOW":
                    ans = ""
                out[wid] = ans
        except Exception:
            pass
    # any word the LLM skipped counts as no answer
    for w in words:
        out.setdefault(w["id"], "")
    return out


def _parse_topk(text, words):
    """Parse a top-k guesses reply into {word_id: [(GUESS, conf), ...]}.

    Accepts [{"id": "1D", "guesses": [{"answer": "TRAILER",
    "confidence": 90}]}] and the single-answer shape
    [{"id": "1D", "answer": "TRAILER"}]. Anything unparseable yields an
    empty dict (the caller treats missing guesses as no answer). Guesses
    are cleaned to A-Z, deduplicated, sorted by confidence, capped at 3.
    Confidence is the model's own score and is NOT trusted on its own —
    the player only accepts a guess that also fits the crossing letters.
    """
    out = {}
    if not text:
        return out
    # Strip markdown code fences first: a reply wrapped in ```json fences
    # (or with prose before the array) used to break the bracket search
    # and silently yield no guesses at all.
    cleaned = re.sub(r"```(?:json)?", "", text)
    items = None
    for cand in (cleaned, cleaned[cleaned.find("["):cleaned.rfind("]") + 1]
                 if "[" in cleaned and "]" in cleaned else ""):
        if not cand:
            continue
        try:
            items = json.loads(cand)
            break
        except Exception:
            continue
    if isinstance(items, dict):
        # a single object instead of a list: take any list inside it
        items = next((v for v in items.values() if isinstance(v, list)),
                     None)
    if not isinstance(items, list):
        return out
    for item in items:
        if not isinstance(item, dict):
            continue
        wid = re.sub(r"[^A-Z0-9]", "", str(item.get("id", "")).upper())
        guesses = []
        raw = item.get("guesses")
        if isinstance(raw, list):
            for g in raw:
                if isinstance(g, dict):
                    ans = re.sub(r"[^A-Z]", "",
                                 str(g.get("answer", "")).upper())
                    try:
                        conf = float(g.get("confidence", 50))
                    except (TypeError, ValueError):
                        conf = 50.0
                    if ans:
                        guesses.append((ans, conf))
                elif isinstance(g, str):
                    ans = re.sub(r"[^A-Z]", "", g.upper())
                    if ans:
                        guesses.append((ans, 50.0))
        elif item.get("answer"):
            ans = re.sub(r"[^A-Z]", "", str(item.get("answer")).upper())
            if ans and ans != "DONTKNOW":
                guesses.append((ans, 50.0))
        if guesses:
            seen = set()
            uniq = []
            for ans, conf in sorted(guesses, key=lambda gc: -gc[1]):
                if ans not in seen:
                    seen.add(ans)
                    uniq.append((ans, conf))
            out[wid] = uniq[:3]
    for w in words:
        out.setdefault(w["id"], [])
    return out


def play_puzzle_topk(persona, expertise, words, knowledge):
    """Ask the LLM for its top-3 guesses + confidence per clue.

    words: list of dicts {id, clue, answer (length only, never shown)}.
    The answer length is passed explicitly — LLMs miscount letters for
    rare words, so the length is part of the prompt, not left to infer.
    Returns {word_id: [(guess, confidence), ...]} (empty list = no guess).
    """
    lines = "\n".join(
        f'{w["id"]} ({len(w["answer"])} letters): {w["clue"]}'
        for w in words)
    prompt = (
        f"You are a {persona.replace('_', ' ')} solving a crossword. "
        f"You know {expertise} well because you read full articles about it; "
        f"for everything else you only saw headlines.\n\n"
        f"WHAT YOU READ:\n{knowledge[:12000]}\n\n"
        f"CLUES (answer length in brackets):\n{lines}\n\n"
        f"For each clue, give your top 3 one-word answers in capital "
        f"letters, each with a confidence score 0-100, or an empty list if "
        f"you cannot work it out from what you read. Do not guess wildly. "
        f"Reply as JSON only, a list like [{{\"id\": \"1D\", \"guesses\": "
        f"[{{\"answer\": \"TRAILER\", \"confidence\": 90}}, "
        f"{{\"answer\": \"TEASER\", \"confidence\": 40}}]}}], one entry per "
        f"clue."
    )
    text = chat([{"role": "user", "content": prompt}], temperature=0.3)
    return _parse_topk(text, words)


def play_puzzle_patterns(persona, expertise, items, knowledge):
    """Re-prompt unsolved words WITH their crossing-letter patterns.

    items: [{id, clue, pattern}] where pattern is like "B _ D G _ T"
    (letters already confirmed by crossing words, _ for unknown).
    The model must only return answers that FIT the pattern exactly.
    Returns {word_id: [(guess, confidence), ...]} as play_puzzle_topk.
    """
    lines = "\n".join(
        f'{it["id"]} ({len(it["pattern"].replace(" ", ""))} letters), '
        f'pattern {it["pattern"]}: {it["clue"]}' for it in items)
    prompt = (
        f"You are a {persona.replace('_', ' ')} solving a crossword. "
        f"You know {expertise} well because you read full articles about it; "
        f"for everything else you only saw headlines.\n\n"
        f"WHAT YOU READ:\n{knowledge[:12000]}\n\n"
        f"These clues are still unsolved. The pattern shows letters already "
        f"confirmed by crossing words — your answer MUST fit the pattern "
        f"exactly, letter for letter:\n{lines}\n\n"
        f"For each clue, give your top 3 one-word answers that fit the "
        f"pattern, in capital letters, each with a confidence score 0-100, "
        f"or an empty list if none fits. Reply as JSON only, a list like "
        f"[{{\"id\": \"1D\", \"guesses\": [{{\"answer\": \"TRAILER\", "
        f"\"confidence\": 90}}]}}], one entry per clue."
    )
    text = chat([{"role": "user", "content": prompt}], temperature=0.3)
    return _parse_topk(text, items)
