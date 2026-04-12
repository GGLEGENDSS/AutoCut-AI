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
  Send,
  Calendar,
  Zap,
  Hash,
  FileText,
  ExternalLink,
  X,
  RefreshCw,
} from 'lucide-react';
import {
  analyzeVideo,
  generateClips,
  generateContentAllPlatforms,
  getClipDownloadUrl,
  schedulePost,
  getScheduleSuggestions,
  getScheduledPosts,
  cancelScheduledPost,
  type AnalyzeResponse,
  type SegmentInfo,
  type ClipInfo,
  type GeneratedContent,
  type ScheduleSuggestion,
  type ScheduledPost,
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

const PLATFORM_ICONS: Record<string, React.ReactNode> = {
  tiktok: <Smartphone size={16} />,
  instagram: <Square size={16} />,
  youtube: <Monitor size={16} />,
};

const PLATFORM_LABELS: Record<string, string> = {
  tiktok: 'TikTok',
  instagram: 'Instagram',
  youtube: 'YouTube',
};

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

function formatScheduleTime(isoString: string): string {
  const date = new Date(isoString);
  return date.toLocaleString('pt-BR', {
    weekday: 'short',
    day: '2-digit',
    month: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
  });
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

  // Publishing state
  const [publishingClip, setPublishingClip] = useState<ClipInfo | null>(null);
  const [generatedContent, setGeneratedContent] = useState<Record<string, GeneratedContent> | null>(null);
  const [selectedPlatform, setSelectedPlatform] = useState<string>('tiktok');
  const [editTitle, setEditTitle] = useState('');
  const [editDescription, setEditDescription] = useState('');
  const [editHashtags, setEditHashtags] = useState<string[]>([]);
  const [contentLoading, setContentLoading] = useState(false);

  // Scheduling state
  const [showScheduler, setShowScheduler] = useState(false);
  const [scheduleMode, setScheduleMode] = useState<'smart' | 'manual'>('smart');
  const [schedulePlatforms, setSchedulePlatforms] = useState<string[]>(['tiktok']);
  const [suggestions, setSuggestions] = useState<ScheduleSuggestion[]>([]);
  const [manualDateTime, setManualDateTime] = useState('');
  const [scheduleLoading, setScheduleLoading] = useState(false);
  const [scheduleSuccess, setScheduleSuccess] = useState<string | null>(null);

  // Schedule view state
  const [showScheduleView, setShowScheduleView] = useState(false);
  const [scheduledPosts, setScheduledPosts] = useState<ScheduledPost[]>([]);
  const [scheduleViewLoading, setScheduleViewLoading] = useState(false);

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
    setPublishingClip(null);
    setGeneratedContent(null);
    setShowScheduler(false);
    setScheduleSuccess(null);
  }, []);

  // --- Publishing handlers ---

  const handleOpenPublish = useCallback(async (clip: ClipInfo) => {
    setPublishingClip(clip);
    setContentLoading(true);
    setScheduleSuccess(null);
    setShowScheduler(false);

    try {
      const videoTitle = analyzeResult?.video.title || 'Video';
      const segment = analyzeResult?.segments[clip.clip_index];
      const score = segment?.score || 0.5;

      const content = await generateContentAllPlatforms(
        videoTitle,
        clip.clip_index,
        clip.start_time,
        clip.end_time,
        score,
        clip.format_label,
        clip.aspect_ratio,
      );

      setGeneratedContent(content);
      const firstPlatform = 'tiktok';
      setSelectedPlatform(firstPlatform);
      if (content[firstPlatform]) {
        setEditTitle(content[firstPlatform].title);
        setEditDescription(content[firstPlatform].description);
        setEditHashtags(content[firstPlatform].hashtags);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Erro ao gerar conteúdo');
    } finally {
      setContentLoading(false);
    }
  }, [analyzeResult]);

  const handlePlatformChange = useCallback((platform: string) => {
    setSelectedPlatform(platform);
    if (generatedContent && generatedContent[platform]) {
      setEditTitle(generatedContent[platform].title);
      setEditDescription(generatedContent[platform].description);
      setEditHashtags(generatedContent[platform].hashtags);
    }
  }, [generatedContent]);

  const handleClosePublish = useCallback(() => {
    setPublishingClip(null);
    setGeneratedContent(null);
    setShowScheduler(false);
    setScheduleSuccess(null);
  }, []);

  // --- Scheduling handlers ---

  const handleOpenScheduler = useCallback(async () => {
    setShowScheduler(true);
    setSchedulePlatforms([selectedPlatform]);
    setScheduleLoading(true);

    try {
      const result = await getScheduleSuggestions(selectedPlatform, 5, -3);
      setSuggestions(result.suggestions);
    } catch {
      setSuggestions([]);
    } finally {
      setScheduleLoading(false);
    }
  }, [selectedPlatform]);

  const toggleSchedulePlatform = useCallback((platform: string) => {
    setSchedulePlatforms((prev) => {
      if (prev.includes(platform)) {
        if (prev.length === 1) return prev;
        return prev.filter((p) => p !== platform);
      }
      return [...prev, platform];
    });
  }, []);

  const handleSchedule = useCallback(async () => {
    if (!publishingClip) return;
    setScheduleLoading(true);
    setError(null);

    try {
      const result = await schedulePost(
        publishingClip.download_url,
        editTitle,
        editDescription,
        editHashtags,
        schedulePlatforms,
        scheduleMode,
        scheduleMode === 'manual' ? manualDateTime : undefined,
        -3,
      );

      const platformNames = result.scheduled.map(
        (s) => `${PLATFORM_LABELS[s.platform]} (${formatScheduleTime(s.scheduled_time)})`
      );
      setScheduleSuccess(`Agendado para: ${platformNames.join(', ')}`);
      setShowScheduler(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Erro ao agendar');
    } finally {
      setScheduleLoading(false);
    }
  }, [publishingClip, editTitle, editDescription, editHashtags, schedulePlatforms, scheduleMode, manualDateTime]);

  // --- Schedule View ---

  const handleLoadSchedule = useCallback(async () => {
    setScheduleViewLoading(true);
    try {
      const result = await getScheduledPosts();
      setScheduledPosts(result.posts);
    } catch {
      setScheduledPosts([]);
    } finally {
      setScheduleViewLoading(false);
    }
  }, []);

  const handleCancelPost = useCallback(async (postId: string) => {
    try {
      await cancelScheduledPost(postId);
      setScheduledPosts((prev) => prev.filter((p) => p.id !== postId));
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Erro ao cancelar');
    }
  }, []);

  return (
    <div className="app">
      {/* Header */}
      <header className="header">
        <div className="header-logo">
          <Scissors size={24} />
          <h1>AutoCut AI</h1>
        </div>
        <div className="header-right">
          <button
            className="btn-icon"
            onClick={() => { setShowScheduleView(!showScheduleView); if (!showScheduleView) handleLoadSchedule(); }}
            title="Ver agendamentos"
          >
            <Calendar size={18} />
          </button>
          <span className="header-tag">BETA</span>
        </div>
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

        {/* Schedule View Modal */}
        {showScheduleView && (
          <div className="schedule-view-section">
            <div className="schedule-view-header">
              <h3>
                <Calendar size={20} style={{ display: 'inline', verticalAlign: 'middle', marginRight: 8 }} />
                Agendamentos
              </h3>
              <div className="schedule-view-actions">
                <button className="btn-icon" onClick={handleLoadSchedule} title="Atualizar">
                  <RefreshCw size={16} className={scheduleViewLoading ? 'spinning' : ''} />
                </button>
                <button className="btn-icon" onClick={() => setShowScheduleView(false)}>
                  <X size={16} />
                </button>
              </div>
            </div>

            {scheduledPosts.length === 0 ? (
              <div className="empty-schedule">
                <Calendar size={32} />
                <p>Nenhum agendamento encontrado</p>
              </div>
            ) : (
              <div className="scheduled-posts-list">
                {scheduledPosts.map((post) => (
                  <div key={post.id} className={`scheduled-post-card ${post.status}`}>
                    <div className="scheduled-post-platform">
                      {PLATFORM_ICONS[post.platform]}
                      <span>{PLATFORM_LABELS[post.platform]}</span>
                    </div>
                    <div className="scheduled-post-info">
                      <div className="scheduled-post-title">{post.title}</div>
                      <div className="scheduled-post-time">
                        <Clock size={12} />
                        {formatScheduleTime(post.scheduled_time)}
                      </div>
                    </div>
                    <div className="scheduled-post-status">
                      <span className={`status-badge ${post.status}`}>
                        {post.status === 'scheduled' ? 'Agendado' :
                         post.status === 'published' ? 'Publicado' :
                         post.status === 'failed' ? 'Falhou' :
                         post.status === 'publishing' ? 'Publicando...' : post.status}
                      </span>
                      {post.status === 'scheduled' && (
                        <button className="btn-cancel-small" onClick={() => handleCancelPost(post.id)}>
                          <X size={12} />
                        </button>
                      )}
                      {post.result?.post_url && (
                        <a href={post.result.post_url} target="_blank" rel="noopener noreferrer" className="btn-icon">
                          <ExternalLink size={12} />
                        </a>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}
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
                    <div className="clip-actions-row">
                      <button
                        className="btn-download"
                        onClick={() => handleDownload(clip)}
                      >
                        <Download size={14} />
                        Baixar
                      </button>
                      <button
                        className="btn-publish"
                        onClick={() => handleOpenPublish(clip)}
                      >
                        <Send size={14} />
                        Publicar
                      </button>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Publish/Schedule Panel */}
        {publishingClip && (
          <div className="publish-panel">
            <div className="publish-panel-header">
              <h3>
                <Send size={20} style={{ display: 'inline', verticalAlign: 'middle', marginRight: 8 }} />
                Publicar Clipe
              </h3>
              <button className="btn-icon" onClick={handleClosePublish}>
                <X size={18} />
              </button>
            </div>

            {contentLoading ? (
              <div className="publish-loading">
                <div className="progress-spinner" />
                <p>Gerando título, descrição e hashtags...</p>
              </div>
            ) : (
              <>
                {/* Platform Tabs */}
                <div className="platform-tabs">
                  {['tiktok', 'instagram', 'youtube'].map((platform) => (
                    <button
                      key={platform}
                      className={`platform-tab ${selectedPlatform === platform ? 'active' : ''}`}
                      onClick={() => handlePlatformChange(platform)}
                    >
                      {PLATFORM_ICONS[platform]}
                      <span>{PLATFORM_LABELS[platform]}</span>
                    </button>
                  ))}
                </div>

                {/* Content Editor */}
                <div className="content-editor">
                  <div className="editor-field">
                    <label>
                      <FileText size={14} />
                      Título
                    </label>
                    <input
                      type="text"
                      className="editor-input"
                      value={editTitle}
                      onChange={(e) => setEditTitle(e.target.value)}
                      placeholder="Título do post"
                    />
                  </div>

                  <div className="editor-field">
                    <label>
                      <FileText size={14} />
                      Descrição
                    </label>
                    <textarea
                      className="editor-textarea"
                      value={editDescription}
                      onChange={(e) => setEditDescription(e.target.value)}
                      placeholder="Descrição do post"
                      rows={6}
                    />
                  </div>

                  <div className="editor-field">
                    <label>
                      <Hash size={14} />
                      Hashtags
                    </label>
                    <div className="hashtags-display">
                      {editHashtags.map((tag, i) => (
                        <span key={i} className="hashtag-chip">
                          {tag}
                          <button
                            className="hashtag-remove"
                            onClick={() => setEditHashtags((prev) => prev.filter((_, j) => j !== i))}
                          >
                            <X size={10} />
                          </button>
                        </span>
                      ))}
                    </div>
                  </div>
                </div>

                {/* Success Message */}
                {scheduleSuccess && (
                  <div className="schedule-success">
                    <CheckCircle size={16} />
                    {scheduleSuccess}
                  </div>
                )}

                {/* Action Buttons */}
                <div className="publish-actions">
                  <button className="btn-schedule" onClick={handleOpenScheduler}>
                    <Calendar size={16} />
                    Agendar publicação
                  </button>
                </div>

                {/* Scheduler Panel */}
                {showScheduler && (
                  <div className="scheduler-panel">
                    <div className="scheduler-header">
                      <h4>
                        <Zap size={16} />
                        Agendamento inteligente
                      </h4>
                    </div>

                    {/* Schedule Mode Toggle */}
                    <div className="schedule-mode-toggle">
                      <button
                        className={`mode-btn ${scheduleMode === 'smart' ? 'active' : ''}`}
                        onClick={() => setScheduleMode('smart')}
                      >
                        <Zap size={14} />
                        Automático
                      </button>
                      <button
                        className={`mode-btn ${scheduleMode === 'manual' ? 'active' : ''}`}
                        onClick={() => setScheduleMode('manual')}
                      >
                        <Calendar size={14} />
                        Manual
                      </button>
                    </div>

                    {/* Platform Selection for Schedule */}
                    <div className="schedule-platforms">
                      <label className="schedule-label">Plataformas:</label>
                      <div className="schedule-platform-chips">
                        {['tiktok', 'instagram', 'youtube'].map((platform) => (
                          <button
                            key={platform}
                            className={`platform-chip ${schedulePlatforms.includes(platform) ? 'active' : ''}`}
                            onClick={() => toggleSchedulePlatform(platform)}
                          >
                            {PLATFORM_ICONS[platform]}
                            {PLATFORM_LABELS[platform]}
                          </button>
                        ))}
                      </div>
                    </div>

                    {scheduleMode === 'smart' ? (
                      <div className="smart-suggestions">
                        {scheduleLoading ? (
                          <div className="suggestions-loading">
                            <div className="progress-spinner" style={{ width: 20, height: 20 }} />
                            <span>Calculando melhores horários...</span>
                          </div>
                        ) : suggestions.length > 0 ? (
                          <>
                            <p className="suggestions-info">
                              Horários com maior engajamento para {schedulePlatforms.map((p) => PLATFORM_LABELS[p]).join(', ')}:
                            </p>
                            <div className="suggestion-list">
                              {suggestions.slice(0, 3).map((s, i) => (
                                <div key={i} className="suggestion-card">
                                  <div className="suggestion-time">
                                    <Clock size={14} />
                                    <strong>{s.day_name}</strong> às <strong>{s.time_display}</strong>
                                  </div>
                                  <div className="suggestion-reason">{s.reason}</div>
                                  <div className="suggestion-score">
                                    <div className="score-bar small">
                                      <div className="score-fill" style={{ width: `${s.score * 100}%` }} />
                                    </div>
                                    <span>{Math.round(s.score * 100)}%</span>
                                  </div>
                                </div>
                              ))}
                            </div>
                          </>
                        ) : (
                          <p className="suggestions-info">
                            O agendamento automático escolherá os melhores horários para cada plataforma.
                          </p>
                        )}
                      </div>
                    ) : (
                      <div className="manual-schedule">
                        <label className="schedule-label">Data e horário:</label>
                        <input
                          type="datetime-local"
                          className="datetime-input"
                          value={manualDateTime}
                          onChange={(e) => setManualDateTime(e.target.value)}
                        />
                      </div>
                    )}

                    <button
                      className="btn-primary btn-schedule-confirm"
                      onClick={handleSchedule}
                      disabled={scheduleLoading || (scheduleMode === 'manual' && !manualDateTime)}
                    >
                      {scheduleLoading ? (
                        <>
                          <div className="progress-spinner" style={{ width: 16, height: 16 }} />
                          Agendando...
                        </>
                      ) : (
                        <>
                          <Calendar size={16} />
                          {scheduleMode === 'smart'
                            ? `Agendar automaticamente (${schedulePlatforms.length} plataforma${schedulePlatforms.length > 1 ? 's' : ''})`
                            : 'Agendar para horário selecionado'}
                        </>
                      )}
                    </button>
                  </div>
                )}
              </>
            )}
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
