import React, { useState } from 'react'
import { Download, Film, FolderOpen, X } from 'lucide-react'
import {
  AspectRatio,
  JobState,
  TRACK_LABELS,
  TrackName,
  VideoRenderRequest,
  VideoResolution,
  VocalVoice,
} from '../types/score'

interface Props {
  job: JobState
  showJianpu: boolean
  vocalVoice: VocalVoice
  onClose: () => void
  onRenderVideo: (req: VideoRenderRequest) => Promise<void>
}

export const ExportDrawer: React.FC<Props> = ({ job, showJianpu, vocalVoice, onClose, onRenderVideo }) => {
  const [mode, setMode] = useState<'ensemble' | 'solo'>('ensemble')
  const [aspect, setAspect] = useState<AspectRatio>('16:9')
  const [resolution, setResolution] = useState<VideoResolution>('720p')
  const [selectedTracks, setSelectedTracks] = useState<TrackName[]>(
    (job.active_tracks.length ? job.active_tracks.slice(0, 2) : ['piano']) as TrackName[],
  )
  const [soloTrack, setSoloTrack] = useState<TrackName>((job.active_tracks[0] || 'piano') as TrackName)
  const [backingVol, setBackingVol] = useState(0.25)
  const [jianpu, setJianpu] = useState(showJianpu)
  const [submitting, setSubmitting] = useState(false)

  const maxOnScreen = aspect === '9:16' || resolution === '480p' ? 2 : 3

  const toggleTrack = (t: TrackName) => {
    if (selectedTracks.includes(t)) {
      if (selectedTracks.length > 1) setSelectedTracks(selectedTracks.filter((x) => x !== t))
    } else if (selectedTracks.length < maxOnScreen) {
      setSelectedTracks([...selectedTracks, t])
    }
  }

  const handleSubmit = async () => {
    setSubmitting(true)
    try {
      await onRenderVideo({
        mode,
        tracks: selectedTracks.slice(0, maxOnScreen),
        solo_track: soloTrack,
        aspect,
        resolution,
        fps: 30,
        vocal_voice: vocalVoice,
        show_jianpu: jianpu,
        backing_volume: backingVol,
      })
    } finally {
      setSubmitting(false)
    }
  }

  const openFolder = async (sub: string) => {
    await fetch(`/api/jobs/${job.job_id}/open-folder?subfolder=${sub}`, { method: 'POST' })
  }

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal-card" onClick={(e) => e.stopPropagation()}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
          <strong style={{ fontSize: 16 }}>导出中心 · {job.title}</strong>
          <button className="btn sm" onClick={onClose}><X size={14} /></button>
        </div>

        {/* Score Pack Download */}
        <div style={{ padding: 12, borderRadius: 8, background: '#121316', border: '1px solid var(--border-subtle)' }}>
          <div style={{ fontSize: 13, fontWeight: 600, marginBottom: 8 }}>一、全套专业乐谱包（供打印或导入 MuseScore / Guitar Pro 精修）</div>
          <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
            <a className="btn primary" href={`/api/jobs/${job.job_id}/download-scores.zip`} download>
              <Download size={14} /> 下载全套乐谱包 (.zip: PDF / .mscz / MusicXML / MIDI)
            </a>
            <button className="btn" onClick={() => openFolder('scores')}>
              <FolderOpen size={14} /> 打开乐谱目录
            </button>
          </div>
        </div>

        {/* Dynamic Video Export */}
        <div style={{ padding: 12, borderRadius: 8, background: '#121316', border: '1px solid var(--border-subtle)', display: 'flex', flexDirection: 'column', gap: 10 }}>
          <div style={{ fontSize: 13, fontWeight: 600 }}>二、生成带谱动态演奏视频（内置真采样音色演奏 + 谱面高亮 + 乐器联动）</div>

          <div style={{ display: 'flex', gap: 8 }}>
            <button className={`btn sm ${mode === 'ensemble' ? 'active' : ''}`} onClick={() => setMode('ensemble')}>
              全乐队总谱合奏
            </button>
            <button className={`btn sm ${mode === 'solo' ? 'active' : ''}`} onClick={() => setMode('solo')}>
              单乐器独奏跟练
            </button>
          </div>

          <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
            <span style={{ fontSize: 12, color: 'var(--text-secondary)' }}>画幅：</span>
            <button className={`btn sm ${aspect === '16:9' ? 'active' : ''}`} onClick={() => setAspect('16:9')}>16:9 横屏（默认）</button>
            <button className={`btn sm ${aspect === '9:16' ? 'active' : ''}`} onClick={() => setAspect('9:16')}>9:16 竖屏</button>
            <span style={{ fontSize: 12, color: 'var(--text-secondary)', marginLeft: 6 }}>清晰度：</span>
            <button className={`btn sm ${resolution === '720p' ? 'active' : ''}`} onClick={() => setResolution('720p')}>720p 标清</button>
            <button className={`btn sm ${resolution === '480p' ? 'active' : ''}`} onClick={() => setResolution('480p')}>480p 轻量</button>
          </div>

          {mode === 'ensemble' ? (
            <div>
              <div style={{ fontSize: 12, color: 'var(--text-secondary)', marginBottom: 6 }}>
                合奏音频播放全部音轨；上方乐谱区最多勾选 {maxOnScreen} 轨上屏防重叠：
              </div>
              <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                {job.active_tracks.map((t) => (
                  <button
                    key={t}
                    className={`btn sm ${selectedTracks.includes(t) ? 'active' : ''}`}
                    onClick={() => toggleTrack(t)}
                  >
                    {TRACK_LABELS[t]}
                  </button>
                ))}
              </div>
            </div>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
              <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', alignItems: 'center' }}>
                <span style={{ fontSize: 12, color: 'var(--text-secondary)' }}>主角乐器：</span>
                {job.active_tracks.map((t) => (
                  <button key={t} className={`btn sm ${soloTrack === t ? 'active' : ''}`} onClick={() => setSoloTrack(t)}>
                    {TRACK_LABELS[t]}
                  </button>
                ))}
              </div>
              <label style={{ fontSize: 12, color: 'var(--text-secondary)', display: 'flex', alignItems: 'center', gap: 8 }}>
                其余 AI 伴奏音量：{Math.round(backingVol * 100)}%
                <input type="range" min={0} max={0.6} step={0.05} value={backingVol} onChange={(e) => setBackingVol(Number(e.target.value))} />
              </label>
            </div>
          )}

          <label style={{ fontSize: 12, display: 'flex', alignItems: 'center', gap: 6 }}>
            <input type="checkbox" checked={jianpu} onChange={(e) => setJianpu(e.target.checked)} />
            人声五线谱上方显示首调简谱数字对照
          </label>

          <div style={{ display: 'flex', gap: 8 }}>
            <button className="btn primary" disabled={submitting || job.status === 'rendering_video'} onClick={handleSubmit}>
              <Film size={14} /> {job.status === 'rendering_video' ? '正在逐帧渲染 MP4...' : '立即生成动态演奏 MP4'}
            </button>
            <button className="btn" onClick={() => openFolder('videos')}>
              <FolderOpen size={14} /> 打开视频目录
            </button>
          </div>
        </div>

        {/* Rendered videos list */}
        {job.videos.length > 0 && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
            <div style={{ fontSize: 12, color: 'var(--text-secondary)' }}>已生成的动态演奏视频：</div>
            {job.videos.map((v) => (
              <div key={v.filename} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '8px 10px', background: '#121316', borderRadius: 6 }}>
                <span style={{ fontSize: 12 }}>{v.filename}（{v.aspect} {v.resolution}）</span>
                <a className="btn sm primary" href={`/api/jobs/${job.job_id}/videos/${v.filename}`} download>
                  <Download size={12} /> 下载 MP4
                </a>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  )
}
