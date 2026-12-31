"""Labelled MOCK news — fallback only, never real news.

Used only when Google News RSS is unreachable. Every URL is example.com,
every story is invented, and any puzzle built from this data is labelled
mock in its output JSON. Never present this as real news.
"""
from datetime import date

MOCK_ARTICLES = [
    # sports
    ("Rookie spinner takes five wickets on debut at Eden Gardens",
     "A teenage spinner took five wickets on debut as the home side won by six wickets.",
     "sports", "https://example.com/mock/spinner-five-wickets"),
    ("Captain scores unbeaten century to seal series win",
     "The captain scored an unbeaten century and the hosts sealed the series with a game to spare.",
     "sports", "https://example.com/mock/captain-century-series"),
    ("Goalkeeper saves penalty in cup final shootout",
     "The goalkeeper saved two penalties as the underdogs won the cup final on penalties.",
     "sports", "https://example.com/mock/goalkeeper-penalty-final"),
    ("Sprinter breaks national record in 100 metres final",
     "A sprinter broke the national record to win the 100 metres final in a photo finish.",
     "sports", "https://example.com/mock/sprinter-record-final"),
    # entertainment
    ("Singer adds five tour dates after sell-out shows",
     "The singer added five extra tour dates after the first shows sold out within hours.",
     "entertainment", "https://example.com/mock/singer-tour-dates"),
    ("Actor to make directing debut with festival drama",
     "The actor will make his directing debut with a drama premiering at the festival.",
     "entertainment", "https://example.com/mock/actor-directing-debut"),
    ("Band drops surprise album at midnight",
     "The band dropped a surprise eleven-song album at midnight with no warning.",
     "entertainment", "https://example.com/mock/band-surprise-album"),
    ("Film trailer breaks one-day viewing record",
     "The trailer for the new space drama broke the one-day viewing record.",
     "entertainment", "https://example.com/mock/film-trailer-record"),
    # current affairs
    ("City budget raises school funding for next year",
     "The city budget raises school funding and adds money for road repairs next year.",
     "current_affairs", "https://example.com/mock/city-budget-schools"),
    ("Rival airlines agree merger after long talks",
     "Two rival airlines agreed a merger after months of talks, creating one large carrier.",
     "current_affairs", "https://example.com/mock/airlines-merger"),
    ("Tech firm launches cheaper phone for small towns",
     "The tech firm launched a cheaper phone aimed at buyers in small towns.",
     "current_affairs", "https://example.com/mock/tech-cheap-phone"),
    ("Parliament passes bill to expand metro network",
     "Parliament passed a bill to expand the metro network to three more districts.",
     "current_affairs", "https://example.com/mock/parliament-metro-bill"),
]


def mock_articles_for(news_date):
    """Return Article-like dicts for the requested date, labelled MOCK."""
    from news import Article
    out = []
    for title, desc, topic, url in MOCK_ARTICLES:
        a = Article(title, url, news_date, desc, topic, "MOCK")
        a.body_source = "mock"
        out.append(a)
    return out
