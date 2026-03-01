"""Tests for storage.py — S3 backend with local fallback."""

import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import joblib
import pytest

from influencer_analytics.config import Settings
from influencer_analytics.storage import StorageBackend


@pytest.fixture()
def local_settings(tmp_path: Path) -> Settings:
    """Settings with no S3 config — should fall back to local storage."""
    return Settings(
        ig_username="",
        ig_password="",
        s3_endpoint_url="",
        s3_access_key="",
        s3_secret_key="",
        project_root=tmp_path,
        models_dir=Path("models"),
    )


@pytest.fixture()
def s3_settings(tmp_path: Path) -> Settings:
    """Settings with S3 config."""
    return Settings(
        ig_username="",
        ig_password="",
        s3_endpoint_url="https://s3.example.com",
        s3_access_key="AKIATEST",
        s3_secret_key="secret123",
        s3_bucket="test-bucket",
        project_root=tmp_path,
        models_dir=Path("models"),
    )


class TestLocalFallback:
    def test_fallback_to_local_if_no_s3_config(self, local_settings: Settings) -> None:
        backend = StorageBackend(local_settings)

        assert not backend.is_s3

    def test_upload_file_returns_local_path(
        self, local_settings: Settings, tmp_path: Path
    ) -> None:
        backend = StorageBackend(local_settings)

        test_file = tmp_path / "test.txt"
        test_file.write_text("hello")

        result = backend.upload_file(str(test_file), "test/test.txt")
        assert result == str(test_file)

    def test_upload_model_local(self, local_settings: Settings) -> None:
        backend = StorageBackend(local_settings)

        model_data = {"model": "fake_model", "features": ["a", "b"]}
        result = backend.upload_model(model_data, "test_model.joblib")

        assert Path(result).exists()
        loaded = joblib.load(result)
        assert loaded["model"] == "fake_model"
        assert loaded["features"] == ["a", "b"]

    def test_load_model_local(self, local_settings: Settings, tmp_path: Path) -> None:
        backend = StorageBackend(local_settings)

        model_path = tmp_path / "model.joblib"
        joblib.dump({"value": 42}, model_path)

        loaded = backend.load_model(str(model_path))
        assert loaded["value"] == 42


class TestS3Backend:
    @patch("influencer_analytics.storage.boto3")
    def test_upload_download_roundtrip(
        self, mock_boto3: MagicMock, s3_settings: Settings, tmp_path: Path
    ) -> None:
        mock_client = MagicMock()
        mock_boto3.client.return_value = mock_client

        backend = StorageBackend(s3_settings)
        assert backend.is_s3

        # Upload
        test_file = tmp_path / "data.bin"
        test_file.write_bytes(b"binary_content")

        url = backend.upload_file(str(test_file), "data/data.bin")
        assert "test-bucket" in url
        assert "data/data.bin" in url
        mock_client.upload_file.assert_called_once_with(
            str(test_file), "test-bucket", "data/data.bin"
        )

        # Download
        dest = str(tmp_path / "downloaded.bin")
        backend.download_file("data/data.bin", dest)
        mock_client.download_file.assert_called_once_with(
            "test-bucket", "data/data.bin", dest
        )

    @patch("influencer_analytics.storage.boto3")
    def test_upload_model_s3(
        self, mock_boto3: MagicMock, s3_settings: Settings
    ) -> None:
        mock_client = MagicMock()
        mock_boto3.client.return_value = mock_client

        backend = StorageBackend(s3_settings)
        result = backend.upload_model({"model": "test"}, "my_model.joblib")

        assert "models/my_model.joblib" in result
        mock_client.upload_file.assert_called_once()
