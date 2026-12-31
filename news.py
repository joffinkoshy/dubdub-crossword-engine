"""News fetching for the dubdub crossword engine.

Primary source: Google News RSS search, one query per sub-topic, filtered to a
single news day (IST). No API key needed. Article bodies are attempted with
plain HTTP; Google News redirect links do not resolve to publisher text from
this environment, so when a body fetch fails the article text is the RSS
title + description snippet and that is recorded honestly (body_source).

If RSS is unreachable, the caller may fall back to mock_news.MOCK_ARTICLES,
which is clearly labelled fake data (example.com URLs) and must never be
presented as real news.
"""
import re
import html as html_lib
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

import requests

IST = timezone(timedelta(hours=5, minutes=30))
HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36"
}

# One query per topic (OR across sub-topics keeps the query count low so
# Google News does not rate-limit us). Items are tagged with the topic of
# the query that found them; the first topic wins on duplicates.
QUERIES = [
    ("sports", "cricket OR football OR tennis OR hockey"),
    ("entertainment", "Bollywood OR film OR music OR celebrity"),
    ("current_affairs", "India politics OR business OR technology"),
]

STOPWORDS = {
    "THE", "AND", "FOR", "WITH", "FROM", "THAT", "THIS", "AFTER", "BEFORE",
    "OVER", "UNDER", "INTO", "SAID", "SAYS", "MORE", "THAN", "WILL", "WHEN",
    "WHAT", "HAVE", "HAS", "BEEN", "WERE", "ALSO", "ABOUT", "INTO", "AMID",
    "AMONG", "WHILE", "WHICH", "THEIR", "THEY", "THEM", "THEN", "THAN",
    "YOUR", "OURS", "JUST", "LIKE", "INTO", "OUT", "OVER", "BUT", "NOT",
    "ARE", "WAS", "ONE", "TWO", "ALL", "ITS", "WHO", "HOW", "WHY", "CAN",
    "NEW", "SET", "GET", "SEE", "TOP", "DAY", "SAYS", "REPORT", "LIVE",
    "HERE", "HERE", "LATEST", "UPDATE", "UPDATES", "BREAKING",
    # generic filler that makes poor crossword answers
    "THERE", "HEAD", "ROAD", "NEWS", "MAKES", "ROLLS", "THROUGH", "FIRST",
    "WORLD", "YEAR", "YEARS", "MONTH", "WEEK", "TODAY", "BEING", "GIVES",
    "GIVEN", "TAKES", "TAKEN", "GOES", "GOING", "COME", "CAME", "BACK",
    "MUCH", "MANY", "MOST", "SOME", "SUCH", "EACH", "OVER", "UNDER",
    "AMONG", "BETWEEN", "AGAINST", "WITHOUT", "WITHIN", "ABOUT", "ABOVE",
}


def ist_date(dt):
    return dt.astimezone(IST).date()


def clean_text(s):
    if not s:
        return ""
    s = html_lib.unescape(s)
    s = re.sub(r"<[^>]+>", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def _fetch_rss(url):
    import time
    last = None
    for wait in (0, 5, 12, 30):
        if wait:
            time.sleep(wait)
        try:
            r = requests.get(url, headers=HEADERS, timeout=25)
            r.raise_for_status()
            return ET.fromstring(r.content)
        except requests.HTTPError as e:
            last = e
            if e.response is not None and e.response.status_code == 429:
                continue  # rate-limited: back off and retry
            raise
    raise last


class Article:
    def __init__(self, title, url, pub_date, description, topic, source_name=""):
        self.title = clean_text(title)
        self.url = url or ""
        self.pub_date = pub_date  # datetime.date (IST)
        self.description = clean_text(description)
        self.topic = topic
        self.source_name = source_name or ""
        self.body = ""            # fetched body text, "" when not fetched
        self.body_source = "none"  # fetched | snippet | none

    def text(self):
        """All text we actually have for this article."""
        parts = [self.title, self.description, self.body]
        return " ".join(p for p in parts if p)

    def to_dict(self):
        return {
            "title": self.title, "url": self.url,
            "published_date": self.pub_date.isoformat(),
            "description": self.description, "topic": self.topic,
            "source_name": self.source_name, "body_source": self.body_source,
        }


def fetch_day(news_date, fetch_bodies=True, max_per_query=40):
    """Fetch one day's news (IST date) across all topics.

    Returns (articles, stats). Articles are de-duplicated by URL/title.
    Raises requests.RequestException when RSS itself is unreachable.
    """
    day = news_date
    before = (day + timedelta(days=1)).isoformat()
    after = (day - timedelta(days=1)).isoformat()
    seen, articles = set(), []
    stats = {"queries": 0, "items": 0, "kept": 0, "bodies_fetched": 0,
             "bodies_failed": 0}
    import time
    for topic, q in QUERIES:
        url = ("https://news.google.com/rss/search?q=" +
               requests.utils.quote(f"{q} after:{after} before:{before}") +
               "&hl=en-IN&gl=IN&ceid=IN:en")
        stats["queries"] += 1
        root = _fetch_rss(url)
        time.sleep(1.5)  # be polite; Google News rate-limits bursts
        for it in root.iter("item"):
            stats["items"] += 1
            title = it.findtext("title") or ""
            link = it.findtext("link") or ""
            pub = it.findtext("pubDate") or ""
            desc = it.findtext("description") or ""
            src = it.find("source")
            src_name = src.text if src is not None else ""
            try:
                dt = parsedate_to_datetime(pub)
            except Exception:
                continue
            if dt is None or ist_date(dt) != day:
                continue
            # Google News appends " - Publisher" (and sometimes " | Author")
            # to titles; strip the trailing tag so it never becomes a
            # candidate answer or part of a clue.
            title = re.sub(r"\s+[-|]\s+[^-|]+$", "", title).strip()
            title = re.sub(r"\s+[-|]\s+[^-|]+$", "", title).strip()
            # descriptions often repeat the title plus the same byline/source
            # tag; strip it there too
            desc = re.sub(r"\s+[-|]\s+[^-|]+$", "", desc).strip()
            desc = re.sub(r"\s+[-|]\s+[^-|]+$", "", desc).strip()
            key = (link or title).lower()
            if key in seen:
                continue
            seen.add(key)
            art = Article(title, link, day, desc, topic, src_name)
            n_topic = sum(1 for a in articles if a.topic == topic)
            if n_topic >= max_per_query:
                continue
            articles.append(art)
            stats["kept"] += 1
    if fetch_bodies:
        for art in articles:
            # Google News redirect links return a JS viewer shell, never the
            # article text; skip the fetch and use the RSS snippet instead.
            if "news.google.com" in art.url:
                art.body_source = "snippet"
                stats["bodies_failed"] += 1
                continue
            ok = fetch_body(art)
            if ok:
                stats["bodies_fetched"] += 1
            else:
                stats["bodies_failed"] += 1
    return articles, stats


def fetch_body(article, timeout=12):
    """Try to fetch the publisher's article text. Returns True on success.

    Google News redirect links return a JS viewer shell, not the article, so
    they fail here and the caller falls back to the RSS snippet.
    """
    try:
        r = requests.get(article.url, headers=HEADERS, timeout=timeout)
        r.raise_for_status()
        text = extract_paragraphs(r.text)
        if len(text) < 200:
            article.body_source = "snippet"
            return False
        article.body = text
        article.body_source = "fetched"
        return True
    except Exception:
        article.body_source = "snippet"
        return False


def extract_paragraphs(html_text):
    from html.parser import HTMLParser

    class P(HTMLParser):
        def __init__(self):
            super().__init__()
            self.ps, self.cur, self.skip = [], None, False

        def handle_starttag(self, tag, attrs):
            if tag in ("script", "style", "nav", "header", "footer", "aside"):
                self.skip = True
            if tag == "p":
                self.cur = ""

        def handle_endtag(self, tag):
            if tag in ("script", "style", "nav", "header", "footer", "aside"):
                self.skip = False
            if tag == "p" and self.cur is not None:
                s = self.cur.strip()
                if len(s) > 40:
                    self.ps.append(s)
                self.cur = None

        def handle_data(self, data):
            if self.cur is not None and not self.skip:
                self.cur += data

    p = P()
    try:
        p.feed(html_text)
    except Exception:
        return ""
    return " ".join(p.ps)


def content_words(text):
    """Uppercase A-Z words from text, stopwords removed, order kept."""
    out = []
    for w in re.findall(r"[A-Za-z]+", text or ""):
        w = w.upper()
        if 3 <= len(w) <= 9 and w not in STOPWORDS:
            out.append(w)
    return out


def extract_candidates(articles, per_topic=20):
    """Candidate crossword answers per topic.

    Each candidate is a word drawn from an article's own text (title first),
    tied to that article as its source. Returns {topic: [candidate, ...]}.
    A candidate is a dict: answer, article, score, in_title.
    """
    by_topic = {}
    for art in articles:
        title_words = content_words(art.title)
        body_words = content_words(art.description + " " + art.body)
        seen_here = set()
        scored = {}
        for w in title_words:
            scored[w] = scored.get(w, 0) + 3
        for w in body_words:
            scored[w] = scored.get(w, 0) + 1
        # capitalised words in the original text get a bonus (names, teams)
        for w in re.findall(r"\b[A-Z][a-z]{2,8}\b", art.title + " " + art.description):
            w = w.upper()
            if w in scored:
                scored[w] += 2
        cands = []
        for w, s in sorted(scored.items(), key=lambda kv: -kv[1]):
            if w in seen_here:
                continue
            seen_here.add(w)
            # prefer 4-8 letters; 3 and 9 are allowed but less placeable
            if len(w) in (4, 5, 6, 7, 8):
                s += 1
            cands.append({"answer": w, "article": art, "score": s,
                          "in_title": w in set(title_words)})
        # at most 2 answers per article, so one big story cannot fill the
        # whole puzzle and the crossword spans the day's news; keep headline
        # and body-only words separate so body-only candidates exist at all
        ranked = sorted(cands, key=lambda c: -c["score"])
        top_head = [c for c in ranked if c["in_title"]][:2]
        top_body = [c for c in ranked if not c["in_title"]][:2]
        by_topic.setdefault(art.topic, []).extend(top_head + top_body)
    # dedupe across articles AND topics: one answer lives in exactly one
    # topic (its highest-scored one), so the creator never picks the same
    # answer twice from two topics.
    out = {}
    global_best = {}
    for topic, cands in by_topic.items():
        for c in cands:
            a = c["answer"]
            if a not in global_best or c["score"] > global_best[a]["score"]:
                global_best[a] = c
    for a, c in global_best.items():
        out.setdefault(c["article"].topic, []).append(c)
    # Keep headline and body-only candidates balanced per topic, so the
    # creator can actually choose body-only answers (knowable only by the
    # topic's expert reader). Without this the top of the list is all
    # headline words and every persona solves everything.
    for topic in out:
        lst = out[topic]
        head = sorted([c for c in lst if c["in_title"]],
                      key=lambda c: -c["score"])[:12]
        body = sorted([c for c in lst if not c["in_title"]],
                      key=lambda c: -c["score"])[:12]
        out[topic] = head + body
    return out
