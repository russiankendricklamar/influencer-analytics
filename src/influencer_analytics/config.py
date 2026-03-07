from pathlib import Path
from urllib.parse import quote_plus

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_prefix="IA_",
    )

    # Database
    db_host: str = "localhost"
    db_port: int = 5432
    db_name: str = "influencer_analytics"
    db_user: str = "postgres"
    db_password: str = ""
    db_sslmode: str = ""
    database_url_override: str = ""

    @property
    def database_url(self) -> str:
        if self.database_url_override:
            return self.database_url_override
        url = (
            f"postgresql://{quote_plus(self.db_user)}:{quote_plus(self.db_password)}"
            f"@{self.db_host}:{self.db_port}/{self.db_name}"
        )
        if self.db_sslmode:
            url += f"?sslmode={self.db_sslmode}"
        return url

    # Paths
    project_root: Path = Field(
        default_factory=lambda: Path(__file__).resolve().parent.parent.parent
    )
    media_dir: Path = Field(default_factory=lambda: Path("data/media"))
    models_dir: Path = Field(default_factory=lambda: Path("models"))

    # YouTube API
    youtube_api_key: str = ""

    # Instagram (optional credentials for Instagrapi)
    ig_username: str = ""
    ig_password: str = ""
    ig_totp_seed: str = ""

    # Collection settings (general)
    max_posts_per_collection: int = 0
    collection_delay_seconds: float = 3.0
    pause_between_accounts_seconds: float = 15.0

    # Instagram-specific
    ig_delay_seconds: float = 15.0
    ig_pause_between_accounts: float = 120.0

    # Instagram rate-limit resilience
    ig_max_retries: int = 3
    ig_cooldown_seconds: float = 300.0
    ig_backoff_base: float = 2.0

    # Instagram proxy (HTTP/HTTPS or SOCKS5 URL)
    ig_proxy_url: str = ""

    # Own account usernames (for personal analytics / gap analysis)
    own_tiktok_username: str = ""
    own_ig_username: str = ""

    # S3-compatible storage (optional — falls back to local FS if empty)
    s3_endpoint_url: str = ""
    s3_bucket: str = "influencer-analytics"
    s3_access_key: str = ""
    s3_secret_key: str = ""

    # Supabase REST API (dashboard reads)
    supabase_url: str = ""
    supabase_anon_key: str = ""

    # ML settings
    clip_model_name: str = "openai/clip-vit-base-patch32"
    spacy_model: str = "en_core_web_sm"


def get_settings() -> Settings:
    return Settings()
