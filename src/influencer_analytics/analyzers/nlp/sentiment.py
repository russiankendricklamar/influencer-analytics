import structlog

logger = structlog.get_logger()


class SentimentAnalyzer:
    def __init__(self) -> None:
        from nltk.sentiment.vader import SentimentIntensityAnalyzer
        self._vader = SentimentIntensityAnalyzer()
        self._transformer = None
        self._transformer_failed = False

    def _get_transformer(self):
        if self._transformer_failed:
            return None
        if self._transformer is None:
            try:
                from transformers import pipeline
                self._transformer = pipeline(
                    "sentiment-analysis",
                    model="cardiffnlp/twitter-roberta-base-sentiment-latest",
                )
            except Exception as e:
                logger.warning("transformer_load_failed", error=str(e))
                self._transformer_failed = True
                return None
        return self._transformer

    def analyze(self, text: str) -> dict:
        vader_scores = self._vader.polarity_scores(text)

        transformer = self._get_transformer()
        if transformer is not None:
            try:
                transformer_result = transformer(text[:512])[0]
                label_map = {"positive": 1.0, "negative": -1.0, "neutral": 0.0}
                transformer_score = (
                    label_map.get(transformer_result["label"], 0.0)
                    * transformer_result["score"]
                )
                combined_score = (vader_scores["compound"] + transformer_score) / 2
            except Exception as e:
                logger.warning("transformer_sentiment_failed", error=str(e))
                combined_score = vader_scores["compound"]
        else:
            combined_score = vader_scores["compound"]

        if combined_score > 0.05:
            label = "positive"
        elif combined_score < -0.05:
            label = "negative"
        else:
            label = "neutral"

        return {
            "sentiment_score": round(combined_score, 4),
            "sentiment_label": label,
            "vader_compound": vader_scores["compound"],
        }
