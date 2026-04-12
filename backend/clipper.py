"""Video processing engine: clipping, reframing, and format conversion using FFmpeg."""

import os
import subprocess
import uuid
from dataclasses import dataclass
from enum import Enum


class AspectRatio(str, Enum):
    """Supported output aspect ratios."""

    VERTICAL = "9:16"      # TikTok, Reels, Shorts
    SQUARE = "1:1"         # Instagram Feed
    HORIZONTAL = "16:9"    # YouTube, standard widescreen


ASPECT_RATIO_VALUES = {
    AspectRatio.VERTICAL: 9 / 16,
    AspectRatio.SQUARE: 1 / 1,
    AspectRatio.HORIZONTAL: 16 / 9,
}

ASPECT_RATIO_LABELS = {
    AspectRatio.VERTICAL: "TikTok / Reels / Shorts (9:16)",
    AspectRatio.SQUARE: "Instagram Feed (1:1)",
    AspectRatio.HORIZONTAL: "YouTube (16:9)",
}


@dataclass
class ClipResult:
    """Result of a clip generation operation."""

    clip_path: str
    format_label: str
    aspect_ratio: str
    start_time: float
    end_time: float
    duration: float
    file_size_mb: float


def _build_crop_filter(
    src_width: int,
    src_height: int,
    target_ratio: float,
) -> str:
    """Build FFmpeg crop filter to achieve target aspect ratio with center crop."""
    src_ratio = src_width / src_height

    if abs(src_ratio - target_ratio) < 0.01:
        # Already close enough
        return ""

    if src_ratio > target_ratio:
        # Source is wider than target: crop width
        new_width = int(src_height * target_ratio)
        new_width = new_width - (new_width % 2)  # Ensure even
        x_offset = (src_width - new_width) // 2
        return f"crop={new_width}:{src_height}:{x_offset}:0"
    else:
        # Source is taller than target: crop height
        new_height = int(src_width / target_ratio)
        new_height = new_height - (new_height % 2)  # Ensure even
        y_offset = (src_height - new_height) // 2
        return f"crop={src_width}:{new_height}:0:{y_offset}"


def _build_scale_filter(target_ratio: float) -> str:
    """Build FFmpeg scale filter for consistent output resolution."""
    if target_ratio < 1:
        # Vertical: 1080x1920
        return "scale=1080:1920:force_original_aspect_ratio=decrease,pad=1080:1920:(ow-iw)/2:(oh-ih)/2"
    elif abs(target_ratio - 1.0) < 0.01:
        # Square: 1080x1080
        return "scale=1080:1080:force_original_aspect_ratio=decrease,pad=1080:1080:(ow-iw)/2:(oh-ih)/2"
    else:
        # Horizontal: 1920x1080
        return "scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2"


def generate_clip(
    video_path: str,
    output_dir: str,
    start_time: float,
    end_time: float,
    aspect_ratio: AspectRatio,
    src_width: int,
    src_height: int,
    clip_index: int,
) -> ClipResult:
    """Generate a single clip with the specified aspect ratio."""
    os.makedirs(output_dir, exist_ok=True)

    target_ratio = ASPECT_RATIO_VALUES[aspect_ratio]
    ratio_label = aspect_ratio.value.replace(":", "x")
    filename = f"clip_{clip_index + 1:02d}_{ratio_label}.mp4"
    output_path = os.path.join(output_dir, filename)

    # Build filter chain
    filters = []

    crop_filter = _build_crop_filter(src_width, src_height, target_ratio)
    if crop_filter:
        filters.append(crop_filter)

    scale_filter = _build_scale_filter(target_ratio)
    filters.append(scale_filter)

    filter_chain = ",".join(filters)

    duration = end_time - start_time

    cmd = [
        "ffmpeg",
        "-y",
        "-ss", str(start_time),
        "-i", video_path,
        "-t", str(duration),
        "-vf", filter_chain,
        "-c:v", "libx264",
        "-preset", "fast",
        "-crf", "23",
        "-c:a", "aac",
        "-b:a", "128k",
        "-movflags", "+faststart",
        "-v", "warning",
        output_path,
    ]

    subprocess.run(cmd, check=True, capture_output=True, text=True)

    file_size = os.path.getsize(output_path) / (1024 * 1024)

    return ClipResult(
        clip_path=output_path,
        format_label=ASPECT_RATIO_LABELS[aspect_ratio],
        aspect_ratio=aspect_ratio.value,
        start_time=start_time,
        end_time=end_time,
        duration=round(duration, 2),
        file_size_mb=round(file_size, 2),
    )


def generate_clips_batch(
    video_path: str,
    output_dir: str,
    segments: list[tuple[float, float, float, str]],
    aspect_ratios: list[AspectRatio],
    src_width: int,
    src_height: int,
) -> list[ClipResult]:
    """
    Generate clips for all segments in all requested aspect ratios.
    
    segments: list of (start, end, score, reason) tuples
    """
    results = []

    for i, (start, end, _score, _reason) in enumerate(segments):
        for ratio in aspect_ratios:
            result = generate_clip(
                video_path=video_path,
                output_dir=output_dir,
                start_time=start,
                end_time=end,
                aspect_ratio=ratio,
                src_width=src_width,
                src_height=src_height,
                clip_index=i,
            )
            results.append(result)

    return results
