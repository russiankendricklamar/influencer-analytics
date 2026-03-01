import json
import subprocess
import time
from datetime import datetime, timedelta, timezone

import structlog
from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger
from sqlalchemy import select

from influencer_analytics.config import get_settings
from influencer_analytics.db.engine import get_session
from influencer_analytics.db.models import Account, EngagementSnapshot, Post
from influencer_analytics.logging_config import setup_logging
from influencer_analytics.pipeline.orchestrator import PipelineOrchestrator

logger = structlog.get_logger()


def collection_job() -> None:
    logger.info("scheduled_collection_started")
    settings = get_settings()
    orchestrator = PipelineOrchestrator(settings)
    result = orchestrator.run_collection()
    logger.info("scheduled_collection_finished", result=result)


def analysis_job() -> None:
    logger.info("scheduled_analysis_started")
    settings = get_settings()
    orchestrator = PipelineOrchestrator(settings)
    result = orchestrator.run_analysis()
    logger.info("scheduled_analysis_finished", result=result)

    # Run sound trending score update after analysis
    try:
        from influencer_analytics.analyzers.sound_analyzer import SoundAnalyzer

        session = get_session()
        try:
            analyzer = SoundAnalyzer()
            analyzer.update_post_analysis(session)
        finally:
            session.close()
    except Exception as e:
        logger.error("sound_analyzer_failed", error=str(e))


def prediction_job() -> None:
    logger.info("scheduled_prediction_started")
    settings = get_settings()
    orchestrator = PipelineOrchestrator(settings)
    result = orchestrator.run_prediction()
    logger.info("scheduled_prediction_finished", result=result)


def velocity_snapshot_job() -> None:
    """Fetch fresh engagement metrics for recent TikTok posts (last 72h)."""
    logger.info("velocity_snapshot_started")

    session = get_session()
    try:
        cutoff = datetime.now(tz=timezone.utc) - timedelta(hours=72)

        stmt = (
            select(Post, Account.username)
            .join(Account, Post.account_id == Account.id)
            .where(Account.platform == "tiktok")
            .where(Post.posted_at > cutoff)
            .order_by(Post.posted_at.desc())
        )
        results = session.execute(stmt).all()

        updated = 0
        for post, username in results:
            video_url = (
                f"https://www.tiktok.com/@{username}/video/{post.platform_post_id}"
            )
            try:
                proc = subprocess.run(
                    ["yt-dlp", "--dump-json", "--no-download", video_url],
                    capture_output=True,
                    text=True,
                    timeout=60,
                )
                if proc.returncode != 0 or not proc.stdout.strip():
                    logger.warning(
                        "velocity_fetch_failed",
                        post_id=post.platform_post_id,
                        username=username,
                    )
                    time.sleep(2)
                    continue

                data = json.loads(proc.stdout.strip().split("\n")[0])

                snapshot = EngagementSnapshot(
                    post_id=post.id,
                    like_count=data.get("like_count", 0) or 0,
                    comment_count=data.get("comment_count", 0) or 0,
                    share_count=data.get("repost_count", 0) or 0,
                    view_count=data.get("view_count", 0) or 0,
                    snapshot_at=datetime.now(tz=timezone.utc),
                )
                session.add(snapshot)
                session.commit()
                updated += 1

            except Exception as e:
                logger.error(
                    "velocity_snapshot_error",
                    post_id=post.platform_post_id,
                    error=str(e),
                )

            # Rate limiting: sleep 2s between requests
            time.sleep(2)

        logger.info("velocity_snapshot_finished", updated=updated, total=len(results))
    finally:
        session.close()


def start_scheduler() -> None:
    setup_logging()
    scheduler = BlockingScheduler()

    scheduler.add_job(
        collection_job,
        CronTrigger(hour="*/6"),
        id="collection",
        name="Data Collection (every 6h)",
        misfire_grace_time=3600,
    )

    scheduler.add_job(
        analysis_job,
        CronTrigger(hour="1,7,13,19", minute=30),
        id="analysis",
        name="Post Analysis (30min after collection)",
        misfire_grace_time=3600,
    )

    scheduler.add_job(
        prediction_job,
        CronTrigger(hour=3),
        id="prediction",
        name="Model Retrain (daily 3 AM)",
        misfire_grace_time=3600,
    )

    scheduler.add_job(
        velocity_snapshot_job,
        CronTrigger(minute="*/30"),
        id="velocity_snapshot",
        name="Velocity Snapshots (every 30min)",
        misfire_grace_time=900,
    )

    logger.info("scheduler_started", jobs=4)

    try:
        scheduler.start()
    except (KeyboardInterrupt, SystemExit):
        logger.info("scheduler_stopped")
