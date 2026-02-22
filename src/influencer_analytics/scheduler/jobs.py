import structlog
from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger

from influencer_analytics.config import get_settings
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


def prediction_job() -> None:
    logger.info("scheduled_prediction_started")
    settings = get_settings()
    orchestrator = PipelineOrchestrator(settings)
    result = orchestrator.run_prediction()
    logger.info("scheduled_prediction_finished", result=result)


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

    logger.info("scheduler_started", jobs=3)

    try:
        scheduler.start()
    except (KeyboardInterrupt, SystemExit):
        logger.info("scheduler_stopped")
