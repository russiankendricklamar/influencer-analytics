import structlog

logger = structlog.get_logger()

CTA_LEMMAS = frozenset({
    "click", "follow", "share", "comment", "tag", "check", "link",
    "buy", "shop", "subscribe", "swipe", "tap", "save", "like",
    "watch", "join", "sign", "download", "visit", "dm",
})


class CaptionAnalyzer:
    def __init__(self, spacy_model: str = "en_core_web_sm") -> None:
        import spacy
        self._nlp = spacy.load(spacy_model)
        self._zero_shot = None
        self._topic_labels = [
            "fashion", "fitness", "travel", "lifestyle", "beauty",
            "technology", "food", "art", "music", "motivation",
            "behind-the-scenes", "product-promotion", "collaboration",
            "personal-story", "humor",
        ]

    def _get_zero_shot(self):
        if self._zero_shot is None:
            from transformers import pipeline
            self._zero_shot = pipeline(
                "zero-shot-classification",
                model="facebook/bart-large-mnli",
            )
        return self._zero_shot

    def analyze(self, caption: str) -> dict:
        doc = self._nlp(caption)

        word_count = len([t for t in doc if not t.is_punct and not t.is_space])
        sentence_count = len(list(doc.sents))
        question_count = sum(
            1 for sent in doc.sents if str(sent).strip().endswith("?")
        )
        has_cta = any(token.lemma_.lower() in CTA_LEMMAS for token in doc)

        entities = [
            {"text": ent.text, "label": ent.label_}
            for ent in doc.ents
        ]

        topics = self._classify_topics(caption)

        return {
            "word_count": word_count,
            "sentence_count": sentence_count,
            "question_count": question_count,
            "cta_detected": has_cta,
            "entities": entities,
            "topics": topics,
            "caption_length": len(caption),
        }

    def _classify_topics(self, text: str) -> dict:
        if not text.strip():
            return {}
        try:
            classifier = self._get_zero_shot()
            result = classifier(text[:512], self._topic_labels, multi_label=True)
            return {
                label: round(score, 3)
                for label, score in zip(result["labels"], result["scores"])
                if score > 0.1
            }
        except Exception as e:
            logger.error("topic_classification_failed", error=str(e))
            return {}
