"""AutoCut-AI Backend: FastAPI server for video processing."""

import os
import shutil
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .analyzer import find_interesting_segments, get_video_dimensions, get_video_duration
from .clipper import AspectRatio, generate_clip, ASPECT_RATIO_LABELS
from .downloader import download_video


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
    version="1.0.0",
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


# --- Store for job state ---
jobs: dict[str, dict] = {}


# --- API Endpoints ---


@app.get("/api/health")
async def health_check():
    """Health check endpoint."""
    return {"status": "ok", "service": "AutoCut-AI"}


@app.post("/api/analyze", response_model=AnalyzeResponse)
async def analyze_video(request: AnalyzeRequest):
    """Download and analyze a video to find interesting segments."""
    job_id = uuid.uuid4().hex[:12]
    download_dir = str(DOWNLOADS_DIR / job_id)

    try:
        # Download the video
        video_info = download_video(request.url, download_dir)

        # Get accurate dimensions from the downloaded file
        try:
            width, height = get_video_dimensions(video_info["path"])
        except Exception:
            width = video_info.get("width", 1920)
            height = video_info.get("height", 1080)

        # Get accurate duration
        try:
            duration = get_video_duration(video_info["path"])
        except Exception:
            duration = video_info.get("duration", 0)

        # Find interesting segments
        segments = find_interesting_segments(
            video_info["path"],
            min_clip_duration=request.min_clip_duration,
            max_clip_duration=request.max_clip_duration,
            max_clips=request.max_clips,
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
async def generate_clips(request: GenerateClipsRequest):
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
        # Need to re-download
        job_id = uuid.uuid4().hex[:12]
        download_dir = str(DOWNLOADS_DIR / job_id)
        try:
            video_info = download_video(request.url, download_dir)
            video_path = video_info["path"]
            try:
                width, height = get_video_dimensions(video_path)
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
                clip_result = generate_clip(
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
            except subprocess.CalledProcessError as e:
                continue  # Skip failed clips

    if not results:
        raise HTTPException(status_code=500, detail="No clips could be generated")

    return GenerateResponse(clips=results, total_clips=len(results))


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


import subprocess  # noqa: E402 (already imported at top, but needed for type hints in except)
