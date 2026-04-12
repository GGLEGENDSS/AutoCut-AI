"""Video analysis engine: scene detection, audio energy analysis, and smart clip extraction."""

import json
import subprocess
import os
import math
from dataclasses import dataclass

import numpy as np


@dataclass
class ClipSegment:
    """Represents a detected interesting segment in the video."""

    start: float
    end: float
    score: float
    reason: str


def get_video_info(video_path: str) -> dict:
    """Get video metadata using ffprobe."""
    cmd = [
        "ffprobe",
        "-v", "quiet",
        "-print_format", "json",
        "-show_format",
        "-show_streams",
        video_path,
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, check=True)
    return json.loads(result.stdout)


def get_video_duration(video_path: str) -> float:
    """Get the duration of a video in seconds."""
    info = get_video_info(video_path)
    return float(info["format"]["duration"])


def get_video_dimensions(video_path: str) -> tuple[int, int]:
    """Get video width and height."""
    info = get_video_info(video_path)
    for stream in info["streams"]:
        if stream["codec_type"] == "video":
            return int(stream["width"]), int(stream["height"])
    raise ValueError("No video stream found")


def extract_audio_energy(video_path: str, sample_rate: int = 8000) -> tuple[np.ndarray, float]:
    """Extract audio waveform and compute energy over time windows."""
    cmd = [
        "ffmpeg",
        "-i", video_path,
        "-ac", "1",
        "-ar", str(sample_rate),
        "-f", "s16le",
        "-v", "quiet",
        "-",
    ]
    result = subprocess.run(cmd, capture_output=True, check=True)
    audio_data = np.frombuffer(result.stdout, dtype=np.int16).astype(np.float32)

    if len(audio_data) == 0:
        return np.array([]), 0.0

    duration = len(audio_data) / sample_rate

    # Compute energy in 0.5-second windows
    window_size = sample_rate // 2
    num_windows = len(audio_data) // window_size

    if num_windows == 0:
        return np.array([np.mean(audio_data**2)]), duration

    energy = np.zeros(num_windows)
    for i in range(num_windows):
        window = audio_data[i * window_size : (i + 1) * window_size]
        energy[i] = np.mean(window**2)

    # Normalize energy
    max_energy = np.max(energy)
    if max_energy > 0:
        energy = energy / max_energy

    return energy, duration


def detect_scene_changes(video_path: str, threshold: float = 27.0) -> list[float]:
    """Detect scene changes using ffmpeg's scene detection filter."""
    cmd = [
        "ffmpeg",
        "-i", video_path,
        "-vf", f"select='gt(scene,0.3)',showinfo",
        "-f", "null",
        "-v", "info",
        "-",
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    
    scene_times = []
    for line in result.stderr.split("\n"):
        if "pts_time:" in line:
            try:
                pts_part = line.split("pts_time:")[1].split()[0]
                scene_times.append(float(pts_part))
            except (IndexError, ValueError):
                continue

    return scene_times


def find_interesting_segments(
    video_path: str,
    min_clip_duration: float = 15.0,
    max_clip_duration: float = 60.0,
    max_clips: int = 10,
) -> list[ClipSegment]:
    """
    Analyze video to find the most interesting segments for short-form clips.
    
    Uses a combination of:
    - Audio energy peaks (speech, music, action)
    - Scene change density
    - Segment scoring
    """
    duration = get_video_duration(video_path)

    if duration <= max_clip_duration:
        return [
            ClipSegment(
                start=0.0,
                end=duration,
                score=1.0,
                reason="Video is already short enough",
            )
        ]

    # Extract audio energy
    energy, _ = extract_audio_energy(video_path)

    # Detect scene changes
    scene_changes = detect_scene_changes(video_path)

    # Create candidate segments
    candidates: list[ClipSegment] = []

    # Strategy 1: High energy segments
    if len(energy) > 0:
        window_seconds = 0.5
        smoothed_energy = _smooth_signal(energy, window=10)

        # Find peaks in smoothed energy
        peaks = _find_peaks(smoothed_energy, min_distance=int(min_clip_duration / window_seconds))

        for peak_idx in peaks:
            center_time = peak_idx * window_seconds
            start = max(0, center_time - max_clip_duration / 2)
            end = min(duration, start + max_clip_duration)
            start = max(0, end - max_clip_duration)

            # Snap to nearest scene change if possible
            start = _snap_to_scene_change(start, scene_changes, tolerance=3.0)
            end = min(duration, start + max_clip_duration)

            # Ensure minimum duration
            if end - start < min_clip_duration:
                end = min(duration, start + min_clip_duration)

            # Score based on energy in this region
            start_idx = int(start / window_seconds)
            end_idx = min(len(energy), int(end / window_seconds))
            if start_idx < end_idx:
                segment_energy = np.mean(energy[start_idx:end_idx])
            else:
                segment_energy = 0.0

            # Count scene changes in segment
            scene_count = sum(1 for s in scene_changes if start <= s <= end)
            scene_score = min(scene_count / 5.0, 1.0)

            score = 0.6 * segment_energy + 0.4 * scene_score

            candidates.append(
                ClipSegment(start=round(start, 2), end=round(end, 2), score=score, reason="High energy segment")
            )

    # Strategy 2: Scene-change-dense segments
    if len(scene_changes) >= 2:
        for i in range(0, len(scene_changes) - 1):
            start = max(0, scene_changes[i] - 1.0)
            end = min(duration, start + max_clip_duration)

            if end - start < min_clip_duration:
                end = min(duration, start + min_clip_duration)

            scene_count = sum(1 for s in scene_changes if start <= s <= end)
            if scene_count >= 2:
                score = min(scene_count / 5.0, 1.0) * 0.8
                candidates.append(
                    ClipSegment(
                        start=round(start, 2),
                        end=round(end, 2),
                        score=score,
                        reason="Scene-dense segment",
                    )
                )

    # Strategy 3: Evenly spaced segments as fallback
    if len(candidates) < 3:
        num_segments = min(max_clips, max(3, int(duration / max_clip_duration)))
        segment_spacing = duration / num_segments
        for i in range(num_segments):
            start = i * segment_spacing
            end = min(duration, start + max_clip_duration)
            if end - start < min_clip_duration:
                continue
            candidates.append(
                ClipSegment(
                    start=round(start, 2),
                    end=round(end, 2),
                    score=0.3,
                    reason="Evenly spaced segment",
                )
            )

    # Remove overlapping segments, keeping highest scored
    candidates.sort(key=lambda c: c.score, reverse=True)
    selected: list[ClipSegment] = []

    for candidate in candidates:
        if len(selected) >= max_clips:
            break
        # Check overlap with already selected
        overlaps = False
        for sel in selected:
            overlap_start = max(candidate.start, sel.start)
            overlap_end = min(candidate.end, sel.end)
            if overlap_end - overlap_start > min_clip_duration * 0.3:
                overlaps = True
                break
        if not overlaps:
            selected.append(candidate)

    # Sort by time
    selected.sort(key=lambda c: c.start)

    return selected


def _smooth_signal(signal: np.ndarray, window: int = 5) -> np.ndarray:
    """Apply moving average smoothing."""
    if len(signal) < window:
        return signal
    kernel = np.ones(window) / window
    return np.convolve(signal, kernel, mode="same")


def _find_peaks(signal: np.ndarray, min_distance: int = 10) -> list[int]:
    """Find local peaks in a signal with minimum distance between peaks."""
    if len(signal) < 3:
        return list(range(len(signal)))

    peaks = []
    for i in range(1, len(signal) - 1):
        if signal[i] > signal[i - 1] and signal[i] > signal[i + 1]:
            if signal[i] > np.mean(signal):
                peaks.append(i)

    # Enforce minimum distance
    if len(peaks) <= 1:
        return peaks

    filtered = [peaks[0]]
    for peak in peaks[1:]:
        if peak - filtered[-1] >= min_distance:
            filtered.append(peak)
        elif signal[peak] > signal[filtered[-1]]:
            filtered[-1] = peak

    return filtered


def _snap_to_scene_change(time: float, scene_changes: list[float], tolerance: float = 2.0) -> float:
    """Snap a time to the nearest scene change if within tolerance."""
    if not scene_changes:
        return time

    nearest = min(scene_changes, key=lambda s: abs(s - time))
    if abs(nearest - time) <= tolerance:
        return nearest
    return time
