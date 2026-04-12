"""AutoCut-AI Backend: FastAPI server for video processing."""

import asyncio
import os
import shutil
import subprocess
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .analyzer import find_interesting_segments, get_video_dimensions, get_video_duration
from .clipper import AspectRatio, generate_clip, ASPECT_RATIO_LABELS
from .content_generator import generate_content, generate_content_for_all_platforms
from .downloader import download_video
from .publisher import (
    Platform,
    PostStatus,
    get_connected_platforms,
    get_oauth_url,
    exchange_oauth_code,
    publish_clip,
    get_scheduled_posts,
    cancel_scheduled_post,
    remove_scheduled_post,
)
from .scheduler import (
    suggest_optimal_times,
    create_smart_schedule,
    schedule_post_manual,
    execute_scheduled_posts,
)


# Storage directories
WORK_DIR = Path(os.environ.get("AUTOCUT_WORK_DIR", "/tmp/autocut"))
DOWNLOADS_DIR = WORK_DIR / "downloads"
CLIPS_DIR = WORK_DIR / "clips"


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Create working directories on startup."""
    DOWNLOADS_DIR.mkdir(parents=True, exist_ok=True)
    CLIPS_DIR.mkdir(parents=True, exist_ok=True)
    yield


app = FastAPI(
    title="AutoCut-AI",
    description="Transform long videos into viral short-form clips",
    version="2.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount clips directory for serving generated clips
CLIPS_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/clips", StaticFiles(directory=str(CLIPS_DIR)), name="clips")


# --- Pydantic Models ---


class VideoURLRequest(BaseModel):
    url: str = Field(..., description="URL of the video to process")


class AnalyzeRequest(BaseModel):
    url: str = Field(..., description="URL of the video to analyze")
    min_clip_duration: float = Field(15.0, ge=5.0, le=120.0)
    max_clip_duration: float = Field(60.0, ge=10.0, le=180.0)
    max_clips: int = Field(10, ge=1, le=20)


class GenerateClipsRequest(BaseModel):
    url: str = Field(..., description="URL of the video")
    segments: list[dict] = Field(..., description="Segments to clip: [{start, end}]")
    aspect_ratios: list[str] = Field(
        default=["9:16"],
        description="Aspect ratios to generate: 9:16, 1:1, 16:9",
    )


class VideoInfo(BaseModel):
    title: str
    duration: float
    width: int
    height: int
    path: str


class SegmentInfo(BaseModel):
    start: float
    end: float
    duration: float
    score: float
    reason: str


class AnalyzeResponse(BaseModel):
    video: VideoInfo
    segments: list[SegmentInfo]


class ClipInfo(BaseModel):
    filename: str
    download_url: str
    format_label: str
    aspect_ratio: str
    start_time: float
    end_time: float
    duration: float
    file_size_mb: float
    clip_index: int


class GenerateResponse(BaseModel):
    clips: list[ClipInfo]
    total_clips: int


# --- Content Generation Models ---


class ContentGenerateRequest(BaseModel):
    video_title: str = Field(..., description="Original video title")
    platform: str = Field("tiktok", description="Target platform: tiktok, instagram, youtube")
    clip_index: int = Field(0, description="Clip index (0-based)")
    start_time: float = Field(..., description="Clip start time in seconds")
    end_time: float = Field(..., description="Clip end time in seconds")
    score: float = Field(0.5, description="Relevance score (0-1)")
    format_label: str = Field("TikTok / Reels / Shorts (9:16)")
    aspect_ratio: str = Field("9:16")


class ContentResponse(BaseModel):
    title: str
    description: str
    hashtags: list[str]
    platform: str


class ContentAllPlatformsRequest(BaseModel):
    video_title: str
    clip_index: int = 0
    start_time: float
    end_time: float
    score: float = 0.5
    format_label: str = "TikTok / Reels / Shorts (9:16)"
    aspect_ratio: str = "9:16"


# --- Publishing Models ---


class PublishRequest(BaseModel):
    clip_download_url: str = Field(..., description="Clip download URL path")
    platform: str = Field(..., description="Platform: tiktok, instagram, youtube")
    title: str = Field(..., description="Post title")
    description: str = Field(..., description="Post description")


class OAuthCallbackRequest(BaseModel):
    platform: str
    code: str
    redirect_uri: str = "http://localhost:5173/oauth/callback"


# --- Scheduling Models ---


class ScheduleRequest(BaseModel):
    clip_download_url: str = Field(..., description="Clip download URL path")
    title: str
    description: str
    hashtags: list[str] = []
    platforms: list[str] = Field(..., description="Platforms to schedule for")
    mode: str = Field("smart", description="'smart' for auto-scheduling, 'manual' for specific time")
    scheduled_time: str | None = Field(None, description="ISO datetime for manual scheduling")
    timezone_offset: int = Field(-3, description="UTC offset (default -3 for Brazil)")


class SmartTimesRequest(BaseModel):
    platform: str
    num_suggestions: int = Field(5, ge=1, le=10)
    timezone_offset: int = Field(-3, description="UTC offset")


# --- Store for job state ---
jobs: dict[str, dict] = {}


# --- API Endpoints ---


@app.get("/api/health")
async def health_check():
    """Health check endpoint."""
    return {"status": "ok", "service": "AutoCut-AI", "version": "2.0.0"}


@app.post("/api/analyze", response_model=AnalyzeResponse)
async def analyze_video(request: AnalyzeRequest):
    """Download and analyze a video to find interesting segments."""
    job_id = uuid.uuid4().hex[:12]
    download_dir = str(DOWNLOADS_DIR / job_id)

    try:
        # Download the video (blocking I/O — run in thread)
        video_info = await asyncio.to_thread(download_video, request.url, download_dir)

        # Get accurate dimensions from the downloaded file
        try:
            width, height = await asyncio.to_thread(get_video_dimensions, video_info["path"])
        except Exception:
            width = video_info.get("width", 1920)
            height = video_info.get("height", 1080)

        # Get accurate duration
        try:
            duration = await asyncio.to_thread(get_video_duration, video_info["path"])
        except Exception:
            duration = video_info.get("duration", 0)

        # Find interesting segments (CPU-intensive — run in thread)
        segments = await asyncio.to_thread(
            find_interesting_segments,
            video_info["path"],
            request.min_clip_duration,
            request.max_clip_duration,
            request.max_clips,
        )

        # Store job info
        jobs[job_id] = {
            "video_path": video_info["path"],
            "title": video_info["title"],
            "width": width,
            "height": height,
            "duration": duration,
        }

        return AnalyzeResponse(
            video=VideoInfo(
                title=video_info["title"],
                duration=round(duration, 2),
                width=width,
                height=height,
                path=job_id,
            ),
            segments=[
                SegmentInfo(
                    start=seg.start,
                    end=seg.end,
                    duration=round(seg.end - seg.start, 2),
                    score=round(seg.score, 3),
                    reason=seg.reason,
                )
                for seg in segments
            ],
        )

    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except subprocess.CalledProcessError as e:
        error_msg = e.stderr if e.stderr else str(e)
        raise HTTPException(status_code=400, detail=f"Video processing error: {error_msg}")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Unexpected error: {str(e)}")


@app.post("/api/generate", response_model=GenerateResponse)
async def generate_clips_endpoint(request: GenerateClipsRequest):
    """Generate clips from previously analyzed video."""
    # Find the job by trying to match the URL or use the path
    job_id = None
    video_path = None
    width = 1920
    height = 1080

    # Check if any job matches
    for jid, jdata in jobs.items():
        job_id = jid
        video_path = jdata["video_path"]
        width = jdata["width"]
        height = jdata["height"]
        break

    if video_path is None or not os.path.exists(video_path):
        # Need to re-download (blocking I/O — run in thread)
        job_id = uuid.uuid4().hex[:12]
        download_dir = str(DOWNLOADS_DIR / job_id)
        try:
            video_info = await asyncio.to_thread(download_video, request.url, download_dir)
            video_path = video_info["path"]
            try:
                width, height = await asyncio.to_thread(get_video_dimensions, video_path)
            except Exception:
                width = video_info.get("width", 1920)
                height = video_info.get("height", 1080)
        except Exception as e:
            raise HTTPException(status_code=400, detail=f"Failed to download video: {str(e)}")

    # Parse aspect ratios
    aspect_ratios = []
    for ratio_str in request.aspect_ratios:
        try:
            aspect_ratios.append(AspectRatio(ratio_str))
        except ValueError:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid aspect ratio: {ratio_str}. Use: 9:16, 1:1, or 16:9",
            )

    if not aspect_ratios:
        aspect_ratios = [AspectRatio.VERTICAL]

    # Generate clips
    clips_output_dir = str(CLIPS_DIR / job_id)
    os.makedirs(clips_output_dir, exist_ok=True)

    results: list[ClipInfo] = []

    for i, segment in enumerate(request.segments):
        start = segment.get("start", 0)
        end = segment.get("end", 0)

        if end <= start:
            continue

        for ratio in aspect_ratios:
            try:
                clip_result = await asyncio.to_thread(
                    generate_clip,
                    video_path=video_path,
                    output_dir=clips_output_dir,
                    start_time=start,
                    end_time=end,
                    aspect_ratio=ratio,
                    src_width=width,
                    src_height=height,
                    clip_index=i,
                )

                filename = os.path.basename(clip_result.clip_path)
                results.append(
                    ClipInfo(
                        filename=filename,
                        download_url=f"/clips/{job_id}/{filename}",
                        format_label=clip_result.format_label,
                        aspect_ratio=clip_result.aspect_ratio,
                        start_time=clip_result.start_time,
                        end_time=clip_result.end_time,
                        duration=clip_result.duration,
                        file_size_mb=clip_result.file_size_mb,
                        clip_index=i,
                    )
                )
            except subprocess.CalledProcessError:
                continue  # Skip failed clips

    if not results:
        raise HTTPException(status_code=500, detail="No clips could be generated")

    return GenerateResponse(clips=results, total_clips=len(results))


# --- Content Generation Endpoints ---


@app.post("/api/content/generate", response_model=ContentResponse)
async def generate_content_endpoint(request: ContentGenerateRequest):
    """Generate title, description, and hashtags for a clip."""
    content = generate_content(
        video_title=request.video_title,
        platform=request.platform,
        clip_index=request.clip_index,
        start_time=request.start_time,
        end_time=request.end_time,
        score=request.score,
        format_label=request.format_label,
        aspect_ratio=request.aspect_ratio,
    )
    return ContentResponse(
        title=content.title,
        description=content.description,
        hashtags=content.hashtags,
        platform=content.platform,
    )


@app.post("/api/content/generate-all")
async def generate_content_all_platforms(request: ContentAllPlatformsRequest):
    """Generate content for all platforms at once."""
    result = generate_content_for_all_platforms(
        video_title=request.video_title,
        clip_index=request.clip_index,
        start_time=request.start_time,
        end_time=request.end_time,
        score=request.score,
        format_label=request.format_label,
        aspect_ratio=request.aspect_ratio,
    )
    return {
        platform: {
            "title": content.title,
            "description": content.description,
            "hashtags": content.hashtags,
        }
        for platform, content in result.items()
    }


# --- Publishing Endpoints ---


@app.get("/api/platforms")
async def get_platforms():
    """Get list of platforms and their connection status."""
    return {"platforms": get_connected_platforms()}


@app.get("/api/platforms/{platform}/oauth-url")
async def get_platform_oauth_url(platform: str, redirect_uri: str = "http://localhost:5173/oauth/callback"):
    """Get OAuth authorization URL for a platform."""
    try:
        plat = Platform(platform)
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Invalid platform: {platform}")

    result = get_oauth_url(plat, redirect_uri)
    if "error" in result:
        return result

    return result


@app.post("/api/platforms/oauth/callback")
async def handle_oauth_callback(request: OAuthCallbackRequest):
    """Handle OAuth callback and store credentials."""
    try:
        plat = Platform(request.platform)
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Invalid platform: {request.platform}")

    try:
        creds = await exchange_oauth_code(plat, request.code, request.redirect_uri)
        return {
            "status": "connected",
            "platform": request.platform,
            "username": creds.username,
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"OAuth error: {str(e)}")


@app.post("/api/publish")
async def publish_clip_endpoint(request: PublishRequest):
    """Publish a clip directly to a platform (post now)."""
    try:
        plat = Platform(request.platform)
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Invalid platform: {request.platform}")

    # Resolve clip path from download URL
    clip_path = str(CLIPS_DIR / request.clip_download_url.lstrip("/clips/"))

    if not os.path.exists(clip_path):
        raise HTTPException(status_code=404, detail="Clip file not found")

    result = await publish_clip(
        platform=plat,
        clip_path=clip_path,
        title=request.title,
        description=request.description,
    )

    return {
        "status": result.status.value,
        "platform": result.platform.value,
        "post_id": result.post_id,
        "post_url": result.post_url,
        "error": result.error,
    }


# --- Scheduling Endpoints ---


@app.post("/api/schedule/suggest")
async def suggest_schedule_times(request: SmartTimesRequest):
    """Get smart scheduling suggestions for a platform."""
    try:
        plat = Platform(request.platform)
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Invalid platform: {request.platform}")

    suggestions = suggest_optimal_times(
        platform=plat,
        num_suggestions=request.num_suggestions,
        timezone_offset=request.timezone_offset,
    )

    return {
        "suggestions": [
            {
                "platform": s.platform,
                "suggested_time": s.suggested_time,
                "day_name": s.day_name,
                "time_display": s.time_display,
                "reason": s.reason,
                "score": s.score,
            }
            for s in suggestions
        ]
    }


@app.post("/api/schedule")
async def schedule_post(request: ScheduleRequest):
    """Schedule a clip for future posting."""
    # Resolve clip path
    clip_path = str(CLIPS_DIR / request.clip_download_url.lstrip("/clips/"))

    if not os.path.exists(clip_path):
        raise HTTPException(status_code=404, detail="Clip file not found")

    platforms = []
    for p in request.platforms:
        try:
            platforms.append(Platform(p))
        except ValueError:
            raise HTTPException(status_code=400, detail=f"Invalid platform: {p}")

    if request.mode == "smart":
        # Auto-schedule at optimal times
        posts = create_smart_schedule(
            clip_path=clip_path,
            title=request.title,
            description=request.description,
            hashtags=request.hashtags,
            platforms=platforms,
            timezone_offset=request.timezone_offset,
        )
    elif request.mode == "manual" and request.scheduled_time:
        # Manual scheduling at specific time
        scheduled_dt = datetime.fromisoformat(request.scheduled_time)
        if scheduled_dt.tzinfo is None:
            scheduled_dt = scheduled_dt.replace(tzinfo=timezone.utc)

        posts = []
        for plat in platforms:
            post = schedule_post_manual(
                clip_path=clip_path,
                title=request.title,
                description=request.description,
                hashtags=request.hashtags,
                platform=plat,
                scheduled_time=scheduled_dt,
            )
            posts.append(post)
    else:
        raise HTTPException(
            status_code=400,
            detail="Invalid scheduling mode. Use 'smart' or 'manual' with scheduled_time.",
        )

    return {
        "scheduled": [
            {
                "id": post.id,
                "platform": post.platform.value,
                "scheduled_time": post.scheduled_time.isoformat(),
                "status": post.status.value,
                "title": post.title,
            }
            for post in posts
        ]
    }


@app.get("/api/schedule")
async def get_schedule():
    """Get all scheduled posts."""
    posts = get_scheduled_posts()
    return {
        "posts": [
            {
                "id": post.id,
                "platform": post.platform.value,
                "scheduled_time": post.scheduled_time.isoformat(),
                "status": post.status.value,
                "title": post.title,
                "clip_path": post.clip_path,
                "created_at": post.created_at.isoformat(),
                "result": {
                    "post_url": post.result.post_url,
                    "error": post.result.error,
                } if post.result else None,
            }
            for post in posts
        ]
    }


@app.delete("/api/schedule/{post_id}")
async def cancel_post(post_id: str):
    """Cancel a scheduled post."""
    if cancel_scheduled_post(post_id):
        return {"status": "cancelled", "post_id": post_id}
    raise HTTPException(status_code=404, detail="Post not found or already published")


@app.post("/api/schedule/execute")
async def run_scheduled_posts():
    """Manually trigger execution of due scheduled posts."""
    results = await execute_scheduled_posts()
    return {"executed": results}


# --- Cleanup ---


@app.delete("/api/cleanup/{job_id}")
async def cleanup_job(job_id: str):
    """Clean up downloaded files and generated clips for a job."""
    download_dir = DOWNLOADS_DIR / job_id
    clips_dir = CLIPS_DIR / job_id

    if download_dir.exists():
        shutil.rmtree(str(download_dir))
    if clips_dir.exists():
        shutil.rmtree(str(clips_dir))

    jobs.pop(job_id, None)

    return {"status": "cleaned", "job_id": job_id}
