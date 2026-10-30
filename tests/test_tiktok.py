import json
from pathlib import Path

import pytest

from reloved_engine.jobs import JobError, create_daily_job, load_job, review_post
from reloved_engine.tiktok import (
    TikTokPublisher,
    TikTokPublishError,
    TikTokTokenManager,
    publish_tiktok_post,
    upload_tiktok_draft,
)


class Response:
    def __init__(self, payload):
        self.payload = payload

    def json(self):
        return self.payload

    def raise_for_status(self):
        return None


class Session:
    def __init__(self, responses):
        self.responses = list(responses)
        self.posts = []
        self.puts = []

    def post(self, url, **kwargs):
        self.posts.append((url, kwargs))
        return Response(self.responses.pop(0))

    def put(self, url, **kwargs):
        self.puts.append((url, kwargs))
        return Response({})


def creator_payload(username="relovedgiveandfind"):
    return {
        "data": {
            "creator_username": username,
            "privacy_level_options": ["PUBLIC_TO_EVERYONE", "SELF_ONLY"],
            "comment_disabled": False,
            "duet_disabled": False,
            "stitch_disabled": False,
            "max_video_post_duration_sec": 180,
        },
        "error": {"code": "ok", "message": ""},
    }


def test_tiktok_direct_post_uploads_video_and_checks_status(tmp_path):
    video = tmp_path / "reel.mp4"
    video.write_bytes(b"video-content")
    session = Session(
        [
            creator_payload(),
            {
                "data": {
                    "publish_id": "publish-1",
                    "upload_url": "https://upload.example.test/video",
                },
                "error": {"code": "ok", "message": ""},
            },
            {
                "data": {
                    "status": "PUBLISH_COMPLETE",
                    "publicaly_available_post_id": [123],
                },
                "error": {"code": "ok", "message": ""},
            },
        ]
    )
    publisher = TikTokPublisher("secret-token", session=session, poll_interval=0)

    result = publisher.publish_video(
        video,
        "Milton Keynes #ReLoved",
        "PUBLIC_TO_EVERYONE",
        duration_seconds=12,
    )

    assert result["publish_id"] == "publish-1"
    assert result["status"] == "PUBLISH_COMPLETE"
    assert len(session.puts) == 1
    _, upload = session.puts[0]
    assert upload["data"] == b"video-content"
    assert upload["headers"]["Content-Range"] == "bytes 0-12/13"
    init = session.posts[1][1]["json"]
    assert init["source_info"] == {
        "source": "FILE_UPLOAD",
        "video_size": 13,
        "chunk_size": 13,
        "total_chunk_count": 1,
    }
    assert init["post_info"]["is_aigc"] is True
    assert init["post_info"]["brand_organic_toggle"] is True


def test_tiktok_uploads_reviewable_draft(tmp_path):
    video = tmp_path / "reel.mp4"
    video.write_bytes(b"video-content")
    session = Session(
        [
            creator_payload(),
            {
                "data": {
                    "publish_id": "draft-1",
                    "upload_url": "https://upload.example.test/video",
                },
                "error": {"code": "ok", "message": ""},
            },
            {
                "data": {"status": "SEND_TO_USER_INBOX"},
                "error": {"code": "ok", "message": ""},
            },
        ]
    )
    publisher = TikTokPublisher("secret-token", session=session, poll_interval=0)

    result = publisher.upload_video_draft(video)

    assert result["publish_id"] == "draft-1"
    assert result["status"] == "SEND_TO_USER_INBOX"
    assert session.posts[1][0].endswith("/v2/post/publish/inbox/video/init/")
    assert "post_info" not in session.posts[1][1]["json"]
    assert len(session.puts) == 1


def test_tiktok_api_error_includes_machine_code():
    session = Session(
        [
            {
                "data": {},
                "error": {
                    "code": "unaudited_client_can_only_post_to_private_accounts",
                    "message": "Review integration guidelines",
                    "log_id": "log-1",
                },
            }
        ]
    )
    publisher = TikTokPublisher("secret-token", session=session)

    with pytest.raises(
        TikTokPublishError,
        match="unaudited_client_can_only_post_to_private_accounts",
    ):
        publisher.creator_info()


def test_tiktok_draft_receipt_is_idempotent(tmp_path):
    job_file = create_daily_job(tmp_path / "jobs", "2026-10-09", seed=1)
    post_id = load_job(job_file)["posts"][0]["id"]
    review_post(job_file, post_id, "APPROVED", "test")
    video = Path(job_file).parent / "assets" / post_id / "reel" / "reel.mp4"
    video.parent.mkdir(parents=True)
    video.write_bytes(b"video")

    class Publisher:
        def upload_video_draft(self, *args, **kwargs):
            return {
                "publish_id": "draft-1",
                "status": "SEND_TO_USER_INBOX",
                "publicly_available_post_ids": [],
                "creator_username": "relovedgiveandfind",
            }

    receipt = upload_tiktok_draft(job_file, post_id, Publisher())
    assert receipt["delivery_mode"] == "UPLOAD_DRAFT"
    from reloved_engine.instagram import build_caption

    assert receipt["caption"] == build_caption(job_file, post_id)
    saved_receipt = json.loads((video.parent.parent / "tiktok_publication.json").read_text())
    assert saved_receipt["caption"] == receipt["caption"]

    with pytest.raises(JobError, match="already recorded"):
        upload_tiktok_draft(job_file, post_id, Publisher())


def test_tiktok_refuses_token_for_another_profile(tmp_path):
    video = tmp_path / "reel.mp4"
    video.write_bytes(b"video")
    publisher = TikTokPublisher("secret-token", session=Session([creator_payload("someone_else")]))

    with pytest.raises(TikTokPublishError, match="expected @relovedgiveandfind"):
        publisher.publish_video(video, "title", "PUBLIC_TO_EVERYONE", duration_seconds=12)


def test_tiktok_receipt_is_idempotent(tmp_path):
    job_file = create_daily_job(tmp_path / "jobs", "2026-10-08", seed=1)
    post_id = load_job(job_file)["posts"][0]["id"]
    review_post(job_file, post_id, "APPROVED", "test")
    video = Path(job_file).parent / "assets" / post_id / "reel" / "reel.mp4"
    video.parent.mkdir(parents=True)
    video.write_bytes(b"video")

    class Publisher:
        def publish_video(self, *args, **kwargs):
            return {
                "publish_id": "publish-1",
                "status": "PROCESSING_UPLOAD",
                "publicly_available_post_ids": [],
                "creator_username": "relovedgiveandfind",
            }

    receipt = publish_tiktok_post(
        job_file,
        post_id,
        Publisher(),
        "SELF_ONLY",
        duration_seconds=12,
    )
    saved = json.loads(
        (video.parent.parent / "tiktok_publication.json").read_text(encoding="utf-8")
    )
    assert saved == receipt
    assert saved["publish_id"] == "publish-1"

    with pytest.raises(JobError, match="already recorded"):
        publish_tiktok_post(
            job_file,
            post_id,
            Publisher(),
            "SELF_ONLY",
            duration_seconds=12,
        )


def test_tiktok_token_manager_refreshes_and_persists_rotated_token(tmp_path, monkeypatch):
    token_path = tmp_path / "private" / "tiktok-token.json"
    session = Session(
        [
            {
                "access_token": "fresh-access",
                "refresh_token": "rotated-refresh",
                "expires_in": 86400,
                "open_id": "creator-open-id",
                "scope": "user.info.basic,video.publish",
            }
        ]
    )
    monkeypatch.setattr("reloved_engine.tiktok.time.time", lambda: 1_000_000)

    manager = TikTokTokenManager(
        "client-key",
        "client-secret",
        "initial-refresh",
        token_path=token_path,
        session=session,
    )

    assert manager.access_token() == "fresh-access"
    saved = json.loads(token_path.read_text(encoding="utf-8"))
    assert saved["refresh_token"] == "rotated-refresh"
    assert saved["expires_at"] == 1_086_400
    assert token_path.stat().st_mode & 0o777 == 0o600
    assert session.posts[0][1]["data"]["grant_type"] == "refresh_token"


def test_tiktok_token_manager_reuses_unexpired_cache(tmp_path, monkeypatch):
    token_path = tmp_path / "tiktok-token.json"
    token_path.write_text(
        json.dumps(
            {
                "access_token": "cached-access",
                "refresh_token": "cached-refresh",
                "expires_at": 2_000_000,
            }
        ),
        encoding="utf-8",
    )
    session = Session([])
    monkeypatch.setattr("reloved_engine.tiktok.time.time", lambda: 1_000_000)

    manager = TikTokTokenManager(
        "client-key",
        "client-secret",
        "initial-refresh",
        token_path=token_path,
        session=session,
    )

    assert manager.access_token() == "cached-access"
    assert session.posts == []
