const API_BASE = '';

export interface VideoInfo {
  title: string;
  duration: number;
  width: number;
  height: number;
  path: string;
}

export interface SegmentInfo {
  start: number;
  end: number;
  duration: number;
  score: number;
  reason: string;
}

export interface AnalyzeResponse {
  video: VideoInfo;
  segments: SegmentInfo[];
}

export interface ClipInfo {
  filename: string;
  download_url: string;
  format_label: string;
  aspect_ratio: string;
  start_time: number;
  end_time: number;
  duration: number;
  file_size_mb: number;
  clip_index: number;
}

export interface GenerateResponse {
  clips: ClipInfo[];
  total_clips: number;
}

export async function analyzeVideo(
  url: string,
  minClipDuration: number,
  maxClipDuration: number,
  maxClips: number,
): Promise<AnalyzeResponse> {
  const response = await fetch(`${API_BASE}/api/analyze`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      url,
      min_clip_duration: minClipDuration,
      max_clip_duration: maxClipDuration,
      max_clips: maxClips,
    }),
  });

  if (!response.ok) {
    const error = await response.json().catch(() => ({ detail: 'Unknown error' }));
    throw new Error(error.detail || `HTTP ${response.status}`);
  }

  return response.json();
}

export async function generateClips(
  url: string,
  segments: Array<{ start: number; end: number }>,
  aspectRatios: string[],
): Promise<GenerateResponse> {
  const response = await fetch(`${API_BASE}/api/generate`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      url,
      segments,
      aspect_ratios: aspectRatios,
    }),
  });

  if (!response.ok) {
    const error = await response.json().catch(() => ({ detail: 'Unknown error' }));
    throw new Error(error.detail || `HTTP ${response.status}`);
  }

  return response.json();
}

export function getClipDownloadUrl(downloadUrl: string): string {
  return `${API_BASE}${downloadUrl}`;
}
