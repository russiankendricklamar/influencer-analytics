import os
import tempfile
import time
from datetime import datetime

import requests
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

from influencer_analytics.pipeline.accounts import get_target_accounts, get_username_niche

logger = structlog.get_logger()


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
        niches: list[str] | None = None,
    ) -> dict:
        target_accounts = get_target_accounts(niches=niches)
        platforms = platforms or list(target_accounts.keys())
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

            for username in target_accounts.get(platform, []):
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

                    niche = get_username_niche(platform, username)
                    account = account_repo.upsert(
                        account_info, account_type=account_type, niche=niche,
                    )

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

    @staticmethod
    def _derive_content_category(topics: dict | None) -> str | None:
        """Derive content_category from the highest-scoring topic."""
        if not topics:
            return None
        # Filter out non-topic keys like sound_trending_score
        topic_scores = {
            k: v for k, v in topics.items()
            if isinstance(v, (int, float)) and k != "sound_trending_score"
        }
        if not topic_scores:
            return None
        return max(topic_scores, key=lambda k: topic_scores[k])

    def _init_nlp_analyzers(self) -> tuple:
        """Initialize NLP analyzers, returning (sentiment, emoji, caption_or_None)."""
        sentiment_analyzer = SentimentAnalyzer()
        emoji_analyzer = EmojiAnalyzer()

        caption_analyzer = None
        try:
            from influencer_analytics.analyzers.nlp.caption_analyzer import CaptionAnalyzer
            caption_analyzer = CaptionAnalyzer(self._settings.spacy_model)
        except Exception as e:
            logger.warning("caption_analyzer_init_failed", error=str(e))

        return sentiment_analyzer, emoji_analyzer, caption_analyzer

    def _analyze_post_nlp(
        self,
        post,
        sentiment_analyzer: SentimentAnalyzer,
        emoji_analyzer: EmojiAnalyzer,
        caption_analyzer,
    ) -> dict:
        """Run NLP analysis on a single post, returning analysis fields."""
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
                topics = caption_result.get("topics", {})
                analysis_data["topics"] = topics
                analysis_data["content_category"] = self._derive_content_category(topics)

        return analysis_data

    def run_analysis(self) -> dict:
        session = get_session()
        try:
            post_repo = PostRepository(session)
            analysis_repo = AnalysisRepository(session)

            sentiment_analyzer, emoji_analyzer, caption_analyzer = self._init_nlp_analyzers()

            # --- Step 1: Analyze new posts (no PostAnalysis record) ---
            unanalyzed = post_repo.find_unanalyzed(limit=500)
            logger.info("analyzing_new_posts", count=len(unanalyzed))

            new_analyzed = 0
            for post in unanalyzed:
                try:
                    analysis_data = self._analyze_post_nlp(
                        post, sentiment_analyzer, emoji_analyzer, caption_analyzer,
                    )
                    analysis_repo.upsert(post.id, analysis_data)
                    new_analyzed += 1
                except Exception as e:
                    logger.error("analysis_failed", post_id=str(post.id), error=str(e))

            # --- Step 2: Backfill posts with missing NLP fields ---
            incomplete = post_repo.find_with_missing_nlp(limit=500)
            logger.info("backfilling_nlp", count=len(incomplete))

            backfilled = 0
            for post in incomplete:
                try:
                    existing = analysis_repo.find_by_post_id(post.id)
                    if existing is None:
                        continue

                    fields: dict = {}

                    if existing.sentiment_score is None and post.caption:
                        sentiment = sentiment_analyzer.analyze(post.caption)
                        fields["sentiment_score"] = sentiment["sentiment_score"]
                        fields["sentiment_label"] = sentiment["sentiment_label"]

                    if existing.topics is None and post.caption and caption_analyzer:
                        caption_result = caption_analyzer.analyze(post.caption)
                        topics = caption_result.get("topics", {})
                        fields["topics"] = topics
                        fields["content_category"] = self._derive_content_category(topics)
                        if existing.question_count is None:
                            fields["question_count"] = caption_result["question_count"]
                        if existing.cta_detected is None:
                            fields["cta_detected"] = caption_result["cta_detected"]

                    if existing.content_category is None and existing.topics:
                        fields["content_category"] = self._derive_content_category(
                            existing.topics,
                        )

                    if existing.emoji_count is None and post.caption:
                        emoji_result = emoji_analyzer.analyze(post.caption)
                        fields["emoji_count"] = emoji_result["emoji_count"]

                    if existing.caption_length is None and post.caption:
                        fields["caption_length"] = len(post.caption)

                    if fields:
                        analysis_repo.update_fields(post.id, fields)
                        backfilled += 1

                except Exception as e:
                    logger.error("backfill_failed", post_id=str(post.id), error=str(e))

            # --- Step 3: Update sound trending scores ---
            sound_updated = 0
            try:
                from influencer_analytics.analyzers.sound_analyzer import SoundAnalyzer
                sound_analyzer = SoundAnalyzer()
                sound_updated = sound_analyzer.update_post_analysis(session)
            except Exception as e:
                logger.error("sound_analysis_failed", error=str(e))

            return {
                "new_analyzed": new_analyzed,
                "backfilled": backfilled,
                "sound_updated": sound_updated,
                "total_unanalyzed": len(unanalyzed),
            }
        finally:
            session.close()

    @staticmethod
    def _get_thumbnail_url(post) -> str | None:
        """Extract the best thumbnail URL from a post.

        For TikTok videos, prefer thumbnail from platform_metadata.
        Falls back to media_urls[0].
        """
        meta = post.platform_metadata or {}

        # TikTok stores thumbnail in metadata
        thumb = meta.get("thumbnail") or meta.get("thumbnail_url")
        if thumb:
            return thumb

        # Fall back to first media URL
        urls = post.media_urls or []
        if urls:
            return urls[0]

        return None

    @staticmethod
    def _download_thumbnail(url: str) -> str | None:
        """Download image to a temp file, return path or None."""
        try:
            resp = requests.get(url, timeout=30, stream=True)
            resp.raise_for_status()

            content_type = resp.headers.get("Content-Type", "")
            if content_type and not content_type.startswith("image/"):
                logger.debug("thumbnail_not_image", url=url[:100], content_type=content_type)
                return None

            suffix = ".jpg"
            for ext in (".png", ".webp", ".jpeg"):
                if ext in url.lower():
                    suffix = ext
                    break

            fd, path = tempfile.mkstemp(suffix=suffix, prefix="ia_thumb_")
            with os.fdopen(fd, "wb") as f:
                for chunk in resp.iter_content(chunk_size=8192):
                    f.write(chunk)
            return path
        except Exception as e:
            logger.debug("thumbnail_download_failed", url=url[:100], error=str(e))
            return None

    def run_visual_analysis(self, limit: int = 500) -> dict:
        """Phase 3: Analyze visual properties of post thumbnails.

        Downloads thumbnails to /tmp, runs ColorAnalyzer + StyleClassifier +
        ImageEmbedder, then removes temp files.
        """
        import numpy as np

        session = get_session()
        try:
            post_repo = PostRepository(session)
            analysis_repo = AnalysisRepository(session)

            posts = post_repo.find_with_missing_visual(limit=limit)
            logger.info("visual_analysis_starting", count=len(posts))

            if not posts:
                return {"analyzed": 0, "total_missing": 0}

            # Initialize analyzers (share CLIP model between style + embedder)
            from influencer_analytics.analyzers.vision.color_analyzer import ColorAnalyzer
            color_analyzer = ColorAnalyzer()

            clip_model = None
            clip_processor = None
            style_classifier = None
            embedder = None
            try:
                from transformers import CLIPModel, CLIPProcessor
                clip_model = CLIPModel.from_pretrained(self._settings.clip_model_name)
                clip_processor = CLIPProcessor.from_pretrained(self._settings.clip_model_name)

                from influencer_analytics.analyzers.vision.style_classifier import StyleClassifier
                style_classifier = StyleClassifier(
                    model=clip_model, processor=clip_processor,
                )

                from influencer_analytics.analyzers.vision.image_embeddings import ImageEmbedder
                embedder = ImageEmbedder(
                    model=clip_model, processor=clip_processor,
                )
            except Exception as e:
                logger.warning("clip_init_failed", error=str(e))

            analyzed = 0
            for post in posts:
                thumb_path = None
                try:
                    url = self._get_thumbnail_url(post)
                    if not url:
                        continue

                    thumb_path = self._download_thumbnail(url)
                    if not thumb_path:
                        continue

                    fields: dict = {}

                    # Color analysis (no CLIP needed)
                    try:
                        color_result = color_analyzer.analyze(thumb_path)
                        fields["dominant_colors"] = color_result["dominant_colors"]
                    except Exception as e:
                        logger.debug("color_analysis_failed", post_id=str(post.id), error=str(e))

                    # Style classification (CLIP)
                    if style_classifier:
                        try:
                            style_result = style_classifier.classify(thumb_path)
                            fields["visual_style"] = style_result["visual_style"]
                            # Only set content_category if NLP didn't already set it
                            existing = analysis_repo.find_by_post_id(post.id)
                            if existing and existing.content_category is None:
                                fields["content_category"] = (
                                    style_result["visual_style"]
                                    .replace(" photo", "")
                                    .replace(" ", "_")
                                )
                        except Exception as e:
                            logger.debug("style_classification_failed", post_id=str(post.id), error=str(e))

                    # CLIP embedding
                    if embedder:
                        try:
                            embedding = embedder.embed(thumb_path)
                            fields["image_embedding"] = embedding.astype(np.float32).tobytes()
                        except Exception as e:
                            logger.debug("embedding_failed", post_id=str(post.id), error=str(e))

                    if fields:
                        analysis_repo.update_fields(post.id, fields)
                        analyzed += 1

                except Exception as e:
                    logger.error(
                        "visual_analysis_failed",
                        post_id=str(post.id),
                        error=str(e),
                    )
                finally:
                    if thumb_path and os.path.exists(thumb_path):
                        os.unlink(thumb_path)

            return {"analyzed": analyzed, "total_missing": len(posts)}
        finally:
            session.close()

    def run_prediction(
        self, tune: bool = False, per_platform: bool = True,
    ) -> dict:
        from influencer_analytics.analyzers.engagement.feature_engineering import FeatureEngineer
        from influencer_analytics.analyzers.engagement.predictor import EngagementPredictor

        session = get_session()
        try:
            feature_engineer = FeatureEngineer()
            df, pca = feature_engineer.build_feature_matrix(session)

            if df.empty:
                return {"error": "No data available for training"}

            models_dir = self._settings.project_root / self._settings.models_dir

            if not per_platform:
                # Single model for all platforms (legacy behavior)
                train_df = df.drop(columns=["_platform_raw"], errors="ignore")
                predictor = EngagementPredictor()
                results = predictor.tune_and_train(train_df) if tune else predictor.train(train_df)
                predictor.save(models_dir / "engagement_model.joblib", pca=pca)
                return results

            # Per-platform models using _platform_raw metadata column
            all_results: dict = {}

            if "_platform_raw" not in df.columns:
                # No platform data available — train single model
                predictor = EngagementPredictor()
                results = predictor.tune_and_train(df) if tune else predictor.train(df)
                predictor.save(models_dir / "engagement_model.joblib", pca=pca)
                return results

            unique_platforms = df["_platform_raw"].unique().tolist()
            platform_cols = [c for c in df.columns if c.startswith("platform_")]

            for plat in unique_platforms:
                mask = df["_platform_raw"] == plat
                plat_df = df[mask].drop(
                    columns=["_platform_raw"] + platform_cols, errors="ignore",
                )

                if len(plat_df) < 30:
                    logger.warning(
                        "platform_too_few_samples",
                        platform=plat,
                        n_samples=len(plat_df),
                    )
                    all_results[plat] = {"skipped": True, "n_samples": len(plat_df)}
                    continue

                predictor = EngagementPredictor()
                results = predictor.tune_and_train(plat_df) if tune else predictor.train(plat_df)
                predictor.save(
                    models_dir / f"engagement_model_{plat}.joblib", pca=pca,
                )
                all_results[plat] = results

            # Also train a combined model as fallback
            combined_df = df.drop(columns=["_platform_raw"], errors="ignore")
            combined_predictor = EngagementPredictor()
            combined_results = (
                combined_predictor.tune_and_train(combined_df) if tune
                else combined_predictor.train(combined_df)
            )
            combined_predictor.save(models_dir / "engagement_model.joblib", pca=pca)
            all_results["combined"] = combined_results

            return all_results
        finally:
            session.close()

    def run_trend_analysis(self, platform: str | None = None) -> dict:
        """Run trend detection on engagement data using Prophet/simple fallback."""
        from influencer_analytics.analyzers.temporal.trend_detector import TrendDetector

        session = get_session()
        try:
            post_repo = PostRepository(session)
            df = post_repo.get_posts_dataframe(platform=platform)

            if df.empty:
                return {"error": "No posts available for trend analysis"}

            detector = TrendDetector()
            result = detector.detect_engagement_trend(df)
            logger.info("trend_analysis_completed", platform=platform or "all", **{
                k: v for k, v in result.items() if k != "forecast_30d"
            })
            return result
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
        niches: list[str] | None = None,
    ) -> dict:
        results: dict = {}

        logger.info("pipeline_started")

        results["collection"] = self.run_collection(
            platforms=platforms, max_posts=max_posts, niches=niches,
        )

        try:
            results["analysis"] = self.run_analysis()
        except Exception as e:
            logger.error("analysis_step_failed", error=str(e))
            results["analysis"] = {"error": str(e)}

        try:
            results["visual_analysis"] = self.run_visual_analysis()
        except Exception as e:
            logger.error("visual_analysis_step_failed", error=str(e))
            results["visual_analysis"] = {"error": str(e)}

        try:
            results["prediction"] = self.run_prediction()
        except Exception as e:
            logger.error("prediction_step_failed", error=str(e))
            results["prediction"] = {"error": str(e)}

        try:
            results["trend"] = self.run_trend_analysis()
        except Exception as e:
            logger.error("trend_step_failed", error=str(e))
            results["trend"] = {"error": str(e)}

        try:
            target_accounts = get_target_accounts(niches=niches)
            strategy_platforms = platforms or list(target_accounts.keys())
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
