from collections import Counter
from itertools import combinations

import pandas as pd


class HashtagAnalyzer:
    def analyze_frequency(self, posts_df: pd.DataFrame) -> dict:
        all_hashtags: list[str] = []
        for tags in posts_df["hashtags"].dropna():
            if isinstance(tags, (list, tuple)):
                all_hashtags.extend(t.lower() for t in tags)

        counter = Counter(all_hashtags)
        total = len(all_hashtags)

        return {
            "top_hashtags": dict(counter.most_common(30)),
            "total_unique": len(counter),
            "total_used": total,
            "avg_per_post": round(total / max(len(posts_df), 1), 1),
        }

    def analyze_cooccurrence(self, posts_df: pd.DataFrame, top_n: int = 20) -> dict:
        pair_counter: Counter = Counter()
        for tags in posts_df["hashtags"].dropna():
            if isinstance(tags, (list, tuple)):
                unique_tags = sorted(set(t.lower() for t in tags))
                for pair in combinations(unique_tags, 2):
                    pair_counter[pair] += 1

        return {
            "top_pairs": {
                f"{a} + {b}": count
                for (a, b), count in pair_counter.most_common(top_n)
            }
        }

    def analyze_engagement_correlation(self, posts_df: pd.DataFrame) -> dict:
        rows = []
        for _, post in posts_df.iterrows():
            tags = post.get("hashtags")
            er = post.get("engagement_rate")
            if tags and er is not None:
                for tag in (tags if isinstance(tags, (list, tuple)) else []):
                    rows.append({"tag": tag.lower(), "engagement_rate": er})

        if not rows:
            return {"hashtag_engagement": {}}

        tag_df = pd.DataFrame(rows)
        avg_engagement = (
            tag_df.groupby("tag")["engagement_rate"]
            .agg(["mean", "count"])
            .sort_values("mean", ascending=False)
        )

        # Only include hashtags used at least 3 times
        significant = avg_engagement[avg_engagement["count"] >= 3]

        return {
            "hashtag_engagement": {
                tag: {"avg_engagement": round(row["mean"], 6), "usage_count": int(row["count"])}
                for tag, row in significant.head(20).iterrows()
            }
        }
