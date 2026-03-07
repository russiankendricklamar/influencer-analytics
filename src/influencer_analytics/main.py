import json

import click

from influencer_analytics.config import get_settings
from influencer_analytics.logging_config import setup_logging


@click.group()
def cli() -> None:
    """AI Influencer Analytics — ML pipeline for social media pattern analysis."""
    setup_logging()


@cli.command()
@click.option("--platform", "-p", multiple=True, help="Platforms to collect from")
@click.option("--max-posts", "-n", default=100, help="Max posts per account")
def collect(platform: tuple[str, ...], max_posts: int) -> None:
    """Collect data from social media platforms."""
    from influencer_analytics.pipeline.orchestrator import PipelineOrchestrator

    settings = get_settings()
    orchestrator = PipelineOrchestrator(settings)
    result = orchestrator.run_collection(
        platforms=list(platform) if platform else None,
        max_posts=max_posts,
    )
    click.echo(json.dumps(result, indent=2, default=str))


@cli.command()
def analyze() -> None:
    """Run NLP and vision analysis on collected posts."""
    from influencer_analytics.pipeline.orchestrator import PipelineOrchestrator

    settings = get_settings()
    orchestrator = PipelineOrchestrator(settings)
    result = orchestrator.run_analysis()
    click.echo(json.dumps(result, indent=2, default=str))


@cli.command()
@click.option("--tune", is_flag=True, default=False, help="Run Optuna hyperparameter tuning")
def predict(tune: bool) -> None:
    """Train engagement prediction model."""
    from influencer_analytics.pipeline.orchestrator import PipelineOrchestrator

    settings = get_settings()
    orchestrator = PipelineOrchestrator(settings)
    result = orchestrator.run_prediction(tune=tune)
    click.echo(json.dumps(result, indent=2, default=str))


@cli.command()
@click.option("--platform", "-p", default="instagram", help="Target platform")
def strategy(platform: str) -> None:
    """Generate content strategy recommendations."""
    from influencer_analytics.pipeline.orchestrator import PipelineOrchestrator

    settings = get_settings()
    orchestrator = PipelineOrchestrator(settings)
    result = orchestrator.run_strategy(platform=platform)

    click.echo(f"\n{'='*60}")
    click.echo(f"  Content Strategy for {result.target_platform.upper()}")
    click.echo(f"{'='*60}\n")

    click.echo("RECOMMENDATIONS:")
    for i, rec in enumerate(result.recommendations, 1):
        click.echo(f"  {i}. [{rec.category}] {rec.title}")
        click.echo(f"     {rec.description}")
        click.echo(f"     Confidence: {rec.confidence:.0%}")
        click.echo()

    if result.optimal_posting_times:
        click.echo("OPTIMAL POSTING TIMES:")
        for day, hours in result.optimal_posting_times.items():
            click.echo(f"  {day}: {', '.join(f'{h}:00' for h in hours)}")
        click.echo()

    if result.recommended_hashtags:
        click.echo(f"TOP HASHTAGS: #{' #'.join(result.recommended_hashtags[:15])}")
        click.echo()

    if result.content_mix:
        click.echo("CONTENT MIX:")
        for ctype, pct in result.content_mix.items():
            click.echo(f"  {ctype}: {pct}%")
        click.echo()

    if result.benchmark_metrics:
        click.echo("BENCHMARKS:")
        for metric, value in result.benchmark_metrics.items():
            click.echo(f"  {metric}: {value}")


@cli.command()
@click.option("--platform", "-p", multiple=True, help="Platforms to run")
@click.option("--max-posts", "-n", default=None, type=int, help="Max posts per account")
def full(platform: tuple[str, ...], max_posts: int | None) -> None:
    """Run full pipeline: collect -> analyze -> predict -> strategy."""
    from influencer_analytics.pipeline.orchestrator import PipelineOrchestrator

    settings = get_settings()
    orchestrator = PipelineOrchestrator(settings)
    result = orchestrator.run_full_pipeline(
        platforms=list(platform) if platform else None,
        max_posts=max_posts,
    )
    click.echo(json.dumps(result, indent=2, default=str))


@cli.command("add-account")
@click.option("--platform", "-p", required=True, help="Platform name")
@click.option("--username", "-u", required=True, help="Account username")
@click.option(
    "--type",
    "account_type",
    type=click.Choice(["own", "competitor"]),
    default="competitor",
    help="Account type",
)
def add_account(platform: str, username: str, account_type: str) -> None:
    """Add a social media account to track."""
    from influencer_analytics.db.engine import get_session
    from influencer_analytics.db.repositories.account_repo import AccountRepository
    from influencer_analytics.collectors.base import CollectedAccount

    session = get_session()
    try:
        repo = AccountRepository(session)
        collected = CollectedAccount(
            platform=platform,
            username=username,
            display_name=username,
            follower_count=0,
            following_count=0,
            post_count=0,
            bio="",
            profile_url=f"https://{platform}.com/@{username}",
            avatar_url="",
        )
        account = repo.upsert(collected, account_type=account_type)
        click.echo(f"Added {account_type} account: @{username} on {platform} (id: {account.id})")
    finally:
        session.close()


@cli.command()
def dashboard() -> None:
    """Launch Streamlit dashboard."""
    import subprocess
    import sys

    subprocess.run(
        [sys.executable, "-m", "streamlit", "run", "src/influencer_analytics/dashboard/app.py"],
        check=True,
    )


@cli.command()
def scheduler() -> None:
    """Start the background scheduler for automated collection."""
    from influencer_analytics.scheduler.jobs import start_scheduler
    start_scheduler()


if __name__ == "__main__":
    cli()
