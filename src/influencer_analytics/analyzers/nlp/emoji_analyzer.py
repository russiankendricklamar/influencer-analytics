from collections import Counter

import emoji


class EmojiAnalyzer:
    def analyze(self, text: str) -> dict:
        emoji_list = [c for c in text if emoji.is_emoji(c)]
        counter = Counter(emoji_list)

        demojized = {
            e: emoji.demojize(e).strip(":").replace("_", " ")
            for e in counter
        }

        return {
            "emoji_count": len(emoji_list),
            "unique_emojis": len(counter),
            "top_emojis": {
                e: {"count": count, "meaning": demojized.get(e, "")}
                for e, count in counter.most_common(10)
            },
        }

    def analyze_batch(self, captions: list[str]) -> dict:
        all_emojis: list[str] = []
        for caption in captions:
            all_emojis.extend(c for c in caption if emoji.is_emoji(c))

        counter = Counter(all_emojis)

        return {
            "total_emoji_usage": len(all_emojis),
            "unique_emojis": len(counter),
            "avg_per_caption": round(len(all_emojis) / max(len(captions), 1), 1),
            "top_emojis": dict(counter.most_common(15)),
        }
