import { useState, useCallback } from 'react';
import {
  Scissors,
  Link,
  Search,
  Download,
  Sparkles,
  Clock,
  Film,
  Monitor,
  Square,
  Smartphone,
  AlertCircle,
  CheckCircle,
} from 'lucide-react';
import {
  analyzeVideo,
  generateClips,
  getClipDownloadUrl,
  type AnalyzeResponse,
  type SegmentInfo,
  type ClipInfo,
} from './api';
import './App.css';

type Step = 'input' | 'analyzing' | 'segments' | 'generating' | 'results';

interface FormatOption {
  ratio: string;
  label: string;
  icon: React.ReactNode;
}

const FORMAT_OPTIONS: FormatOption[] = [
  { ratio: '9:16', label: 'TikTok / Reels', icon: <Smartphone size={18} /> },
  { ratio: '1:1', label: 'Instagram', icon: <Square size={18} /> },
  { ratio: '16:9', label: 'YouTube', icon: <Monitor size={18} /> },
];

function formatTime(seconds: number): string {
  const mins = Math.floor(seconds / 60);
  const secs = Math.floor(seconds % 60);
  return `${mins}:${secs.toString().padStart(2, '0')}`;
}

function formatDuration(seconds: number): string {
  if (seconds < 60) return `${Math.round(seconds)}s`;
  const mins = Math.floor(seconds / 60);
  const secs = Math.round(seconds % 60);
  return `${mins}m ${secs}s`;
}

function App() {
  const [step, setStep] = useState<Step>('input');
  const [url, setUrl] = useState('');
  const [minDuration, setMinDuration] = useState(15);
  const [maxDuration, setMaxDuration] = useState(60);
  const [maxClips, setMaxClips] = useState(10);
  const [selectedFormats, setSelectedFormats] = useState<string[]>(['9:16']);
  const [error, setError] = useState<string | null>(null);

  const [analyzeResult, setAnalyzeResult] = useState<AnalyzeResponse | null>(null);
  const [selectedSegments, setSelectedSegments] = useState<Set<number>>(new Set());
  const [clips, setClips] = useState<ClipInfo[]>([]);
  const [progressMessage, setProgressMessage] = useState('');

  const toggleFormat = useCallback((ratio: string) => {
    setSelectedFormats((prev) => {
      if (prev.includes(ratio)) {
        if (prev.length === 1) return prev;
        return prev.filter((r) => r !== ratio);
      }
      return [...prev, ratio];
    });
  }, []);

  const handleAnalyze = useCallback(async () => {
    if (!url.trim()) return;

    setError(null);
    setStep('analyzing');
    setProgressMessage('Baixando e analisando o vídeo...');

    try {
      const result = await analyzeVideo(url, minDuration, maxDuration, maxClips);
      setAnalyzeResult(result);
      setSelectedSegments(new Set(result.segments.map((_, i) => i)));
      setStep('segments');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Erro ao analisar o vídeo');
      setStep('input');
    }
  }, [url, minDuration, maxDuration, maxClips]);

  const handleGenerate = useCallback(async () => {
    if (!analyzeResult || selectedSegments.size === 0) return;

    setError(null);
    setStep('generating');
    setProgressMessage('Gerando clipes nos formatos selecionados...');

    const segments = analyzeResult.segments
      .filter((_, i) => selectedSegments.has(i))
      .map((s) => ({ start: s.start, end: s.end }));

    try {
      const result = await generateClips(url, segments, selectedFormats);
      setClips(result.clips);
      setStep('results');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Erro ao gerar clipes');
      setStep('segments');
    }
  }, [analyzeResult, selectedSegments, url, selectedFormats]);

  const handleDownload = useCallback((clip: ClipInfo) => {
    const downloadUrl = getClipDownloadUrl(clip.download_url);
    const a = document.createElement('a');
    a.href = downloadUrl;
    a.download = clip.filename;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
  }, []);

  const toggleSegment = useCallback((index: number) => {
    setSelectedSegments((prev) => {
      const next = new Set(prev);
      if (next.has(index)) {
        next.delete(index);
      } else {
        next.add(index);
      }
      return next;
    });
  }, []);

  const selectAllSegments = useCallback(() => {
    if (analyzeResult) {
      setSelectedSegments(new Set(analyzeResult.segments.map((_, i) => i)));
    }
  }, [analyzeResult]);

  const deselectAllSegments = useCallback(() => {
    setSelectedSegments(new Set());
  }, []);

  const handleReset = useCallback(() => {
    setStep('input');
    setUrl('');
    setError(null);
    setAnalyzeResult(null);
    setSelectedSegments(new Set());
    setClips([]);
  }, []);

  return (
    <div className="app">
      {/* Header */}
      <header className="header">
        <div className="header-logo">
          <Scissors size={24} />
          <h1>AutoCut AI</h1>
        </div>
        <span className="header-tag">BETA</span>
      </header>

      {/* Main */}
      <main className="main">
        {/* Hero */}
        <div className="hero">
          <h2>Transforme vídeos longos em clipes virais</h2>
          <p>
            Cole o link de qualquer vídeo e nossa IA encontra os melhores
            momentos, gerando clipes prontos para TikTok, Reels e YouTube.
          </p>
        </div>

        {/* Error */}
        {error && (
          <div className="error-message">
            <AlertCircle size={18} />
            {error}
          </div>
        )}

        {/* Input Section */}
        {(step === 'input' || step === 'segments' || step === 'results') && (
          <div className="input-section">
            <div className="url-input-group">
              <div className="url-input-wrapper">
                <Link size={18} />
                <input
                  type="text"
                  className="url-input"
                  placeholder="Cole o link do vídeo (YouTube, Vimeo, Twitter, etc.)"
                  value={url}
                  onChange={(e) => setUrl(e.target.value)}
                  onKeyDown={(e) => e.key === 'Enter' && handleAnalyze()}
                  disabled={step !== 'input'}
                />
              </div>
              {step === 'input' ? (
                <button
                  className="btn-primary"
                  onClick={handleAnalyze}
                  disabled={!url.trim()}
                >
                  <Search size={18} />
                  Analisar
                </button>
              ) : (
                <button className="btn-secondary" onClick={handleReset}>
                  Novo vídeo
                </button>
              )}
            </div>

            {step === 'input' && (
              <div className="settings-row">
                <div className="setting-group">
                  <label className="setting-label">Duração mínima (seg)</label>
                  <input
                    type="number"
                    className="setting-input"
                    value={minDuration}
                    onChange={(e) => setMinDuration(Number(e.target.value))}
                    min={5}
                    max={120}
                  />
                </div>
                <div className="setting-group">
                  <label className="setting-label">Duração máxima (seg)</label>
                  <input
                    type="number"
                    className="setting-input"
                    value={maxDuration}
                    onChange={(e) => setMaxDuration(Number(e.target.value))}
                    min={10}
                    max={180}
                  />
                </div>
                <div className="setting-group">
                  <label className="setting-label">Máx. de clipes</label>
                  <input
                    type="number"
                    className="setting-input"
                    value={maxClips}
                    onChange={(e) => setMaxClips(Number(e.target.value))}
                    min={1}
                    max={20}
                  />
                </div>
                <div className="setting-group">
                  <label className="setting-label">Formatos</label>
                  <div className="format-selector">
                    {FORMAT_OPTIONS.map((fmt) => (
                      <button
                        key={fmt.ratio}
                        className={`format-btn ${selectedFormats.includes(fmt.ratio) ? 'active' : ''}`}
                        onClick={() => toggleFormat(fmt.ratio)}
                      >
                        <span className="ratio">{fmt.ratio}</span>
                        <span className="label">{fmt.label}</span>
                      </button>
                    ))}
                  </div>
                </div>
              </div>
            )}
          </div>
        )}

        {/* Video Info Bar */}
        {analyzeResult && step !== 'input' && (
          <div className="video-info-bar">
            <div className="info-item">
              <Film size={14} />
              <strong>{analyzeResult.video.title}</strong>
            </div>
            <div className="divider" />
            <div className="info-item">
              <Clock size={14} />
              {formatDuration(analyzeResult.video.duration)}
            </div>
            <div className="divider" />
            <div className="info-item">
              <Monitor size={14} />
              {analyzeResult.video.width}x{analyzeResult.video.height}
            </div>
          </div>
        )}

        {/* Progress */}
        {(step === 'analyzing' || step === 'generating') && (
          <div className="progress-section">
            <div className="progress-spinner" />
            <p className="progress-status">{progressMessage}</p>
            <div className="progress-bar-wrapper">
              <div
                className="progress-bar"
                style={{ width: step === 'analyzing' ? '60%' : '80%' }}
              />
            </div>
            <p className="progress-status" style={{ fontSize: '12px', marginTop: '8px' }}>
              {step === 'analyzing'
                ? 'Isso pode levar alguns minutos para vídeos longos...'
                : 'Processando seus clipes com FFmpeg...'}
            </p>
          </div>
        )}

        {/* Segments Selection */}
        {step === 'segments' && analyzeResult && (
          <div className="segments-section">
            <div className="segments-header">
              <h3>
                <Sparkles size={20} style={{ display: 'inline', verticalAlign: 'middle', marginRight: 8 }} />
                {analyzeResult.segments.length} segmentos encontrados
              </h3>
              <div className="segments-actions">
                <button className="btn-secondary" onClick={selectAllSegments}>
                  Selecionar todos
                </button>
                <button className="btn-secondary" onClick={deselectAllSegments}>
                  Limpar seleção
                </button>
                <button
                  className="btn-primary"
                  onClick={handleGenerate}
                  disabled={selectedSegments.size === 0}
                >
                  <Scissors size={16} />
                  Gerar {selectedSegments.size} clipe{selectedSegments.size !== 1 ? 's' : ''}
                </button>
              </div>
            </div>

            <div className="segment-list">
              {analyzeResult.segments.map((seg: SegmentInfo, index: number) => (
                <div
                  key={index}
                  className={`segment-card ${selectedSegments.has(index) ? 'selected' : ''}`}
                  onClick={() => toggleSegment(index)}
                >
                  <input
                    type="checkbox"
                    className="segment-checkbox"
                    checked={selectedSegments.has(index)}
                    onChange={() => toggleSegment(index)}
                  />
                  <div className="segment-index">{index + 1}</div>
                  <div className="segment-info">
                    <div className="segment-time">
                      {formatTime(seg.start)} → {formatTime(seg.end)}
                    </div>
                    <div className="segment-meta">
                      {formatDuration(seg.duration)} · {seg.reason}
                    </div>
                  </div>
                  <div className="segment-score">
                    <div className="score-bar">
                      <div className="score-fill" style={{ width: `${seg.score * 100}%` }} />
                    </div>
                    <span className="score-label">{Math.round(seg.score * 100)}%</span>
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Results */}
        {step === 'results' && clips.length > 0 && (
          <div className="results-section">
            <div className="results-header">
              <h3>
                <CheckCircle size={20} style={{ display: 'inline', verticalAlign: 'middle', marginRight: 8, color: 'var(--success)' }} />
                {clips.length} clipe{clips.length !== 1 ? 's' : ''} gerado{clips.length !== 1 ? 's' : ''}
              </h3>
              <button className="btn-secondary" onClick={handleReset}>
                Processar outro vídeo
              </button>
            </div>

            <div className="clip-grid">
              {clips.map((clip, index) => (
                <div key={index} className="clip-card">
                  <div className="clip-preview">
                    <video
                      src={getClipDownloadUrl(clip.download_url)}
                      controls
                      preload="metadata"
                    />
                    <span className="clip-format-badge">{clip.aspect_ratio}</span>
                  </div>
                  <div className="clip-info">
                    <div className="clip-title">
                      Clipe {clip.clip_index + 1} — {clip.format_label}
                    </div>
                    <div className="clip-details">
                      <span>
                        {formatTime(clip.start_time)} → {formatTime(clip.end_time)} ({formatDuration(clip.duration)})
                      </span>
                      <span>{clip.file_size_mb} MB</span>
                    </div>
                    <button
                      className="btn-download"
                      onClick={() => handleDownload(clip)}
                    >
                      <Download size={14} />
                      Baixar
                    </button>
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}
      </main>

      {/* Footer */}
      <footer className="footer">
        AutoCut AI — Transforme vídeos longos em conteúdo viral
      </footer>
    </div>
  );
}

export default App;
