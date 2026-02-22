from pathlib import Path

import requests
import structlog

from influencer_analytics.config import Settings

logger = structlog.get_logger()


class MediaDownloader:
    def __init__(self, settings: Settings) -> None:
        self._base_dir = settings.project_root / settings.media_dir

    def download(
        self,
        url: str,
        platform: str,
        username: str,
        post_id: str,
        index: int = 0,
    ) -> str | None:
        extension = _guess_extension(url)
        target_dir = self._base_dir / platform / username
        target_dir.mkdir(parents=True, exist_ok=True)
        filename = f"{post_id}_{index}{extension}"
        target_path = target_dir / filename

        if target_path.exists():
            logger.debug("media_already_exists", path=str(target_path))
            return str(target_path)

        try:
            response = requests.get(url, timeout=30, stream=True)
            response.raise_for_status()

            with open(target_path, "wb") as f:
                for chunk in response.iter_content(chunk_size=8192):
                    f.write(chunk)

            logger.info(
                "media_downloaded",
                platform=platform,
                username=username,
                post_id=post_id,
                path=str(target_path),
            )
            return str(target_path)

        except Exception as e:
            logger.error(
                "media_download_failed",
                url=url,
                error=str(e),
            )
            return None


def _guess_extension(url: str) -> str:
    path = Path(url.split("?")[0])
    suffix = path.suffix.lower()
    if suffix in {".jpg", ".jpeg", ".png", ".gif", ".webp", ".mp4", ".mov"}:
        return suffix
    return ".jpg"
