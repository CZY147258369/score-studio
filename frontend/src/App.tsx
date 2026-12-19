import React, { useEffect, useMemo, useRef, useState } from 'react'
import {
  Download,
  FileAudio,
  Pause,
  Play,
  RefreshCw,
  Square,
  Trash2,
  Upload,
  Volume2,
  VolumeX,
} from 'lucide-react'
import { StudioMixerEngine } from './audio/mixerEngine'
import { ExportDrawer } from './components/ExportDrawer'
import { ScoreViewport } from './components/ScoreViewport'
import { VisualizerCanvas } from './components/VisualizerCanvas'
import { RenderStage } from './pages/RenderStage'
import {
  HardwareProfile,
  JobState,
  QualityPreset,
  TRACK_COLORS,
  TRACK_LABELS,
  TimelineData,
  TrackName,
  VideoRenderRequest,
  VocalVoice,
} from './types/score'

const VOCAL_VOICES: Array<{ value: VocalVoice; label: string }> = [
  { value: 'flute', label: '长笛 Flute（默认）' },
  { value: 'violin', label: '小提琴 Violin' },
  { value: 'synth_lead', label: '柔和合成领奏' },
  { value: 'choir', label: '人声合唱 Choir' },
]

export const App: React.FC = () => {
  // Route dedicated headless Edge video capture stage
  if (window.location.pathname === '/render-stage') {
    return <RenderStage />
  }

  const [hw, setHw] = useState<HardwareProfile | null>(null)
  const [jobs, setJobs] = useState<JobState[]>([])
  const [activeJobId, setActiveJobId] = useState<string | null>(null)
  const [timeline, setTimeline] = useState<TimelineData | null>(null)

  // Upload options
  const [quality, setQuality] = useState<QualityPreset>('high')
  const [autoVideo, setAutoVideo] = useState(false)
  const [dragOver, setDragOver] = useState(false)
  const [uploadError, setUploadError] = useState<string | null>(null)
  const fileInputRef = useRef<HTMLInputElement | null>(null)

  // Playback & studio state
  const mixerRef = useRef(new StudioMixerEngine())
  const [playing, setPlaying] = useState(false)
  const [abMode, setAbMode] = useState<'ai' | 'original'>('ai')
  const [rate, setRate] = useState(1.0)
  const [curTime, setCurTime] = useState(0)
  const [focusTrack, setFocusTrack] = useState<TrackName | 'ensemble'>('ensemble')
  const [showJianpu, setShowJianpu] = useState(false)
  const [vocalVoice, setVocalVoice] = useState<VocalVoice>('flute')
  const [switchingVoice, setSwitchingVoice] = useState(false)
  const [showExport, setShowExport] = useState(false)
  const [mixTick, setMixTick] = useState(0)

  const activeJob = useMemo(() => jobs.find((j) => j.job_id === activeJobId) || null, [jobs, activeJobId])

  const refreshJobs = async () => {
    const res = await fetch('/api/jobs')
    if (res.ok) {
      const list: JobState[] = await res.json()
      setJobs(list)
      if (!activeJobId && list.length > 0) setActiveJobId(list[0].job_id)
    }
  }

  useEffect(() => {
    fetch('/api/system').then((r) => r.json()).then(setHw).catch(() => {})
    refreshJobs()
    const timer = setInterval(() => {
      refreshJobs()
      fetch('/api/system').then((r) => r.json()).then(setHw).catch(() => {})
    }, 3000)
    return () => clearInterval(timer)
  }, [])

  // Load timeline + audio stems when active job becomes ready
  useEffect(() => {
    if (!activeJob || activeJob.completed_stage < 5) {
      setTimeline(null)
      mixerRef.current.stop()
      setPlaying(false)
      return
    }
    setVocalVoice(activeJob.config.vocal_voice || 'flute')
    fetch(`/api/jobs/${activeJob.job_id}/timeline`)
      .then((r) => r.json())
      .then((tl: TimelineData) => {
        setTimeline(tl)
        mixerRef.current.loadJob(activeJob.job_id, tl.tracks, activeJob.config.vocal_voice || 'flute', tl.duration_sec)
        setCurTime(0)
      })
      .catch(() => {})
  }, [activeJob?.job_id, activeJob?.completed_stage])

  // Sync playhead UI at 30fps while playing
  useEffect(() => {
    if (!playing) return
    let raf = 0
    const tick = () => {
      const t = mixerRef.current.getCurrentTime()
      setCurTime(t)
      if (timeline && t >= timeline.duration_sec - 0.05) {
        mixerRef.current.pause()
        setPlaying(false)
        return
      }
      raf = requestAnimationFrame(tick)
    }
    raf = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(raf)
  }, [playing, timeline])

  const handleUploadFile = async (file: File) => {
    setUploadError(null)
    const fd = new FormData()
    fd.append('file', file)
    fd.append('quality', quality)
    fd.append('auto_render_video', String(autoVideo))
    fd.append('vocal_voice', vocalVoice)
    const res = await fetch('/api/jobs', { method: 'POST', body: fd })
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: '上传失败' }))
      setUploadError(err.detail || '上传失败')
      return
    }
    const created: JobState = await res.json()
    await refreshJobs()
    setActiveJobId(created.job_id)
  }

  const togglePlay = async () => {
    if (!timeline) return
    if (playing) {
      mixerRef.current.pause()
      setPlaying(false)
    } else {
      await mixerRef.current.play()
      setPlaying(true)
    }
  }

  const handleSwitchVocalVoice = async (v: VocalVoice) => {
    if (!activeJob) return
    setVocalVoice(v)
    setSwitchingVoice(true)
    try {
      const r = await fetch(`/api/jobs/${activeJob.job_id}/vocal-voice?voice=${v}`, { method: 'POST' })
      if (r.ok) {
        mixerRef.current.reloadVocalStem(v)
      }
    } finally {
      setSwitchingVoice(false)
    }
  }

  const handleRenderVideo = async (req: VideoRenderRequest) => {
    if (!activeJob) return
    await fetch(`/api/jobs/${activeJob.job_id}/render-video`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(req),
    })
    await refreshJobs()
  }

  const musicXmlUrl = useMemo(() => {
    if (!activeJob || activeJob.completed_stage < 4) return null
    const tr = focusTrack === 'ensemble' ? '' : focusTrack
    return `/api/jobs/${activeJob.job_id}/score.musicxml?tracks=${tr}&jianpu=${showJianpu ? 1 : 0}`
  }, [activeJob?.job_id, activeJob?.completed_stage, focusTrack, showJianpu])

  const fmt = (sec: number) => `${Math.floor(sec / 60)}:${String(Math.floor(sec % 60)).padStart(2, '0')}`

  return (
    <div className="studio-layout">
      {/* Left Sidebar: Upload + Queue + Hardware Status */}
      <aside className="sidebar">
        <div className="brand">
          <div>
            <div className="brand-title">AI 扒谱工作室</div>
            <div className="brand-sub">ScoreStudio · 全离线绿色版</div>
          </div>
          {hw && (
            <span className={`hw-badge ${hw.device === 'cpu' ? 'cpu' : ''}`} title={hw.driver_note}>
              {hw.device === 'cuda' ? 'GPU 加速' : 'CPU 模式'}
            </span>
          )}
        </div>

        {hw && (
          <div style={{ fontSize: 11, color: 'var(--text-secondary)', lineHeight: 1.5 }}>
            {hw.device === 'cuda' ? hw.gpu_name : hw.driver_note}
            <br />
            可用内存：{hw.ram_free_gb.toFixed(1)} / {hw.ram_total_gb.toFixed(1)} GB · 严格单模型串行保护
          </div>
        )}

        {/* Upload dropzone */}
        <div
          className={`dropzone ${dragOver ? 'dragover' : ''}`}
          onDragOver={(e) => { e.preventDefault(); setDragOver(true) }}
          onDragLeave={() => setDragOver(false)}
          onDrop={(e) => {
            e.preventDefault(); setDragOver(false)
            const f = e.dataTransfer.files?.[0]
            if (f) handleUploadFile(f)
          }}
        >
          <input
            ref={fileInputRef}
            type="file"
            accept=".mp3,.wav,.flac,.m4a,.ogg,.aac"
            style={{ display: 'none' }}
            onChange={(e) => {
              const f = e.target.files?.[0]
              if (f) handleUploadFile(f)
              e.target.value = ''
            }}
          />
          <Upload size={22} color="#e5a93c" style={{ marginBottom: 6 }} />
          <div style={{ fontSize: 13, fontWeight: 600 }}>拖入一首歌，或点击导入</div>
          <div style={{ fontSize: 11, color: 'var(--text-secondary)', margin: '4px 0 10px' }}>支持 MP3 / WAV / FLAC / M4A / OGG</div>
          <div style={{ display: 'flex', gap: 6, justifyContent: 'center', marginBottom: 8 }}>
            <button className={`btn sm ${quality === 'high' ? 'active' : ''}`} onClick={() => setQuality('high')}>高精精扒</button>
            <button className={`btn sm ${quality === 'fast' ? 'active' : ''}`} onClick={() => setQuality('fast')}>极速预览</button>
          </div>
          <label style={{ fontSize: 11, color: 'var(--text-secondary)', display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 5, marginBottom: 10 }}>
            <input type="checkbox" checked={autoVideo} onChange={(e) => setAutoVideo(e.target.checked)} />
            扒完自动生成默认 16:9 合奏视频
          </label>
          <button className="btn primary" style={{ width: '100%' }} onClick={() => fileInputRef.current?.click()}>
            <FileAudio size={14} /> 选择音频文件开始扒谱
          </button>
          {uploadError && <div style={{ color: 'var(--accent-rose)', fontSize: 11, marginTop: 8 }}>{uploadError}</div>}
        </div>

        {/* Job History */}
        <div style={{ fontSize: 12, color: 'var(--text-secondary)', fontWeight: 600 }}>任务列表（{jobs.length}）</div>
        <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
          {jobs.map((j) => (
            <div
              key={j.job_id}
              className={`job-card ${j.job_id === activeJobId ? 'selected' : ''}`}
              onClick={() => setActiveJobId(j.job_id)}
            >
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 6 }}>
                <span style={{ fontSize: 13, fontWeight: 600, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                  {j.title}
                </span>
                <button
                  className="btn sm"
                  style={{ padding: '2px 5px' }}
                  title="删除任务"
                  onClick={async (e) => {
                    e.stopPropagation()
                    await fetch(`/api/jobs/${j.job_id}`, { method: 'DELETE' })
                    if (activeJobId === j.job_id) setActiveJobId(null)
                    refreshJobs()
                  }}
                >
                  <Trash2 size={11} />
                </button>
              </div>
              <div style={{ fontSize: 11, color: 'var(--text-secondary)' }}>
                {j.progress.stage_name} · {j.config.quality === 'high' ? '高精档' : '极速档'}
              </div>
              {(j.status === 'running' || j.status === 'rendering_video' || j.status === 'queued') && (
                <div className="progress-track">
                  <div className="progress-fill" style={{ width: `${Math.max(4, j.progress.percent)}%` }} />
                </div>
              )}
              {j.status === 'failed' && (
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: 2 }}>
                  <span style={{ fontSize: 11, color: 'var(--accent-rose)' }}>失败</span>
                  <button
                    className="btn sm"
                    onClick={async (e) => {
                      e.stopPropagation()
                      await fetch(`/api/jobs/${j.job_id}/retry`, { method: 'POST' })
                      refreshJobs()
                    }}
                  >
                    <RefreshCw size={11} /> 断点续跑
                  </button>
                </div>
              )}
            </div>
          ))}
        </div>
      </aside>

      {/* Main Studio Area */}
      <main className="main-area">
        {/* Top Transport Bar */}
        <header className="transport-bar">
          <button className="btn primary" disabled={!timeline} onClick={togglePlay}>
            {playing ? <Pause size={15} /> : <Play size={15} />}
            {playing ? '暂停' : '播放'}
          </button>
          <button className="btn sm" disabled={!timeline} onClick={() => { mixerRef.current.stop(); setPlaying(false); setCurTime(0) }}>
            <Square size={13} />
          </button>

          {/* Seek slider */}
          <div style={{ display: 'flex', alignItems: 'center', gap: 8, flex: 1 }}>
            <span style={{ fontSize: 12, fontVariantNumeric: 'tabular-nums', color: 'var(--text-secondary)' }}>{fmt(curTime)}</span>
            <input
              type="range"
              min={0}
              max={timeline?.duration_sec || 1}
              step={0.05}
              value={curTime}
              disabled={!timeline}
              style={{ flex: 1, accentColor: '#e5a93c' }}
              onChange={(e) => {
                const v = Number(e.target.value)
                mixerRef.current.seek(v)
                setCurTime(v)
              }}
            />
            <span style={{ fontSize: 12, fontVariantNumeric: 'tabular-nums', color: 'var(--text-secondary)' }}>{fmt(timeline?.duration_sec || 0)}</span>
          </div>

          {/* Original vs AI A/B Toggle */}
          <div style={{ display: 'flex', gap: 4, background: '#121316', padding: 3, borderRadius: 8, border: '1px solid var(--border-subtle)' }}>
            <button
              className={`btn sm ${abMode === 'ai' ? 'primary' : ''}`}
              onClick={() => { setAbMode('ai'); mixerRef.current.setMode('ai') }}
            >
              AI 采样演奏
            </button>
            <button
              className={`btn sm ${abMode === 'original' ? 'active' : ''}`}
              onClick={() => { setAbMode('original'); mixerRef.current.setMode('original') }}
            >
              原曲对比
            </button>
          </div>

          {/* Speed control */}
          <label style={{ fontSize: 12, color: 'var(--text-secondary)', display: 'flex', alignItems: 'center', gap: 6 }}>
            变速 {rate.toFixed(2)}x
            <input
              type="range"
              min={0.5}
              max={1.5}
              step={0.05}
              value={rate}
              style={{ width: 76, accentColor: '#2dd4bf' }}
              onChange={(e) => {
                const r = Number(e.target.value)
                setRate(r)
                mixerRef.current.setRate(r)
              }}
            />
          </label>

          <button className="btn primary" disabled={!activeJob || activeJob.completed_stage < 5} onClick={() => setShowExport(true)}>
            <Download size={14} /> 导出谱子与视频
          </button>
        </header>

        {/* Workspace Body */}
        {!activeJob ? (
          <div style={{ flex: 1, display: 'flex', alignItems: 'center', justifyContent: 'center', flexDirection: 'column', gap: 10, color: 'var(--text-secondary)' }}>
            <FileAudio size={44} color="#e5a93c" />
            <div style={{ fontSize: 16, color: 'var(--text-primary)', fontWeight: 600 }}>拖入任意歌曲开始自动分轨扒谱</div>
            <div style={{ fontSize: 13 }}>自动分出人声、钢琴、吉他、贝斯、鼓组与其他乐器 · 支持乐谱导出、采样演奏与横竖屏动态视频</div>
          </div>
        ) : activeJob.completed_stage < 5 ? (
          <div style={{ flex: 1, display: 'flex', alignItems: 'center', justifyContent: 'center', flexDirection: 'column', gap: 14, padding: 32 }}>
            <strong style={{ fontSize: 18 }}>{activeJob.title}</strong>
            <div style={{ fontSize: 14, color: 'var(--accent-gold)' }}>
              阶段 {activeJob.progress.stage}/5 · {activeJob.progress.stage_name}
            </div>
            <div className="progress-track" style={{ width: 420, maxWidth: '85vw', height: 8 }}>
              <div className="progress-fill" style={{ width: `${Math.max(5, activeJob.progress.percent)}%` }} />
            </div>
            <div style={{ fontSize: 13, color: 'var(--text-secondary)' }}>{activeJob.progress.message}</div>
            {activeJob.error && <div style={{ fontSize: 12, color: 'var(--accent-rose)', maxWidth: 520 }}>{activeJob.error}</div>}
            <div style={{ display: 'flex', gap: 8 }}>
              {(activeJob.status === 'running' || activeJob.status === 'queued') && (
                <button className="btn" onClick={() => fetch(`/api/jobs/${activeJob.job_id}/cancel`, { method: 'POST' }).then(refreshJobs)}>
                  取消任务
                </button>
              )}
              {(activeJob.status === 'failed' || activeJob.status === 'cancelled') && (
                <button className="btn primary" onClick={() => fetch(`/api/jobs/${activeJob.job_id}/retry`, { method: 'POST' }).then(refreshJobs)}>
                  从阶段 {activeJob.completed_stage + 1} 断点续跑
                </button>
              )}
            </div>
          </div>
        ) : (
          <div className="workspace-body">
            {/* Left Track Mixer */}
            <section className="mixer-panel">
              <div style={{ fontSize: 12, color: 'var(--text-secondary)', fontWeight: 600 }}>
                谱面视图与 6 轨混音台
              </div>
              <button
                className={`btn sm ${focusTrack === 'ensemble' ? 'active' : ''}`}
                onClick={() => setFocusTrack('ensemble')}
              >
                全乐队总谱视图
              </button>

              {(timeline?.tracks || []).map((t) => {
                const st = mixerRef.current.getTrackState(t)
                return (
                  <div
                    key={`${t}-${mixTick}`}
                    style={{
                      padding: 9,
                      borderRadius: 8,
                      background: focusTrack === t ? 'rgba(229,169,60,0.12)' : 'var(--bg-elevated)',
                      border: `1px solid ${focusTrack === t ? 'rgba(229,169,60,0.5)' : 'transparent'}`,
                      display: 'flex',
                      flexDirection: 'column',
                      gap: 6,
                    }}
                  >
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                      <button
                        style={{ background: 'none', border: 'none', color: 'var(--text-primary)', fontWeight: 600, fontSize: 13, display: 'flex', alignItems: 'center', gap: 6, padding: 0 }}
                        onClick={() => setFocusTrack(t)}
                      >
                        <span style={{ width: 8, height: 8, borderRadius: 99, background: TRACK_COLORS[t] }} />
                        {TRACK_LABELS[t]}
                      </button>
                      <div style={{ display: 'flex', gap: 4 }}>
                        <button
                          className={`btn sm ${st.solo ? 'primary' : ''}`}
                          style={{ padding: '2px 6px', fontSize: 11 }}
                          onClick={() => { mixerRef.current.setTrackState(t, { solo: !st.solo }); setMixTick((x) => x + 1) }}
                        >
                          S
                        </button>
                        <button
                          className={`btn sm ${st.muted ? 'active' : ''}`}
                          style={{ padding: '2px 5px', fontSize: 11 }}
                          onClick={() => { mixerRef.current.setTrackState(t, { muted: !st.muted }); setMixTick((x) => x + 1) }}
                        >
                          {st.muted ? <VolumeX size={11} /> : <Volume2 size={11} />}
                        </button>
                      </div>
                    </div>
                    <input
                      type="range"
                      min={0}
                      max={1}
                      step={0.05}
                      value={st.volume}
                      style={{ width: '100%', accentColor: TRACK_COLORS[t] }}
                      onChange={(e) => { mixerRef.current.setTrackState(t, { volume: Number(e.target.value) }); setMixTick((x) => x + 1) }}
                    />
                  </div>
                )
              })}

              {/* Vocal Options */}
              <div style={{ marginTop: 6, paddingTop: 10, borderTop: '1px solid var(--border-subtle)', display: 'flex', flexDirection: 'column', gap: 8 }}>
                <label style={{ fontSize: 12, display: 'flex', alignItems: 'center', gap: 6 }}>
                  <input type="checkbox" checked={showJianpu} onChange={(e) => setShowJianpu(e.target.checked)} />
                  人声上方显示简谱数字
                </label>
                <div style={{ fontSize: 11, color: 'var(--text-secondary)' }}>人声旋律代奏音色：</div>
                <select
                  value={vocalVoice}
                  disabled={switchingVoice}
                  onChange={(e) => handleSwitchVocalVoice(e.target.value as VocalVoice)}
                  style={{ background: 'var(--bg-elevated)', color: 'var(--text-primary)', border: '1px solid var(--border-strong)', borderRadius: 6, padding: '6px 8px', fontSize: 12 }}
                >
                  {VOCAL_VOICES.map((v) => (
                    <option key={v.value} value={v.value}>{v.label}</option>
                  ))}
                </select>
                {switchingVoice && <div style={{ fontSize: 11, color: 'var(--accent-gold)' }}>正在快渲新音色...</div>}
              </div>

              {timeline && (
                <div style={{ marginTop: 'auto', fontSize: 11, color: 'var(--text-secondary)', paddingTop: 10, borderTop: '1px solid var(--border-subtle)' }}>
                  速度：{Math.round(timeline.bpm)} BPM · 调号：{timeline.key_name} · 拍号：{timeline.time_sig}
                </div>
              )}
            </section>

            {/* Right Score + Live Visualizer */}
            <section className="stage-col">
              <div className="score-container">
                <ScoreViewport
                  musicXmlUrl={musicXmlUrl}
                  timeline={timeline}
                  currentTime={curTime}
                  onSeek={(sec) => { mixerRef.current.seek(sec); setCurTime(sec) }}
                />
              </div>
              <div className="visualizer-dock">
                <VisualizerCanvas timeline={timeline} currentTime={curTime} focusTrack={focusTrack} />
              </div>
            </section>
          </div>
        )}
      </main>

      {showExport && activeJob && (
        <ExportDrawer
          job={activeJob}
          showJianpu={showJianpu}
          vocalVoice={vocalVoice}
          onClose={() => setShowExport(false)}
          onRenderVideo={handleRenderVideo}
        />
      )}
    </div>
  )
}
