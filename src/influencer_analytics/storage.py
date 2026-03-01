"""S3-compatible storage with automatic fallback to local filesystem."""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any

import joblib
import structlog

from influencer_analytics.config import Settings, get_settings

logger = structlog.get_logger()


class StorageBackend:
    """Upload / download files to S3 or local disk."""

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()
        self._s3_enabled = bool(
            self._settings.s3_endpoint_url
            and self._settings.s3_access_key
            and self._settings.s3_secret_key
        )
        self._client: Any | None = None

    def _get_client(self) -> Any:
        if self._client is not None:
            return self._client

        import boto3

        self._client = boto3.client(
            "s3",
            endpoint_url=self._settings.s3_endpoint_url,
            aws_access_key_id=self._settings.s3_access_key,
            aws_secret_access_key=self._settings.s3_secret_key,
        )
        return self._client

    @property
    def is_s3(self) -> bool:
        return self._s3_enabled

    def upload_file(self, local_path: str, key: str) -> str:
        """Upload a local file. Returns public URL (S3) or local path (fallback)."""
        if not self._s3_enabled:
            logger.debug("storage_local_fallback", key=key, path=local_path)
            return local_path

        client = self._get_client()
        bucket = self._settings.s3_bucket
        client.upload_file(local_path, bucket, key)
        url = f"{self._settings.s3_endpoint_url}/{bucket}/{key}"
        logger.info("storage_uploaded", key=key, url=url)
        return url

    def download_file(self, key: str, local_path: str) -> None:
        """Download a file from S3 to *local_path*."""
        if not self._s3_enabled:
            logger.debug("storage_download_local_noop", key=key)
            return

        client = self._get_client()
        bucket = self._settings.s3_bucket
        client.download_file(bucket, key, local_path)
        logger.info("storage_downloaded", key=key, local_path=local_path)

    def upload_model(self, model_obj: Any, name: str) -> str:
        """Serialize *model_obj* with joblib and upload. Returns key or path."""
        if not self._s3_enabled:
            local_dir = self._settings.project_root / self._settings.models_dir
            local_dir.mkdir(parents=True, exist_ok=True)
            local_path = local_dir / name
            joblib.dump(model_obj, local_path)
            logger.info("model_saved_locally", path=str(local_path))
            return str(local_path)

        with tempfile.NamedTemporaryFile(suffix=".joblib", delete=False) as tmp:
            joblib.dump(model_obj, tmp.name)
            key = f"models/{name}"
            url = self.upload_file(tmp.name, key)

        logger.info("model_uploaded", key=key)
        return url

    def load_model(self, key: str) -> Any:
        """Download and deserialize a model."""
        if not self._s3_enabled:
            return joblib.load(key)

        with tempfile.NamedTemporaryFile(suffix=".joblib", delete=False) as tmp:
            self.download_file(key, tmp.name)
            return joblib.load(tmp.name)


def get_storage_backend(settings: Settings | None = None) -> StorageBackend:
    """Convenience factory."""
    return StorageBackend(settings)
