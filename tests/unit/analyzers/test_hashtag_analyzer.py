import pandas as pd

from influencer_analytics.analyzers.nlp.hashtag_analyzer import HashtagAnalyzer


def test_frequency_analysis() -> None:
    analyzer = HashtagAnalyzer()
    df = pd.DataFrame({
        "hashtags": [
            ["fashion", "ai", "model"],
            ["fashion", "beauty"],
            ["ai", "tech"],
            ["fashion", "ai"],
        ]
    })

    result = analyzer.analyze_frequency(df)

    assert result["top_hashtags"]["fashion"] == 3
    assert result["top_hashtags"]["ai"] == 3
    assert result["total_unique"] == 5
    assert result["avg_per_post"] > 0


def test_cooccurrence_analysis() -> None:
    analyzer = HashtagAnalyzer()
    df = pd.DataFrame({
        "hashtags": [
            ["fashion", "ai"],
            ["fashion", "ai"],
            ["beauty", "ai"],
        ]
    })

    result = analyzer.analyze_cooccurrence(df)

    assert "top_pairs" in result
    assert "ai + fashion" in result["top_pairs"]
    assert result["top_pairs"]["ai + fashion"] == 2


def test_empty_hashtags() -> None:
    analyzer = HashtagAnalyzer()
    df = pd.DataFrame({"hashtags": [None, None, []]})

    result = analyzer.analyze_frequency(df)

    assert result["total_unique"] == 0
    assert result["total_used"] == 0
