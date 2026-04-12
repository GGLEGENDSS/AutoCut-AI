"""Video downloader using yt-dlp."""

import os
import subprocess
import json
import re


def sanitize_filename(title: str) -> str:
    """Sanitize a string for use as a filename."""
    sanitized = re.sub(r'[^\w\s\-.]', '', title)
    sanitized = re.sub(r'\s+', '_', sanitized)
    return sanitized[:100]


def download_video(url: str, output_dir: str) -> dict:
    """
    Download a video from a URL using yt-dlp.
    
    Returns dict with:
        - path: path to downloaded file
        - title: video title
        - duration: duration in seconds
        - width: video width
        - height: video height
    """
    os.makedirs(output_dir, exist_ok=True)

    # First, get video info
    info_cmd = [
        "yt-dlp",
        "--dump-json",
        "--no-download",
        url,
    ]
    result = subprocess.run(info_cmd, capture_output=True, text=True, check=True)
    info = json.loads(result.stdout)

    title = info.get("title", "video")
    duration = info.get("duration", 0)
    width = info.get("width", 1920)
    height = info.get("height", 1080)

    safe_title = sanitize_filename(title)
    output_template = os.path.join(output_dir, f"{safe_title}.%(ext)s")

    # Download the video
    download_cmd = [
        "yt-dlp",
        "-f", "bestvideo[height<=1080]+bestaudio/best[height<=1080]/best",
        "--merge-output-format", "mp4",
        "-o", output_template,
        "--no-playlist",
        "--no-overwrites",
        url,
    ]
    subprocess.run(download_cmd, check=True, capture_output=True, text=True)

    # Find the downloaded file
    video_path = None
    for f in os.listdir(output_dir):
        if f.startswith(safe_title) and f.endswith(".mp4"):
            video_path = os.path.join(output_dir, f)
            break

    if video_path is None:
        # Fallback: find any mp4 file
        for f in os.listdir(output_dir):
            if f.endswith(".mp4"):
                video_path = os.path.join(output_dir, f)
                break

    if video_path is None:
        raise FileNotFoundError(f"Downloaded video not found in {output_dir}")

    return {
        "path": video_path,
        "title": title,
        "duration": duration,
        "width": width,
        "height": height,
    }
