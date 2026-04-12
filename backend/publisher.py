"""Platform Publisher: Post clips directly to TikTok, Instagram, and YouTube."""

import os
import json
import asyncio
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Optional

import httpx


class Platform(str, Enum):
    TIKTOK = "tiktok"
    INSTAGRAM = "instagram"
    YOUTUBE = "youtube"


class PostStatus(str, Enum):
    DRAFT = "draft"
    SCHEDULED = "scheduled"
    PUBLISHING = "publishing"
    PUBLISHED = "published"
    FAILED = "failed"


@dataclass
class PlatformCredentials:
    """OAuth credentials for a platform."""
    platform: Platform
    access_token: str
    refresh_token: Optional[str] = None
    expires_at: Optional[datetime] = None
    user_id: Optional[str] = None
    username: Optional[str] = None


@dataclass
class PostResult:
    """Result of a publish attempt."""
    platform: Platform
    status: PostStatus
    post_id: Optional[str] = None
    post_url: Optional[str] = None
    error: Optional[str] = None
    published_at: Optional[datetime] = None


@dataclass
class ScheduledPost:
    """A post scheduled for future publishing."""
    id: str
    clip_path: str
    title: str
    description: str
    hashtags: list[str]
    platform: Platform
    scheduled_time: datetime
    status: PostStatus = PostStatus.SCHEDULED
    result: Optional[PostResult] = None
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


# In-memory store for credentials and scheduled posts
_credentials: dict[str, PlatformCredentials] = {}
_scheduled_posts: dict[str, ScheduledPost] = {}


# --- OAuth Configuration ---

OAUTH_CONFIG = {
    Platform.YOUTUBE: {
        "auth_url": "https://accounts.google.com/o/oauth2/v2/auth",
        "token_url": "https://oauth2.googleapis.com/token",
        "scopes": ["https://www.googleapis.com/auth/youtube.upload"],
        "upload_url": "https://www.googleapis.com/upload/youtube/v3/videos",
    },
    Platform.INSTAGRAM: {
        "auth_url": "https://www.facebook.com/v18.0/dialog/oauth",
        "token_url": "https://graph.facebook.com/v18.0/oauth/access_token",
        "scopes": ["instagram_basic", "instagram_content_publish"],
        "graph_url": "https://graph.facebook.com/v18.0",
    },
    Platform.TIKTOK: {
        "auth_url": "https://www.tiktok.com/v2/auth/authorize/",
        "token_url": "https://open.tiktokapis.com/v2/oauth/token/",
        "scopes": ["video.upload", "video.publish"],
        "upload_url": "https://open.tiktokapis.com/v2/post/publish/video/init/",
    },
}


def get_oauth_url(platform: Platform, redirect_uri: str) -> dict:
    """Generate OAuth URL for a platform.

    Returns the authorization URL and any state parameters needed.
    The user should be redirected to this URL to grant permissions.
    """
    config = OAUTH_CONFIG.get(platform)
    if not config:
        return {"error": f"Platform {platform} not supported"}

    client_id = os.environ.get(f"{platform.value.upper()}_CLIENT_ID", "")

    if not client_id:
        return {
            "error": f"Missing {platform.value.upper()}_CLIENT_ID environment variable",
            "setup_instructions": _get_setup_instructions(platform),
        }

    import secrets
    state = secrets.token_urlsafe(32)

    scopes = " ".join(config["scopes"])

    if platform == Platform.YOUTUBE:
        auth_url = (
            f"{config['auth_url']}?"
            f"client_id={client_id}&"
            f"redirect_uri={redirect_uri}&"
            f"response_type=code&"
            f"scope={scopes}&"
            f"access_type=offline&"
            f"state={state}"
        )
    elif platform == Platform.INSTAGRAM:
        auth_url = (
            f"{config['auth_url']}?"
            f"client_id={client_id}&"
            f"redirect_uri={redirect_uri}&"
            f"scope={scopes}&"
            f"response_type=code&"
            f"state={state}"
        )
    elif platform == Platform.TIKTOK:
        auth_url = (
            f"{config['auth_url']}?"
            f"client_key={client_id}&"
            f"redirect_uri={redirect_uri}&"
            f"scope={scopes}&"
            f"response_type=code&"
            f"state={state}"
        )
    else:
        return {"error": f"Platform {platform} not implemented"}

    return {
        "auth_url": auth_url,
        "state": state,
        "platform": platform.value,
    }


async def exchange_oauth_code(
    platform: Platform, code: str, redirect_uri: str
) -> PlatformCredentials:
    """Exchange an OAuth authorization code for access tokens."""
    config = OAUTH_CONFIG[platform]
    client_id = os.environ.get(f"{platform.value.upper()}_CLIENT_ID", "")
    client_secret = os.environ.get(f"{platform.value.upper()}_CLIENT_SECRET", "")

    async with httpx.AsyncClient() as client:
        if platform == Platform.YOUTUBE:
            resp = await client.post(
                config["token_url"],
                data={
                    "code": code,
                    "client_id": client_id,
                    "client_secret": client_secret,
                    "redirect_uri": redirect_uri,
                    "grant_type": "authorization_code",
                },
            )
        elif platform == Platform.TIKTOK:
            resp = await client.post(
                config["token_url"],
                json={
                    "client_key": client_id,
                    "client_secret": client_secret,
                    "code": code,
                    "grant_type": "authorization_code",
                    "redirect_uri": redirect_uri,
                },
            )
        elif platform == Platform.INSTAGRAM:
            resp = await client.get(
                config["token_url"],
                params={
                    "client_id": client_id,
                    "client_secret": client_secret,
                    "redirect_uri": redirect_uri,
                    "code": code,
                    "grant_type": "authorization_code",
                },
            )
        else:
            raise ValueError(f"Platform {platform} not supported")

        data = resp.json()

        if resp.status_code != 200:
            raise Exception(f"OAuth error: {data}")

        creds = PlatformCredentials(
            platform=platform,
            access_token=data.get("access_token", ""),
            refresh_token=data.get("refresh_token"),
            user_id=data.get("open_id") or data.get("user_id"),
        )

        _credentials[platform.value] = creds
        return creds


async def publish_to_youtube(
    clip_path: str,
    title: str,
    description: str,
    credentials: PlatformCredentials,
) -> PostResult:
    """Publish a clip to YouTube Shorts."""
    try:
        file_size = os.path.getsize(clip_path)

        async with httpx.AsyncClient(timeout=300.0) as client:
            # Step 1: Initialize resumable upload
            metadata = {
                "snippet": {
                    "title": title,
                    "description": description,
                    "categoryId": "22",  # People & Blogs
                },
                "status": {
                    "privacyStatus": "public",
                    "selfDeclaredMadeForKids": False,
                },
            }

            init_resp = await client.post(
                "https://www.googleapis.com/upload/youtube/v3/videos"
                "?uploadType=resumable&part=snippet,status",
                headers={
                    "Authorization": f"Bearer {credentials.access_token}",
                    "Content-Type": "application/json",
                    "X-Upload-Content-Length": str(file_size),
                    "X-Upload-Content-Type": "video/mp4",
                },
                json=metadata,
            )

            if init_resp.status_code != 200:
                return PostResult(
                    platform=Platform.YOUTUBE,
                    status=PostStatus.FAILED,
                    error=f"Upload init failed: {init_resp.text}",
                )

            upload_url = init_resp.headers.get("Location")

            # Step 2: Upload video file
            with open(clip_path, "rb") as f:
                upload_resp = await client.put(
                    upload_url,
                    content=f.read(),
                    headers={"Content-Type": "video/mp4"},
                )

            if upload_resp.status_code in (200, 201):
                video_data = upload_resp.json()
                video_id = video_data.get("id", "")
                return PostResult(
                    platform=Platform.YOUTUBE,
                    status=PostStatus.PUBLISHED,
                    post_id=video_id,
                    post_url=f"https://youtube.com/shorts/{video_id}",
                    published_at=datetime.now(timezone.utc),
                )
            else:
                return PostResult(
                    platform=Platform.YOUTUBE,
                    status=PostStatus.FAILED,
                    error=f"Upload failed: {upload_resp.text}",
                )

    except Exception as e:
        return PostResult(
            platform=Platform.YOUTUBE,
            status=PostStatus.FAILED,
            error=str(e),
        )


async def publish_to_tiktok(
    clip_path: str,
    title: str,
    description: str,
    credentials: PlatformCredentials,
) -> PostResult:
    """Publish a clip to TikTok."""
    try:
        async with httpx.AsyncClient(timeout=300.0) as client:
            # Step 1: Initialize upload
            init_resp = await client.post(
                "https://open.tiktokapis.com/v2/post/publish/video/init/",
                headers={
                    "Authorization": f"Bearer {credentials.access_token}",
                    "Content-Type": "application/json",
                },
                json={
                    "post_info": {
                        "title": title[:150],
                        "privacy_level": "PUBLIC_TO_EVERYONE",
                        "disable_duet": False,
                        "disable_comment": False,
                        "disable_stitch": False,
                    },
                    "source_info": {
                        "source": "FILE_UPLOAD",
                        "video_size": os.path.getsize(clip_path),
                    },
                },
            )

            data = init_resp.json()
            if init_resp.status_code != 200:
                return PostResult(
                    platform=Platform.TIKTOK,
                    status=PostStatus.FAILED,
                    error=f"Init failed: {data}",
                )

            upload_url = data.get("data", {}).get("upload_url", "")
            publish_id = data.get("data", {}).get("publish_id", "")

            # Step 2: Upload video
            with open(clip_path, "rb") as f:
                upload_resp = await client.put(
                    upload_url,
                    content=f.read(),
                    headers={
                        "Content-Type": "video/mp4",
                        "Content-Range": f"bytes 0-{os.path.getsize(clip_path) - 1}/{os.path.getsize(clip_path)}",
                    },
                )

            if upload_resp.status_code in (200, 201):
                return PostResult(
                    platform=Platform.TIKTOK,
                    status=PostStatus.PUBLISHED,
                    post_id=publish_id,
                    post_url=f"https://www.tiktok.com/@{credentials.username}/video/{publish_id}",
                    published_at=datetime.now(timezone.utc),
                )
            else:
                return PostResult(
                    platform=Platform.TIKTOK,
                    status=PostStatus.FAILED,
                    error=f"Upload failed: {upload_resp.text}",
                )

    except Exception as e:
        return PostResult(
            platform=Platform.TIKTOK,
            status=PostStatus.FAILED,
            error=str(e),
        )


async def publish_to_instagram(
    clip_path: str,
    title: str,
    description: str,
    credentials: PlatformCredentials,
) -> PostResult:
    """Publish a clip to Instagram Reels via Facebook Graph API."""
    try:
        async with httpx.AsyncClient(timeout=300.0) as client:
            # Instagram Reels requires the video to be accessible via URL
            # In production, you'd upload to a CDN first
            # For now, return instructions
            return PostResult(
                platform=Platform.INSTAGRAM,
                status=PostStatus.FAILED,
                error=(
                    "Instagram Reels requer que o vídeo esteja hospedado em uma URL pública. "
                    "Configure um CDN (ex: S3, Cloudflare R2) para hospedar os clipes."
                ),
            )

    except Exception as e:
        return PostResult(
            platform=Platform.INSTAGRAM,
            status=PostStatus.FAILED,
            error=str(e),
        )


async def publish_clip(
    platform: Platform,
    clip_path: str,
    title: str,
    description: str,
) -> PostResult:
    """Publish a clip to the specified platform."""
    creds = _credentials.get(platform.value)

    if not creds:
        return PostResult(
            platform=platform,
            status=PostStatus.FAILED,
            error=f"Não conectado ao {platform.value}. Configure a autenticação primeiro.",
        )

    if not os.path.exists(clip_path):
        return PostResult(
            platform=platform,
            status=PostStatus.FAILED,
            error=f"Arquivo não encontrado: {clip_path}",
        )

    if platform == Platform.YOUTUBE:
        return await publish_to_youtube(clip_path, title, description, creds)
    elif platform == Platform.TIKTOK:
        return await publish_to_tiktok(clip_path, title, description, creds)
    elif platform == Platform.INSTAGRAM:
        return await publish_to_instagram(clip_path, title, description, creds)
    else:
        return PostResult(
            platform=platform,
            status=PostStatus.FAILED,
            error=f"Plataforma não suportada: {platform}",
        )


def get_connected_platforms() -> list[dict]:
    """Get list of connected platforms with their status."""
    result = []
    for platform in Platform:
        creds = _credentials.get(platform.value)
        result.append({
            "platform": platform.value,
            "connected": creds is not None,
            "username": creds.username if creds else None,
        })
    return result


def store_credentials(platform: Platform, creds: PlatformCredentials) -> None:
    """Store platform credentials."""
    _credentials[platform.value] = creds


def get_credentials(platform: Platform) -> Optional[PlatformCredentials]:
    """Get stored credentials for a platform."""
    return _credentials.get(platform.value)


def _get_setup_instructions(platform: Platform) -> str:
    """Get setup instructions for a platform."""
    instructions = {
        Platform.YOUTUBE: (
            "Para publicar no YouTube:\n"
            "1. Vá em https://console.cloud.google.com/apis/credentials\n"
            "2. Crie um OAuth 2.0 Client ID\n"
            "3. Defina as variáveis: YOUTUBE_CLIENT_ID e YOUTUBE_CLIENT_SECRET"
        ),
        Platform.INSTAGRAM: (
            "Para publicar no Instagram:\n"
            "1. Crie um app em https://developers.facebook.com/apps\n"
            "2. Adicione o produto 'Instagram Graph API'\n"
            "3. Defina as variáveis: INSTAGRAM_CLIENT_ID e INSTAGRAM_CLIENT_SECRET"
        ),
        Platform.TIKTOK: (
            "Para publicar no TikTok:\n"
            "1. Registre-se em https://developers.tiktok.com/\n"
            "2. Crie um app com permissão de Video Upload\n"
            "3. Defina as variáveis: TIKTOK_CLIENT_ID e TIKTOK_CLIENT_SECRET"
        ),
    }
    return instructions.get(platform, "Plataforma não suportada")


# --- Scheduled Posts Management ---


def add_scheduled_post(post: ScheduledPost) -> ScheduledPost:
    """Add a post to the schedule."""
    _scheduled_posts[post.id] = post
    return post


def get_scheduled_posts() -> list[ScheduledPost]:
    """Get all scheduled posts."""
    return sorted(_scheduled_posts.values(), key=lambda p: p.scheduled_time)


def get_scheduled_post(post_id: str) -> Optional[ScheduledPost]:
    """Get a specific scheduled post."""
    return _scheduled_posts.get(post_id)


def cancel_scheduled_post(post_id: str) -> bool:
    """Cancel a scheduled post."""
    post = _scheduled_posts.get(post_id)
    if post and post.status == PostStatus.SCHEDULED:
        post.status = PostStatus.DRAFT
        return True
    return False


def remove_scheduled_post(post_id: str) -> bool:
    """Remove a scheduled post."""
    return _scheduled_posts.pop(post_id, None) is not None
