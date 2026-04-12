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

export interface GeneratedContent {
  title: string;
  description: string;
  hashtags: string[];
  platform: string;
}

export interface PlatformStatus {
  platform: string;
  connected: boolean;
  username: string | null;
}

export interface ScheduleSuggestion {
  platform: string;
  suggested_time: string;
  day_name: string;
  time_display: string;
  reason: string;
  score: number;
}

export interface ScheduledPost {
  id: string;
  platform: string;
  scheduled_time: string;
  status: string;
  title: string;
  clip_path: string;
  created_at: string;
  result: { post_url: string | null; error: string | null } | null;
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

// --- Content Generation API ---

export async function generateContent(
  videoTitle: string,
  platform: string,
  clipIndex: number,
  startTime: number,
  endTime: number,
  score: number,
  formatLabel: string,
  aspectRatio: string,
): Promise<GeneratedContent> {
  const response = await fetch(`${API_BASE}/api/content/generate`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      video_title: videoTitle,
      platform,
      clip_index: clipIndex,
      start_time: startTime,
      end_time: endTime,
      score,
      format_label: formatLabel,
      aspect_ratio: aspectRatio,
    }),
  });

  if (!response.ok) {
    const error = await response.json().catch(() => ({ detail: 'Unknown error' }));
    throw new Error(error.detail || `HTTP ${response.status}`);
  }

  return response.json();
}

export async function generateContentAllPlatforms(
  videoTitle: string,
  clipIndex: number,
  startTime: number,
  endTime: number,
  score: number,
  formatLabel: string,
  aspectRatio: string,
): Promise<Record<string, GeneratedContent>> {
  const response = await fetch(`${API_BASE}/api/content/generate-all`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      video_title: videoTitle,
      clip_index: clipIndex,
      start_time: startTime,
      end_time: endTime,
      score,
      format_label: formatLabel,
      aspect_ratio: aspectRatio,
    }),
  });

  if (!response.ok) {
    const error = await response.json().catch(() => ({ detail: 'Unknown error' }));
    throw new Error(error.detail || `HTTP ${response.status}`);
  }

  return response.json();
}

// --- Platform/Publishing API ---

export async function getPlatforms(): Promise<{ platforms: PlatformStatus[] }> {
  const response = await fetch(`${API_BASE}/api/platforms`);
  if (!response.ok) throw new Error('Failed to load platforms');
  return response.json();
}

export async function getOAuthUrl(platform: string): Promise<{ auth_url?: string; error?: string; setup_instructions?: string }> {
  const response = await fetch(`${API_BASE}/api/platforms/${platform}/oauth-url`);
  if (!response.ok) throw new Error('Failed to get OAuth URL');
  return response.json();
}

export async function publishClip(
  clipDownloadUrl: string,
  platform: string,
  title: string,
  description: string,
): Promise<{ status: string; platform: string; post_url?: string; error?: string }> {
  const response = await fetch(`${API_BASE}/api/publish`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      clip_download_url: clipDownloadUrl,
      platform,
      title,
      description,
    }),
  });

  if (!response.ok) {
    const error = await response.json().catch(() => ({ detail: 'Unknown error' }));
    throw new Error(error.detail || `HTTP ${response.status}`);
  }

  return response.json();
}

// --- Scheduling API ---

export async function getScheduleSuggestions(
  platform: string,
  numSuggestions: number = 5,
  timezoneOffset: number = -3,
): Promise<{ suggestions: ScheduleSuggestion[] }> {
  const response = await fetch(`${API_BASE}/api/schedule/suggest`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      platform,
      num_suggestions: numSuggestions,
      timezone_offset: timezoneOffset,
    }),
  });

  if (!response.ok) throw new Error('Failed to get schedule suggestions');
  return response.json();
}

export async function schedulePost(
  clipDownloadUrl: string,
  title: string,
  description: string,
  hashtags: string[],
  platforms: string[],
  mode: 'smart' | 'manual' = 'smart',
  scheduledTime?: string,
  timezoneOffset: number = -3,
): Promise<{ scheduled: Array<{ id: string; platform: string; scheduled_time: string; status: string; title: string }> }> {
  const response = await fetch(`${API_BASE}/api/schedule`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      clip_download_url: clipDownloadUrl,
      title,
      description,
      hashtags,
      platforms,
      mode,
      scheduled_time: scheduledTime,
      timezone_offset: timezoneOffset,
    }),
  });

  if (!response.ok) {
    const error = await response.json().catch(() => ({ detail: 'Unknown error' }));
    throw new Error(error.detail || `HTTP ${response.status}`);
  }

  return response.json();
}

export async function getScheduledPosts(): Promise<{ posts: ScheduledPost[] }> {
  const response = await fetch(`${API_BASE}/api/schedule`);
  if (!response.ok) throw new Error('Failed to load schedule');
  return response.json();
}

export async function cancelScheduledPost(postId: string): Promise<{ status: string }> {
  const response = await fetch(`${API_BASE}/api/schedule/${postId}`, {
    method: 'DELETE',
  });
  if (!response.ok) throw new Error('Failed to cancel post');
  return response.json();
}
