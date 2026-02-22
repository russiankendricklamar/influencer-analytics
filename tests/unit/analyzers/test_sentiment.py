from unittest.mock import MagicMock, patch

from influencer_analytics.analyzers.nlp.sentiment import SentimentAnalyzer


@patch("influencer_analytics.analyzers.nlp.sentiment.SentimentAnalyzer._get_transformer")
def test_positive_sentiment(mock_transformer: MagicMock) -> None:
    mock_transformer.return_value = lambda text: [{"label": "positive", "score": 0.95}]

    analyzer = SentimentAnalyzer()
    result = analyzer.analyze("I love this amazing beautiful outfit! Best day ever!")

    assert result["sentiment_label"] == "positive"
    assert result["sentiment_score"] > 0
    assert "vader_compound" in result


@patch("influencer_analytics.analyzers.nlp.sentiment.SentimentAnalyzer._get_transformer")
def test_negative_sentiment(mock_transformer: MagicMock) -> None:
    mock_transformer.return_value = lambda text: [{"label": "negative", "score": 0.9}]

    analyzer = SentimentAnalyzer()
    result = analyzer.analyze("This is terrible, worst experience ever. So disappointed.")

    assert result["sentiment_label"] == "negative"
    assert result["sentiment_score"] < 0


@patch("influencer_analytics.analyzers.nlp.sentiment.SentimentAnalyzer._get_transformer")
def test_neutral_sentiment(mock_transformer: MagicMock) -> None:
    mock_transformer.return_value = lambda text: [{"label": "neutral", "score": 0.8}]

    analyzer = SentimentAnalyzer()
    result = analyzer.analyze("The sky is blue today.")

    assert result["sentiment_label"] in ("neutral", "positive")
    assert "sentiment_score" in result


@patch("influencer_analytics.analyzers.nlp.sentiment.SentimentAnalyzer._get_transformer")
def test_empty_text(mock_transformer: MagicMock) -> None:
    mock_transformer.return_value = lambda text: [{"label": "neutral", "score": 0.5}]

    analyzer = SentimentAnalyzer()
    result = analyzer.analyze("")

    assert "sentiment_label" in result
    assert "sentiment_score" in result
