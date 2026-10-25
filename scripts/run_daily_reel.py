"""Generate a ReLoved video and independently publish it to Instagram and TikTok."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from reloved_engine.assets import generate_post_images, overlay_post_images, write_visual_plan
from reloved_engine.firebase_hosting import FirebaseHostingError, deploy_instagram_reel
from reloved_engine.image_generator import DEFAULT_IMAGE_MODEL, DEFAULT_IMAGE_QUALITY
from reloved_engine.instagram import (
    DEFAULT_GRAPH_API_VERSION,
    FACEBOOK_GRAPH_ROOT,
    InstagramPublisher,
    InstagramPublishError,
    publish_reel_post,
    reel_publication_receipt_path,
)
from reloved_engine.jobs import JobError, create_daily_job, load_job, review_post
from reloved_engine.market_config import TARGET_CITY
from reloved_engine.reel import ReelRenderError, reel_video_path, render_reel_video
from reloved_engine.tiktok import (
    DEFAULT_TOKEN_PATH,
    TikTokPublisher,
    TikTokPublishError,
    TikTokTokenManager,
    publish_tiktok_post,
    upload_tiktok_draft,
)
from reloved_engine.tiktok import publication_receipt_path as tiktok_publication_receipt_path

DEFAULT_NOTE = f"Automatically approved for {TARGET_CITY} by scripts/run_daily_reel.py"


def parser() -> argparse.ArgumentParser:
    command = argparse.ArgumentParser(
        description=(
            f"Generate and publish one daily {TARGET_CITY} video independently to "
            "Instagram and TikTok."
        )
    )
    command.add_argument("--date", help="Job date in YYYY-MM-DD (defaults to today UTC)")
    command.add_argument("--resume-job", help="Resume an approved daily Reel job")
    command.add_argument("--seed", type=int, help="Seed for reproducible post selection")
    command.add_argument("--jobs-dir", default="jobs", help="Job storage directory")
    command.add_argument(
        "--force", action="store_true", help="Create a revision if the date exists"
    )
    command.add_argument(
        "--model", default=os.environ.get("OPENAI_IMAGE_MODEL", DEFAULT_IMAGE_MODEL)
    )
    command.add_argument(
        "--quality", default=os.environ.get("OPENAI_IMAGE_QUALITY", DEFAULT_IMAGE_QUALITY)
    )
    command.add_argument("--approval-note", default=DEFAULT_NOTE)
    command.add_argument("--slide-seconds", type=float, default=2.0)
    command.add_argument(
        "--audio-id",
        default="",
        help="Use a specific authorized audio ID instead of the first trending music result",
    )
    command.add_argument("--firebase-project", default=os.environ.get("FIREBASE_PROJECT_ID", ""))
    command.add_argument("--firebase-site", default=os.environ.get("FIREBASE_HOSTING_SITE", ""))
    command.add_argument(
        "--instagram-api-version",
        default=os.environ.get("INSTAGRAM_GRAPH_API_VERSION", DEFAULT_GRAPH_API_VERSION),
    )
    command.add_argument(
        "--tiktok-delivery-mode",
        choices=("UPLOAD_DRAFT", "DIRECT_POST"),
        default=os.environ.get("TIKTOK_DELIVERY_MODE", "UPLOAD_DRAFT"),
        help="Upload a reviewable draft by default; Direct Post requires per-video consent",
    )
    command.add_argument(
        "--tiktok-confirm-direct-post",
        action="store_true",
        help="Confirm this specific Direct Post after reviewing its preview and metadata",
    )
    command.add_argument(
        "--tiktok-privacy-level",
        default=os.environ.get("TIKTOK_PRIVACY_LEVEL", ""),
        help="TikTok creator privacy option; must be explicitly configured",
    )
    command.add_argument(
        "--tiktok-expected-username",
        default=os.environ.get("TIKTOK_EXPECTED_USERNAME", "relovedgiveandfind"),
        help="Refuse to publish if the TikTok token belongs to a different creator",
    )
    command.add_argument(
        "--tiktok-token-path",
        default=os.environ.get("TIKTOK_TOKEN_PATH", str(DEFAULT_TOKEN_PATH)),
        help="Private cache used for refreshed TikTok access and refresh tokens",
    )
    command.add_argument("--tiktok-allow-comments", action="store_true")
    command.add_argument("--tiktok-allow-duet", action="store_true")
    command.add_argument("--tiktok-allow-stitch", action="store_true")
    command.add_argument(
        "--tiktok-branded-content",
        action="store_true",
        help="Mark the video as paid third-party branded content",
    )
    command.add_argument(
        "--no-tiktok-brand-organic",
        action="store_true",
        help="Do not mark the video as promoting the creator's own organisation",
    )
    command.add_argument(
        "--dry-run",
        action="store_true",
        help="Create, approve, and plan only; make no external calls or video",
    )
    command.add_argument(
        "--check-auth",
        action="store_true",
        help="Validate configuration and Meta access without creating or publishing a job",
    )
    return command


def run(args: argparse.Namespace) -> Path:
    if args.check_auth:
        check_auth(args)
        _check_tiktok_auth(args)
        print("Authentication checks passed; no content was created or published.")
        return Path(args.jobs_dir)
    resume = bool(args.resume_job)
    if resume:
        job_file = Path(args.resume_job)
        job = load_job(job_file)
        if len(job["posts"]) != 1 or job["posts"][0]["status"] != "APPROVED":
            raise JobError("A resumed daily job must contain one approved post")
        print(f"Resuming rendered Reel job: {job_file}")
    else:
        job_file = create_daily_job(args.jobs_dir, args.date, args.seed, args.force)
        post_id = load_job(job_file)["posts"][0]["id"]
        review_post(job_file, post_id, "APPROVED", args.approval_note)
        plan_path = write_visual_plan(job_file, post_id)
        print(f"Created, approved, and planned: {post_id} ({plan_path})")

    if args.dry_run:
        print("Dry run complete: no images, video, Firebase deployment, or Reel was created.")
        return job_file

    _required_secret("OPENAI_API_KEY")
    post_id = load_job(job_file)["posts"][0]["id"]
    video_path = reel_video_path(job_file, post_id)
    if resume and video_path.is_file():
        print("Verified existing Reel video; no images or video will be regenerated.")
    else:
        asset_root = job_file.parent / "assets" / post_id
        raw_paths = [asset_root / "raw" / f"slide-{index}.png" for index in range(1, 7)]
        final_paths = [asset_root / "final" / f"slide-{index}.png" for index in range(1, 7)]
        if resume and all(path.is_file() for path in final_paths):
            pass
        elif resume and all(path.is_file() for path in raw_paths):
            final_paths = overlay_post_images(job_file, post_id)
        else:
            raw_paths = generate_post_images(job_file, post_id, args.model, args.quality)
            final_paths = overlay_post_images(job_file, post_id)
        video_path = render_reel_video(job_file, post_id, args.slide_seconds)
        print(
            f"Rendered {len(raw_paths)} raw images, {len(final_paths)} final slides, "
            f"and Reel video {video_path}"
        )

    failures: list[str] = []
    try:
        _publish_instagram(job_file, post_id, args)
    except (FirebaseHostingError, InstagramPublishError, JobError, ValueError) as error:
        failures.append(f"Instagram: {error}")
        print(f"Instagram publication failed: {error}", file=sys.stderr)

    try:
        _publish_tiktok(job_file, post_id, args)
    except (TikTokPublishError, JobError, ValueError) as error:
        failures.append(f"TikTok: {error}")
        print(f"TikTok publication failed: {error}", file=sys.stderr)

    if failures:
        raise DailyPublishingError("; ".join(failures))
    return job_file


class DailyPublishingError(RuntimeError):
    """Raised after every platform has been attempted and one or more failed."""


def _publish_instagram(job_file: Path, post_id: str, args: argparse.Namespace) -> None:
    receipt_path = reel_publication_receipt_path(job_file, post_id)
    if receipt_path.exists():
        print(f"Instagram Reel already published; preserving receipt {receipt_path}")
        return
    instagram_user_id = _required_secret("INSTAGRAM_USER_ID")
    instagram_token = _required_facebook_token("INSTAGRAM_FACEBOOK_PAGE_ACCESS_TOKEN", "Page")
    audio_token = _required_facebook_token("INSTAGRAM_FACEBOOK_USER_ACCESS_TOKEN", "User")
    _require_firebase(args)
    publisher = InstagramPublisher(
        instagram_user_id,
        instagram_token,
        args.instagram_api_version,
        graph_root=FACEBOOK_GRAPH_ROOT,
        audio_access_token=audio_token,
    )
    account = publisher.account()
    print(f"Verified Instagram account: {account.get('username', account.get('id'))}")
    audio = (
        {"audio_id": args.audio_id, "audio_type": "music"}
        if args.audio_id
        else publisher.trending_audio("music")
    )
    video_url = deploy_instagram_reel(job_file, post_id, args.firebase_project, args.firebase_site)
    assert publisher is not None
    receipt = publish_reel_post(job_file, post_id, video_url, audio, publisher)
    title = audio.get("title") or audio["audio_id"]
    print(
        f"Published daily {TARGET_CITY} Instagram Reel with audio {title}: "
        f"{receipt.get('permalink') or receipt['media_id']}"
    )


def _publish_tiktok(job_file: Path, post_id: str, args: argparse.Namespace) -> None:
    receipt_path = tiktok_publication_receipt_path(job_file, post_id)
    if receipt_path.exists():
        print(f"TikTok video already submitted; preserving receipt {receipt_path}")
        return
    publisher = TikTokPublisher(
        _tiktok_access_token(args),
        expected_username=args.tiktok_expected_username,
    )
    if args.tiktok_delivery_mode == "UPLOAD_DRAFT":
        receipt = upload_tiktok_draft(job_file, post_id, publisher)
        print(
            f"Uploaded daily {TARGET_CITY} TikTok draft for "
            f"@{receipt['creator_username']}: {receipt['publish_id']} ({receipt['status']}). "
            "Open the TikTok inbox to review, edit, and publish it."
        )
        return
    if not args.tiktok_confirm_direct_post:
        raise JobError(
            "Direct Post requires --tiktok-confirm-direct-post for this specific reviewed video"
        )
    privacy_level = args.tiktok_privacy_level.strip()
    if not privacy_level:
        raise JobError("--tiktok-privacy-level is required for Direct Post")
    receipt = publish_tiktok_post(
        job_file,
        post_id,
        publisher,
        privacy_level,
        duration_seconds=6 * args.slide_seconds,
        allow_comment=args.tiktok_allow_comments,
        allow_duet=args.tiktok_allow_duet,
        allow_stitch=args.tiktok_allow_stitch,
        brand_organic=not args.no_tiktok_brand_organic,
        branded_content=args.tiktok_branded_content,
    )
    print(
        f"Submitted daily {TARGET_CITY} TikTok video as "
        f"@{receipt['creator_username']}: {receipt['publish_id']} ({receipt['status']})"
    )


def _tiktok_access_token(args: argparse.Namespace) -> str:
    client_key = os.environ.get("TIKTOK_CLIENT_KEY", "").strip()
    client_secret = os.environ.get("TIKTOK_CLIENT_SECRET", "").strip()
    refresh_token = os.environ.get("TIKTOK_REFRESH_TOKEN", "").strip()
    if client_key or client_secret or refresh_token:
        return TikTokTokenManager(
            client_key,
            client_secret,
            refresh_token,
            token_path=args.tiktok_token_path,
        ).access_token()
    return _required_secret("TIKTOK_ACCESS_TOKEN")


def _check_tiktok_auth(args: argparse.Namespace) -> dict:
    publisher = TikTokPublisher(
        _tiktok_access_token(args),
        expected_username=args.tiktok_expected_username,
    )
    creator = publisher.creator_info()
    print(f"Verified TikTok account: @{creator['creator_username']}")
    return creator


def check_auth(args: argparse.Namespace) -> tuple[InstagramPublisher, dict]:
    _required_secret("OPENAI_API_KEY")
    instagram_user_id = _required_secret("INSTAGRAM_USER_ID")
    instagram_token = _required_facebook_token("INSTAGRAM_FACEBOOK_PAGE_ACCESS_TOKEN", "Page")
    audio_token = _required_facebook_token("INSTAGRAM_FACEBOOK_USER_ACCESS_TOKEN", "User")
    _require_firebase(args)
    publisher = InstagramPublisher(
        instagram_user_id,
        instagram_token,
        args.instagram_api_version,
        graph_root=FACEBOOK_GRAPH_ROOT,
        audio_access_token=audio_token,
    )
    account = publisher.account()
    print(f"Verified Instagram account: {account.get('username', account.get('id'))}")

    audio = (
        {"audio_id": args.audio_id, "audio_type": "music"}
        if args.audio_id
        else publisher.trending_audio("music")
    )
    return publisher, audio


def _required_secret(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise JobError(f"{name} is required unless --dry-run is used")
    return value


def _required_facebook_token(name: str, token_kind: str) -> str:
    value = _required_secret(name)
    if value.startswith("IG"):
        raise JobError(
            f"{name} is an Instagram Login token, but trending Reel audio requires "
            f"a Facebook Login {token_kind} access token from graph.facebook.com"
        )
    return value


def _require_firebase(args: argparse.Namespace) -> None:
    if not args.firebase_project.strip():
        raise JobError("FIREBASE_PROJECT_ID or --firebase-project is required")
    if not args.firebase_site.strip():
        raise JobError("FIREBASE_HOSTING_SITE or --firebase-site is required")


def main(argv: list[str] | None = None) -> int:
    try:
        run(parser().parse_args(argv))
    except (
        FirebaseHostingError,
        InstagramPublishError,
        JobError,
        ReelRenderError,
        ValueError,
        RuntimeError,
    ) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
