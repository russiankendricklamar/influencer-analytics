import time
from datetime import datetime

import structlog

from influencer_analytics.analyzers.nlp.emoji_analyzer import EmojiAnalyzer
from influencer_analytics.analyzers.nlp.sentiment import SentimentAnalyzer
from influencer_analytics.collectors.base import CollectedPost
from influencer_analytics.config import Settings
from influencer_analytics.db.engine import get_session
from influencer_analytics.db.models import CollectionRun
from influencer_analytics.db.repositories.account_repo import AccountRepository
from influencer_analytics.db.repositories.analysis_repo import AnalysisRepository
from influencer_analytics.db.repositories.post_repo import PostRepository
from influencer_analytics.strategy.generator import ContentStrategy, StrategyGenerator

logger = structlog.get_logger()

# Order matters: least risky APIs first, Instagram (scraping) last
TARGET_ACCOUNTS: dict[str, list[str]] = {
    # "youtube": [
    #     "magazineluiza", "lilmiquela", "kessie.x5",
    # ],
    "tiktok": [
        "addisonre", "gabxxrielle",
        "theglownarrative", "_luna.rayne_",
        "roomie.ro", "ari_n3ko",
        "brookemonk_", "icryatwork",
        "rachellldaguanno", "jesskeo",
        "eliana.kalogeras", "kaylamalecc",
        "domelipa", "xkarentorresx",
        "viola_taxz", "noelchristin111",
        "millane", "shaana_violeta",
        "dasha__shamarina", "kkamaaaaa",
        "lunavale0128",
        "kessie.x5",
    ],
    # "instagram": [
    #     "_luna.rayne_",
    #     "kessssssie",
    # ],
}


class PipelineOrchestrator:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._collectors: dict = {}

    @staticmethod
    def _calc_engagement_rate(
        post: CollectedPost,
        account: object,
        platform: str,
    ) -> float | None:
        """Calculate engagement rate.

        For platforms with follower data (YouTube, Instagram) use
        follower-based engagement. For TikTok use view-based engagement
        since yt-dlp cannot retrieve follower counts.
        """
        likes = post.like_count or 0
        comments = post.comment_count or 0
        shares = post.share_count or 0

        total = likes + comments + shares

        follower_count = getattr(account, "follower_count", 0) or 0
        if follower_count > 0:
            return total / follower_count

        # TikTok fallback: view-based engagement
        views = post.view_count or 0
        if platform == "tiktok" and views > 0:
            return total / views

        return None

    def _get_collector(self, platform: str):
        if platform not in self._collectors:
            if platform == "instagram":
                from influencer_analytics.collectors.instagram import InstagramCollector
                self._collectors[platform] = InstagramCollector(self._settings)
            elif platform == "tiktok":
                from influencer_analytics.collectors.tiktok import TikTokCollector
                self._collectors[platform] = TikTokCollector(self._settings)
            elif platform == "youtube":
                from influencer_analytics.collectors.youtube import YouTubeCollector
                self._collectors[platform] = YouTubeCollector(self._settings)
            else:
                raise ValueError(f"Unknown platform: {platform}")
        return self._collectors[platform]

    def run_collection(
        self,
        platforms: list[str] | None = None,
        max_posts: int | None = None,
    ) -> dict:
        platforms = platforms or list(TARGET_ACCOUNTS.keys())
        if not max_posts:
            max_posts = self._settings.max_posts_per_collection or 10_000
        results: dict[str, str | int] = {}

        for platform in platforms:
            try:
                collector = self._get_collector(platform)
            except Exception as e:
                logger.warning("collector_init_failed", platform=platform, error=str(e))
                continue

            # Per-platform pause settings
            if platform == "instagram":
                pause = self._settings.ig_pause_between_accounts
            else:
                pause = self._settings.pause_between_accounts_seconds

            for username in TARGET_ACCOUNTS.get(platform, []):
                # Skip remaining Instagram accounts if rate limited
                if platform == "instagram" and hasattr(collector, "is_rate_limited") and collector.is_rate_limited:
                    logger.warning(
                        "skipping_rate_limited",
                        platform=platform,
                        username=username,
                    )
                    results[f"{platform}/{username}"] = "SKIPPED: rate limited"
                    continue

                key = f"{platform}/{username}"
                session = get_session()
                run = CollectionRun(
                    platform=platform,
                    account_username=username,
                    status="running",
                    started_at=datetime.utcnow(),
                )
                session.add(run)
                session.commit()

                try:
                    logger.info("collecting", platform=platform, username=username)
                    account_repo = AccountRepository(session)
                    post_repo = PostRepository(session)

                    account_info = collector.collect_account_info(username)

                    # Determine account_type: own or competitor
                    account_type = "competitor"
                    if (
                        platform == "tiktok"
                        and self._settings.own_tiktok_username
                        and username == self._settings.own_tiktok_username
                    ):
                        account_type = "own"
                    elif (
                        platform == "instagram"
                        and self._settings.own_ig_username
                        and username == self._settings.own_ig_username
                    ):
                        account_type = "own"

                    account = account_repo.upsert(account_info, account_type=account_type)

                    # Fetch TikTok profile stats (follower_count, etc.)
                    if platform == "tiktok":
                        self._update_tiktok_profile(session, account, username)

                    posts = collector.collect_posts(username, max_posts=max_posts)

                    for post in posts:
                        db_post = post_repo.upsert(account.id, post)
                        engagement_rate = self._calc_engagement_rate(
                            post, account, platform,
                        )
                        if engagement_rate is not None:
                            db_post.engagement_rate = engagement_rate
                            session.commit()

                    run.status = "success"
                    run.posts_collected = len(posts)
                    run.finished_at = datetime.utcnow()
                    session.commit()

                    results[key] = len(posts)
                    logger.info("collection_done", key=key, posts=len(posts))

                except Exception as e:
                    run.status = "failed"
                    run.error_message = str(e)
                    run.finished_at = datetime.utcnow()
                    session.commit()

                    logger.error("collection_failed", key=key, error=str(e))
                    results[key] = f"ERROR: {e}"
                finally:
                    session.close()

                logger.info(
                    "pausing_between_accounts",
                    seconds=pause,
                    platform=platform,
                )
                time.sleep(pause)

        return results

    @staticmethod
    def _update_tiktok_profile(session, account, username: str) -> None:
        """Fetch TikTok profile stats and update account in DB."""
        try:
            from influencer_analytics.collectors.tiktok_profile import get_profile_stats
            stats = get_profile_stats(username)
            if stats and stats.get("follower_count", 0) > 0:
                account.follower_count = stats["follower_count"]
                account.following_count = stats.get("following_count") or account.following_count
                account.post_count = stats.get("video_count") or account.post_count
                session.commit()
                logger.info(
                    "tiktok_profile_updated",
                    username=username,
                    follower_count=stats["follower_count"],
                )
        except Exception as e:
            logger.warning("tiktok_profile_update_failed", username=username, error=str(e))

    def run_analysis(self) -> dict:
        session = get_session()
        try:
            post_repo = PostRepository(session)
            analysis_repo = AnalysisRepository(session)

            sentiment_analyzer = SentimentAnalyzer()
            emoji_analyzer = EmojiAnalyzer()

            caption_analyzer = None
            try:
                from influencer_analytics.analyzers.nlp.caption_analyzer import CaptionAnalyzer
                caption_analyzer = CaptionAnalyzer(self._settings.spacy_model)
            except Exception as e:
                logger.warning("caption_analyzer_init_failed", error=str(e))

            unanalyzed = post_repo.find_unanalyzed(limit=500)
            logger.info("analyzing_posts", count=len(unanalyzed))

            analyzed_count = 0
            for post in unanalyzed:
                try:
                    analysis_data: dict = {}

                    if post.caption:
                        sentiment = sentiment_analyzer.analyze(post.caption)
                        analysis_data["sentiment_score"] = sentiment["sentiment_score"]
                        analysis_data["sentiment_label"] = sentiment["sentiment_label"]

                        emoji_result = emoji_analyzer.analyze(post.caption)
                        analysis_data["emoji_count"] = emoji_result["emoji_count"]
                        analysis_data["caption_length"] = len(post.caption)

                        if caption_analyzer:
                            caption_result = caption_analyzer.analyze(post.caption)
                            analysis_data["question_count"] = caption_result["question_count"]
                            analysis_data["cta_detected"] = caption_result["cta_detected"]
                            analysis_data["topics"] = caption_result.get("topics", {})

                    analysis_repo.upsert(post.id, analysis_data)
                    analyzed_count += 1

                except Exception as e:
                    logger.error("analysis_failed", post_id=str(post.id), error=str(e))

            return {"analyzed": analyzed_count, "total_unanalyzed": len(unanalyzed)}
        finally:
            session.close()

    def run_prediction(self, tune: bool = False) -> dict:
        from influencer_analytics.analyzers.engagement.feature_engineering import FeatureEngineer
        from influencer_analytics.analyzers.engagement.predictor import EngagementPredictor

        session = get_session()
        try:
            feature_engineer = FeatureEngineer()
            df, pca = feature_engineer.build_feature_matrix(session)

            if df.empty:
                return {"error": "No data available for training"}

            predictor = EngagementPredictor()
            if tune:
                results = predictor.tune_and_train(df)
            else:
                results = predictor.train(df)

            model_path = (
                self._settings.project_root
                / self._settings.models_dir
                / "engagement_model.joblib"
            )
            predictor.save(model_path, pca=pca)

            return results
        finally:
            session.close()

    def run_strategy(self, platform: str = "instagram") -> ContentStrategy:
        session = get_session()
        try:
            generator = StrategyGenerator(
                post_repo=PostRepository(session),
                analysis_repo=AnalysisRepository(session),
            )
            return generator.generate(platform=platform)
        finally:
            session.close()

    def run_full_pipeline(
        self,
        platforms: list[str] | None = None,
        max_posts: int | None = None,
    ) -> dict:
        results: dict = {}

        logger.info("pipeline_started")

        results["collection"] = self.run_collection(
            platforms=platforms, max_posts=max_posts,
        )

        try:
            results["analysis"] = self.run_analysis()
        except Exception as e:
            logger.error("analysis_step_failed", error=str(e))
            results["analysis"] = {"error": str(e)}

        try:
            results["prediction"] = self.run_prediction()
        except Exception as e:
            logger.error("prediction_step_failed", error=str(e))
            results["prediction"] = {"error": str(e)}

        try:
            strategy_platforms = platforms or list(TARGET_ACCOUNTS.keys())
            strategies: dict = {}
            for plat in strategy_platforms:
                try:
                    strategy = self.run_strategy(platform=plat)
                    strategies[plat] = {
                        "n_recommendations": len(strategy.recommendations),
                        "recommendations": [
                            {"title": r.title, "confidence": r.confidence}
                            for r in strategy.recommendations
                        ],
                    }
                except Exception as e:
                    logger.error("strategy_platform_failed", platform=plat, error=str(e))
                    strategies[plat] = {"error": str(e)}
            results["strategy"] = strategies
        except Exception as e:
            logger.error("strategy_step_failed", error=str(e))
            results["strategy"] = {"error": str(e)}

        logger.info("pipeline_completed", results=results)
        return results
