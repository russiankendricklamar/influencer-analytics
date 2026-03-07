from influencer_analytics.config import Settings


def test_default_settings() -> None:
    settings = Settings()
    assert settings.db_host == "localhost"
    assert settings.db_port == 5432
    assert settings.db_name == "influencer_analytics"
    assert settings.max_posts_per_collection == 0
    assert settings.collection_delay_seconds == 3.0
    assert settings.pause_between_accounts_seconds == 15.0
    assert settings.ig_delay_seconds == 15.0
    assert settings.ig_pause_between_accounts == 120.0
    assert settings.ig_max_retries == 3
    assert settings.ig_cooldown_seconds == 300.0
    assert settings.ig_backoff_base == 2.0


def test_database_url() -> None:
    settings = Settings(db_user="testuser", db_password="testpass", db_name="testdb")
    assert settings.database_url == "postgresql://testuser:testpass@localhost:5432/testdb"


def test_custom_settings() -> None:
    settings = Settings(
        db_host="remotehost",
        db_port=5433,
        max_posts_per_collection=50,
        spacy_model="en_core_web_lg",
    )
    assert settings.db_host == "remotehost"
    assert settings.db_port == 5433
    assert settings.max_posts_per_collection == 50
    assert settings.spacy_model == "en_core_web_lg"


def test_proxy_settings_default() -> None:
    settings = Settings()
    assert settings.ig_proxy_url == ""


def test_proxy_settings_custom() -> None:
    settings = Settings(ig_proxy_url="socks5://user:pass@proxy.example.com:1080")
    assert settings.ig_proxy_url == "socks5://user:pass@proxy.example.com:1080"
