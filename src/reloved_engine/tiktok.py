"""TikTok Content Posting API client for approved daily Reel videos."""

from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Protocol, cast
from uuid import uuid4

import requests  # type: ignore[import-untyped]

from reloved_engine.instagram import build_caption
from reloved_engine.jobs import JobError
from reloved_engine.reel import reel_video_path

DEFAULT_API_ROOT = "https://open.tiktokapis.com"
DEFAULT_TOKEN_PATH = Path.home() / ".config" / "reloved-social-engine" / "tiktok-token.json"
MAX_CHUNK_SIZE = 64 * 1024 * 1024
MAX_VIDEO_SIZE = 4 * 1024 * 1024 * 1024
FINAL_STATUSES = {"PUBLISH_COMPLETE", "FAILED"}


class TikTokPublishError(RuntimeError):
    """Raised when TikTok rejects or cannot complete a publishing operation."""


class _Response(Protocol):
    def raise_for_status(self) -> None: ...

    def json(self) -> Any: ...


class _Session(Protocol):
    def post(self, url: str, **kwargs: Any) -> _Response: ...

    def put(self, url: str, **kwargs: Any) -> _Response: ...


class TikTokTokenManager:
    """Refresh and persist the user token used by unattended daily publishing."""

    def __init__(
        self,
        client_key: str,
        client_secret: str,
        refresh_token: str,
        *,
        token_path: str | Path = DEFAULT_TOKEN_PATH,
        api_root: str = DEFAULT_API_ROOT,
        session: _Session | None = None,
    ) -> None:
        for name, value in {
            "TIKTOK_CLIENT_KEY": client_key,
            "TIKTOK_CLIENT_SECRET": client_secret,
            "TIKTOK_REFRESH_TOKEN": refresh_token,
        }.items():
            if not value.strip():
                raise JobError(f"{name} is required for automatic TikTok token refresh")
        self.client_key = client_key.strip()
        self.client_secret = client_secret.strip()
        self.refresh_token = refresh_token.strip()
        self.token_path = Path(token_path).expanduser()
        self.api_root = api_root.rstrip("/")
        self.session = session or requests.Session()

    def access_token(self) -> str:
        """Return a cached token when valid, otherwise refresh and rotate it."""
        cached = self._read_cache()
        now = int(time.time())
        if cached and cached.get("expires_at", 0) > now + 15 * 60:
            token = cached.get("access_token")
            if isinstance(token, str) and token:
                return token
        refresh_token = (
            cached.get("refresh_token")
            if cached and isinstance(cached.get("refresh_token"), str)
            else self.refresh_token
        )
        try:
            response = self.session.post(
                f"{self.api_root}/v2/oauth/token/",
                data={
                    "client_key": self.client_key,
                    "client_secret": self.client_secret,
                    "grant_type": "refresh_token",
                    "refresh_token": refresh_token,
                },
                headers={
                    "Content-Type": "application/x-www-form-urlencoded",
                    "Cache-Control": "no-cache",
                },
                timeout=30,
            )
            payload = response.json()
            response.raise_for_status()
        except (requests.RequestException, ValueError) as error:
            raise TikTokPublishError("TikTok token refresh request failed") from error
        if not isinstance(payload, dict) or payload.get("error"):
            detail = payload.get("error_description") if isinstance(payload, dict) else None
            raise TikTokPublishError(f"TikTok token refresh failed: {detail or 'unknown error'}")
        access_token = payload.get("access_token")
        rotated_refresh = payload.get("refresh_token")
        expires_in = payload.get("expires_in")
        if not isinstance(access_token, str) or not access_token:
            raise TikTokPublishError("TikTok token refresh returned no access token")
        if not isinstance(rotated_refresh, str) or not rotated_refresh:
            raise TikTokPublishError("TikTok token refresh returned no refresh token")
        if not isinstance(expires_in, int) or expires_in <= 0:
            raise TikTokPublishError("TikTok token refresh returned an invalid expiry")
        self._write_cache(
            {
                "access_token": access_token,
                "refresh_token": rotated_refresh,
                "expires_at": now + expires_in,
                "open_id": payload.get("open_id"),
                "scope": payload.get("scope"),
            }
        )
        return access_token

    def _read_cache(self) -> dict[str, Any] | None:
        if not self.token_path.is_file():
            return None
        try:
            payload = json.loads(self.token_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            raise TikTokPublishError(
                f"Cannot read TikTok token cache: {self.token_path}"
            ) from error
        return payload if isinstance(payload, dict) else None

    def _write_cache(self, payload: dict[str, Any]) -> None:
        _atomic_write(self.token_path, payload)
        self.token_path.chmod(0o600)


def publication_receipt_path(job_file: str | Path, post_id: str) -> Path:
    return Path(job_file).parent / "assets" / post_id / "tiktok_publication.json"


class TikTokPublisher:
    """Client for TikTok's draft-upload and explicitly confirmed Direct Post flows."""

    def __init__(
        self,
        access_token: str,
        *,
        expected_username: str = "relovedgiveandfind",
        api_root: str = DEFAULT_API_ROOT,
        session: _Session | None = None,
        poll_interval: float = 5.0,
        max_status_checks: int = 60,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        if not access_token.strip():
            raise JobError("TIKTOK_ACCESS_TOKEN is required")
        if not expected_username.strip():
            raise JobError("TIKTOK_EXPECTED_USERNAME is required")
        self.access_token = access_token.strip()
        self.expected_username = expected_username.strip().lstrip("@").lower()
        self.api_root = api_root.rstrip("/")
        self.session = session or requests.Session()
        self.poll_interval = poll_interval
        self.max_status_checks = max_status_checks
        self.sleep = sleep

    def creator_info(self) -> dict[str, Any]:
        """Fetch the latest creator permissions required before every Direct Post."""
        data = self._post_json("/v2/post/publish/creator_info/query/", {})
        username = data.get("creator_username")
        if not isinstance(username, str) or username.lower().lstrip("@") != self.expected_username:
            actual = (
                f"@{username}" if isinstance(username, str) and username else "an unknown account"
            )
            raise TikTokPublishError(
                f"TikTok token is authorized for {actual}, expected @{self.expected_username}"
            )
        return data

    def publish_video(
        self,
        video_path: str | Path,
        title: str,
        privacy_level: str,
        *,
        duration_seconds: float,
        allow_comment: bool = False,
        allow_duet: bool = False,
        allow_stitch: bool = False,
        brand_organic: bool = True,
        branded_content: bool = False,
        is_aigc: bool = True,
    ) -> dict[str, Any]:
        """Validate creator settings, upload an MP4, and return its publishing state."""
        path = Path(video_path)
        if not path.is_file() or path.suffix.lower() != ".mp4":
            raise JobError(f"TikTok video must be an existing MP4: {path}")
        size = path.stat().st_size
        if size <= 0 or size > MAX_VIDEO_SIZE:
            raise JobError("TikTok video size must be between 1 byte and 4 GiB")
        if len(title.encode("utf-16-le")) // 2 > 2200:
            raise JobError("TikTok title must be at most 2200 UTF-16 code units")

        creator = self.creator_info()
        options = creator.get("privacy_level_options")
        if not isinstance(options, list) or privacy_level not in options:
            raise JobError(
                f"TikTok privacy level {privacy_level!r} is not available for this creator"
            )
        maximum_duration = creator.get("max_video_post_duration_sec")
        if not isinstance(maximum_duration, int) or duration_seconds > maximum_duration:
            raise JobError(
                f"TikTok video duration {duration_seconds:g}s exceeds the creator limit "
                f"of {maximum_duration!r}s"
            )
        if allow_comment and creator.get("comment_disabled") is True:
            raise JobError("TikTok comments are disabled for this creator")
        if allow_duet and creator.get("duet_disabled") is True:
            raise JobError("TikTok Duet is disabled for this creator")
        if allow_stitch and creator.get("stitch_disabled") is True:
            raise JobError("TikTok Stitch is disabled for this creator")
        if branded_content and privacy_level == "SELF_ONLY":
            raise JobError("TikTok branded content cannot use SELF_ONLY privacy")

        chunk_size, chunk_count = _chunk_plan(size)
        initialized = self._post_json(
            "/v2/post/publish/video/init/",
            {
                "post_info": {
                    "title": title,
                    "privacy_level": privacy_level,
                    "disable_comment": not allow_comment,
                    "disable_duet": not allow_duet,
                    "disable_stitch": not allow_stitch,
                    "brand_content_toggle": branded_content,
                    "brand_organic_toggle": brand_organic,
                    "is_aigc": is_aigc,
                },
                "source_info": {
                    "source": "FILE_UPLOAD",
                    "video_size": size,
                    "chunk_size": chunk_size,
                    "total_chunk_count": chunk_count,
                },
            },
        )
        publish_id = initialized.get("publish_id")
        upload_url = initialized.get("upload_url")
        if not isinstance(publish_id, str) or not publish_id:
            raise TikTokPublishError("TikTok did not return a publish_id")
        if not isinstance(upload_url, str) or not upload_url.startswith("https://"):
            raise TikTokPublishError("TikTok did not return a valid upload URL")

        self._upload(path, upload_url, size, chunk_size, chunk_count)
        status = self._wait_for_status(publish_id)
        if status.get("status") == "FAILED":
            reason = status.get("fail_reason") or "unknown reason"
            raise TikTokPublishError(f"TikTok post {publish_id} failed: {reason}")
        return {
            "publish_id": publish_id,
            "status": status.get("status", "PROCESSING_UPLOAD"),
            "publicly_available_post_ids": status.get("publicaly_available_post_id", []),
            "creator_username": creator["creator_username"],
        }

    def upload_video_draft(self, video_path: str | Path) -> dict[str, Any]:
        """Upload an MP4 to the creator's TikTok inbox for review and posting."""
        path = Path(video_path)
        if not path.is_file() or path.suffix.lower() != ".mp4":
            raise JobError(f"TikTok video must be an existing MP4: {path}")
        size = path.stat().st_size
        if size <= 0 or size > MAX_VIDEO_SIZE:
            raise JobError("TikTok video size must be between 1 byte and 4 GiB")

        creator = self.creator_info()
        chunk_size, chunk_count = _chunk_plan(size)
        initialized = self._post_json(
            "/v2/post/publish/inbox/video/init/",
            {
                "source_info": {
                    "source": "FILE_UPLOAD",
                    "video_size": size,
                    "chunk_size": chunk_size,
                    "total_chunk_count": chunk_count,
                }
            },
        )
        publish_id = initialized.get("publish_id")
        upload_url = initialized.get("upload_url")
        if not isinstance(publish_id, str) or not publish_id:
            raise TikTokPublishError("TikTok did not return a draft upload publish_id")
        if not isinstance(upload_url, str) or not upload_url.startswith("https://"):
            raise TikTokPublishError("TikTok did not return a valid draft upload URL")

        self._upload(path, upload_url, size, chunk_size, chunk_count)
        status = self._wait_for_status(
            publish_id, {"SEND_TO_USER_INBOX", "PUBLISH_COMPLETE", "FAILED"}
        )
        if status.get("status") == "FAILED":
            reason = status.get("fail_reason") or "unknown reason"
            raise TikTokPublishError(f"TikTok draft {publish_id} failed: {reason}")
        return {
            "publish_id": publish_id,
            "status": status.get("status", "PROCESSING_UPLOAD"),
            "publicly_available_post_ids": status.get("publicaly_available_post_id", []),
            "creator_username": creator["creator_username"],
        }

    def _upload(
        self, path: Path, upload_url: str, size: int, chunk_size: int, chunk_count: int
    ) -> None:
        offset = 0
        with path.open("rb") as video:
            for index in range(chunk_count):
                remaining = size - offset
                length = remaining if index + 1 == chunk_count else min(chunk_size, remaining)
                chunk = video.read(length)
                if len(chunk) != length:
                    raise TikTokPublishError(
                        "Could not read the complete TikTok video upload chunk"
                    )
                headers = {
                    "Content-Type": "video/mp4",
                    "Content-Length": str(length),
                    "Content-Range": f"bytes {offset}-{offset + length - 1}/{size}",
                }
                try:
                    response = self.session.put(
                        upload_url, data=chunk, headers=headers, timeout=120
                    )
                    response.raise_for_status()
                except requests.RequestException as error:
                    raise TikTokPublishError(
                        f"TikTok video upload failed: {self._redact(error)}"
                    ) from error
                offset += length

    def _wait_for_status(
        self, publish_id: str, final_statuses: set[str] = FINAL_STATUSES
    ) -> dict[str, Any]:
        latest: dict[str, Any] = {"status": "PROCESSING_UPLOAD"}
        for attempt in range(self.max_status_checks):
            latest = self._post_json("/v2/post/publish/status/fetch/", {"publish_id": publish_id})
            if latest.get("status") in final_statuses:
                return latest
            if attempt + 1 < self.max_status_checks:
                self.sleep(self.poll_interval)
        return latest

    def _post_json(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        headers = {
            "Authorization": f"Bearer {self.access_token}",
            "Content-Type": "application/json; charset=UTF-8",
        }
        try:
            response = self.session.post(
                f"{self.api_root}{path}", json=payload, headers=headers, timeout=30
            )
            body = response.json()
        except (requests.RequestException, ValueError) as error:
            raise TikTokPublishError(f"TikTok API request failed: {self._redact(error)}") from error
        if not isinstance(body, dict):
            raise TikTokPublishError("TikTok API returned an invalid response")
        error_payload = body.get("error")
        if isinstance(error_payload, dict) and error_payload.get("code") != "ok":
            code = str(error_payload.get("code") or "unknown_error")
            message = str(error_payload.get("message") or code)
            log_id = error_payload.get("log_id") or error_payload.get("logid")
            suffix = f" (log {log_id})" if log_id else ""
            raise TikTokPublishError(
                f"TikTok API rejected the request [{code}]: {self._redact(message)}{suffix}"
            )
        try:
            response.raise_for_status()
        except requests.RequestException as error:
            raise TikTokPublishError(f"TikTok API request failed: {self._redact(error)}") from error
        data = body.get("data")
        if not isinstance(data, dict):
            raise TikTokPublishError("TikTok API returned no data object")
        return cast(dict[str, Any], data)

    def _redact(self, value: object) -> str:
        return str(value).replace(self.access_token, "[REDACTED]")


def publish_tiktok_post(
    job_file: str | Path,
    post_id: str,
    publisher: TikTokPublisher,
    privacy_level: str,
    *,
    duration_seconds: float,
    allow_comment: bool = False,
    allow_duet: bool = False,
    allow_stitch: bool = False,
    brand_organic: bool = True,
    branded_content: bool = False,
    allow_republish: bool = False,
) -> dict[str, Any]:
    """Publish an approved Reel to TikTok and atomically save an idempotency receipt."""
    receipt_path = publication_receipt_path(job_file, post_id)
    if receipt_path.exists() and not allow_republish:
        raise JobError(
            f"TikTok publication already recorded at {receipt_path}; "
            "a second post must be explicitly implemented"
        )
    result = publisher.publish_video(
        reel_video_path(job_file, post_id),
        build_caption(job_file, post_id),
        privacy_level,
        duration_seconds=duration_seconds,
        allow_comment=allow_comment,
        allow_duet=allow_duet,
        allow_stitch=allow_stitch,
        brand_organic=brand_organic,
        branded_content=branded_content,
        is_aigc=True,
    )
    receipt = {
        "version": 1,
        "post_id": post_id,
        "creator_username": result["creator_username"],
        "published_at": datetime.now(timezone.utc).isoformat(),
        "privacy_level": privacy_level,
        **result,
    }
    _atomic_write(receipt_path, receipt)
    return receipt


def upload_tiktok_draft(
    job_file: str | Path,
    post_id: str,
    publisher: TikTokPublisher,
    *,
    allow_republish: bool = False,
) -> dict[str, Any]:
    """Upload a Reel for creator review and save an idempotency receipt."""
    receipt_path = publication_receipt_path(job_file, post_id)
    if receipt_path.exists() and not allow_republish:
        raise JobError(
            f"TikTok delivery already recorded at {receipt_path}; "
            "a second upload must be explicitly implemented"
        )
    caption = build_caption(job_file, post_id)
    result = publisher.upload_video_draft(reel_video_path(job_file, post_id))
    receipt = {
        "version": 1,
        "post_id": post_id,
        "delivery_mode": "UPLOAD_DRAFT",
        "creator_username": result["creator_username"],
        "uploaded_at": datetime.now(timezone.utc).isoformat(),
        **result,
        "caption": caption,
    }
    _atomic_write(receipt_path, receipt)
    return receipt


def _chunk_plan(size: int) -> tuple[int, int]:
    if size <= MAX_CHUNK_SIZE:
        return size, 1
    count = size // MAX_CHUNK_SIZE
    if count > 1000:
        raise JobError("TikTok video needs more than 1000 upload chunks")
    return MAX_CHUNK_SIZE, count


def _atomic_write(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{uuid4().hex}.tmp")
    temporary.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)
