# AutoCut AI

Transforme vídeos longos em clipes virais automaticamente. Nossa IA analisa o conteúdo, encontra os melhores momentos e gera clipes prontos para TikTok, Reels, YouTube Shorts e mais.

## Funcionalidades

- **Download automático**: Cole qualquer link de vídeo (YouTube, Vimeo, Twitter, etc.)
- **Análise inteligente**: Detecção de cenas e análise de energia de áudio para encontrar os momentos mais interessantes
- **Múltiplos formatos**: Gere clipes em 9:16 (TikTok/Reels), 1:1 (Instagram) e 16:9 (YouTube)
- **Enquadramento automático**: Crop e resize inteligente para cada formato
- **Preview e download**: Visualize e baixe cada clipe gerado

## Arquitetura

```
AutoCut-AI/
├── backend/               # FastAPI + Python
│   ├── main.py            # Servidor API
│   ├── analyzer.py        # Motor de análise (cenas, áudio)
│   ├── clipper.py          # Motor de corte e reframe (FFmpeg)
│   └── downloader.py       # Download via yt-dlp
├── frontend/              # React + Vite + TypeScript
│   └── src/
│       ├── App.tsx         # Interface principal
│       ├── api.ts          # Cliente da API
│       └── ...
└── README.md
```

## Pré-requisitos

- **Python 3.10+**
- **Node.js 18+**
- **FFmpeg** (instalado no sistema)

## Instalação

### Backend

```bash
cd backend
pip install -r requirements.txt
```

### Frontend

```bash
cd frontend
npm install
```

## Como Usar

### 1. Inicie o backend

```bash
cd backend
uvicorn backend.main:app --reload --host 0.0.0.0 --port 8000
```

### 2. Inicie o frontend

```bash
cd frontend
npm run dev
```

### 3. Acesse o app

Abra `http://localhost:5173` no navegador.

### 4. Processo

1. **Cole o link** de qualquer vídeo
2. **Configure** a duração dos clipes (15-180 seg) e quantidade máxima
3. **Selecione os formatos** desejados (9:16, 1:1, 16:9)
4. **Clique em Analisar** — a IA baixa e analisa o vídeo
5. **Escolha os segmentos** que deseja converter
6. **Gere os clipes** e faça download

## API

### `POST /api/analyze`
Baixa e analisa um vídeo para encontrar segmentos interessantes.

```json
{
  "url": "https://youtube.com/watch?v=...",
  "min_clip_duration": 15,
  "max_clip_duration": 60,
  "max_clips": 10
}
```

### `POST /api/generate`
Gera clipes a partir dos segmentos selecionados.

```json
{
  "url": "https://youtube.com/watch?v=...",
  "segments": [{"start": 10.5, "end": 45.2}],
  "aspect_ratios": ["9:16", "1:1"]
}
```

### `GET /api/health`
Health check do servidor.

## Tecnologias

- **Backend**: FastAPI, yt-dlp, FFmpeg, NumPy, SciPy, OpenCV (SceneDetect)
- **Frontend**: React, TypeScript, Vite, Lucide Icons
- **Processamento**: FFmpeg (libx264, AAC), detecção de cenas, análise de energia de áudio
