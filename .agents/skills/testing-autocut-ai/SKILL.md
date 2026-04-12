# Testing AutoCut AI

## Overview
AutoCut AI is a FastAPI (backend) + React/Vite (frontend) app that converts long videos into short viral clips with social media publishing and scheduling features.

## Local Setup

### Backend
```bash
cd /home/ubuntu/repos/AutoCut-AI
pip install -r backend/requirements.txt
setsid uvicorn backend.main:app --reload --host 0.0.0.0 --port 8000 > /tmp/backend.log 2>&1 & disown
```

**Important:** Use `setsid ... & disown` to start uvicorn. Starting with just `&` in an interactive shell can cause the process to enter a stopped/traced state (TNL) due to job control signals.

### Frontend
```bash
cd /home/ubuntu/repos/AutoCut-AI/frontend
npm install
npm run dev &
```
Frontend runs on http://localhost:5173

### Health Check
```bash
curl -s http://localhost:8000/health  # Backend
curl -s -o /dev/null -w "%{http_code}" http://localhost:5173  # Frontend
```

## Test Video Setup

YouTube downloads via yt-dlp might require cookies/authentication. As a workaround, create a synthetic test video:

```bash
mkdir -p /tmp/test_video
ffmpeg -f lavfi -i testsrc=duration=120:size=1920x1080:rate=30 \
  -f lavfi -i sine=frequency=440:duration=120 \
  -c:v libx264 -preset ultrafast -crf 28 \
  -c:a aac -b:a 128k \
  -t 120 -y /tmp/test_video/test_video.mp4

# Serve it via HTTP
cd /tmp/test_video && python3 -m http.server 9999 &
```

This creates a 120-second 1080p video (~5MB) at http://localhost:9999/test_video.mp4

## Known Issues

### Async/Blocking Bug
FastAPI `async def` endpoints must NOT call blocking functions (like `subprocess.run()`) directly — this freezes the entire uvicorn event loop. If analysis hangs or times out, check that all blocking calls in `main.py` are wrapped in `await asyncio.to_thread(function_name, args)`.

### Analysis Timing
Video analysis takes ~15-20 seconds for a 120s video. Clip generation with FFmpeg takes ~1-2 minutes per clip. Plan wait times accordingly.

## Testing the v2 Features

### Primary Flow
1. Paste video URL → Click "Analisar" → Wait ~20s for analysis
2. Select segment(s) → Click "Gerar N clipe" → Wait ~2 min for FFmpeg
3. Click "Publicar" on any clip card → Verify publish panel opens
4. Check auto-generated content per platform tab (TikTok/Instagram/YouTube)
5. Click "Agendar publicação" → Verify smart scheduler with suggestions
6. Test manual mode toggle → Verify datetime picker appears
7. Execute schedule → Verify green success banner
8. Click calendar icon in header → Verify schedule dashboard

### Content Generation Expectations
- **TikTok**: Title starts with emoji (🔥), hashtags include #fyp, #foryou
- **Instagram**: Title contains 🎬 and "Destaques", hashtags include #reels, #reelsinstagram
- **YouTube**: Title contains #shorts (no leading emoji), hashtags include #shorts, #youtubeshorts

### Smart Scheduler Expectations
- Automático mode: Shows 3 time suggestions with Portuguese day names (Segunda-feira, Terça-feira, etc.), engagement scores (percentages), and reasons
- Manual mode: Shows datetime picker, confirm button disabled until date selected

## Devin Secrets Needed
- No secrets required for local testing with synthetic video
- For real YouTube downloads: yt-dlp cookies (not currently configured)
- For real publishing: `YOUTUBE_CLIENT_ID`, `YOUTUBE_CLIENT_SECRET`, `TIKTOK_CLIENT_ID`, `TIKTOK_CLIENT_SECRET`, `INSTAGRAM_CLIENT_ID`, `INSTAGRAM_CLIENT_SECRET` (OAuth credentials)

## Lint & Build Commands
```bash
# Frontend lint
cd frontend && npm run lint

# Frontend build
cd frontend && npm run build

# No backend linter configured
```
