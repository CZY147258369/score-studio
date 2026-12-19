import React, { useEffect, useMemo, useRef, useState } from 'react'
import { ScoreViewport } from '../components/ScoreViewport'
import { drawVisualizerFrame } from '../components/VisualizerCanvas'
import { TimelineData, TRACK_LABELS, TrackName } from '../types/score'

declare global {
  interface Window {
    __SCORE_STUDIO_RENDER__?: {
      ready: boolean
      durationSec: number
      seekTo: (t: number) => Promise<void>
    }
  }
}

export const RenderStage: React.FC = () => {
  const params = useMemo(() => new URLSearchParams(window.location.search), [])
  const jobId = params.get('job') || ''
  const mode = (params.get('mode') || 'ensemble') as 'ensemble' | 'solo'
  const aspect = params.get('aspect') || '16:9'
  const w = parseInt(params.get('w') || '1280', 10)
  const h = parseInt(params.get('h') || '720', 10)
  const jianpu = params.get('jianpu') === '1'
  const solo = (params.get('solo') || 'piano') as TrackName
  const tracksParam = params.get('tracks') || ''

  const [timeline, setTimeline] = useState<TimelineData | null>(null)
  const [scoreReady, setScoreReady] = useState(false)
  const [curTime, setCurTime] = useState(0)
  const canvasRef = useRef<HTMLCanvasElement | null>(null)

  const isPortrait = aspect === '9:16'
  const musicXmlUrl = useMemo(() => {
    if (!jobId) return null
    const tr = mode === 'solo' ? solo : tracksParam
    return `/api/jobs/${jobId}/score.musicxml?tracks=${encodeURIComponent(tr)}&jianpu=${jianpu ? 1 : 0}&compact=${mode === 'ensemble' ? 1 : 0}`
  }, [jobId, mode, solo, tracksParam, jianpu])

  useEffect(() => {
    if (!jobId) return
    fetch(`/api/jobs/${jobId}/timeline`)
      .then((r) => r.json())
      .then((d: TimelineData) => setTimeline(d))
      .catch(() => {})
  }, [jobId])

  const focusTrack: TrackName | 'ensemble' = mode === 'solo' ? solo : 'ensemble'

  // Redraw bottom canvas synchronously on every curTime update
  const headerH = Math.round(h * (isPortrait ? 0.07 : 0.065))
  const lyricBarH = isPortrait ? Math.round(h * 0.08) : 0
  const vizH = Math.round(h * (isPortrait ? 0.30 : 0.355))
  const scoreH = h - headerH - vizH - lyricBarH

  useEffect(() => {
    const c = canvasRef.current
    if (!c) return
    c.width = w
    c.height = vizH
    const ctx = c.getContext('2d')
    if (ctx) {
      drawVisualizerFrame(ctx, w, vizH, timeline, curTime, focusTrack)
    }
  }, [timeline, curTime, w, vizH, focusTrack])

  // Expose deterministic virtual clock to Stage 6 Edge CDP driver
  useEffect(() => {
    const isReady = Boolean(timeline && scoreReady)
    window.__SCORE_STUDIO_RENDER__ = {
      ready: isReady,
      durationSec: timeline?.duration_sec || 0,
      seekTo: async (t: number) => {
        setCurTime(t)
        await new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)))
      },
    }
  }, [timeline, scoreReady])

  const activeLyric = useMemo(() => {
    if (!timeline?.lyric_lines?.length) return ''
    const hit = timeline.lyric_lines.find((l) => curTime >= l.start_sec - 0.15 && curTime <= l.end_sec + 0.25)
    return hit ? hit.text : ''
  }, [timeline, curTime])

  const fmt = (sec: number) => {
    const m = Math.floor(sec / 60)
    const s = Math.floor(sec % 60)
    return `${m}:${String(s).padStart(2, '0')}`
  }

  return (
    <div style={{ width: w, height: h, overflow: 'hidden', background: '#121316', display: 'flex', flexDirection: 'column' }}>
      {/* Header bar */}
      <div
        style={{
          height: headerH,
          background: '#17191f',
          borderBottom: '1px solid rgba(255,255,255,0.1)',
          padding: '0 20px',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          color: '#f4f2ee',
          flexShrink: 0,
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: 12, minWidth: 0 }}>
          <strong style={{ fontSize: isPortrait ? 18 : 16, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
            {timeline?.title || 'AI 扒谱工作室'}
          </strong>
          <span style={{ fontSize: 12, padding: '2px 8px', borderRadius: 99, background: 'rgba(229,169,60,0.18)', color: '#e5a93c' }}>
            {mode === 'solo' ? `${TRACK_LABELS[solo]}跟练` : '全乐队合奏'}
          </span>
        </div>
        <div style={{ fontSize: 12, color: '#9ca3af', display: 'flex', gap: 14, flexShrink: 0 }}>
          <span>{timeline ? `${Math.round(timeline.bpm)} BPM · ${timeline.key_name}` : ''}</span>
          <span style={{ color: '#f4f2ee', fontVariantNumeric: 'tabular-nums' }}>
            {fmt(curTime)} / {fmt(timeline?.duration_sec || 0)}
          </span>
        </div>
      </div>

      {/* Top/Middle Score Area */}
      <div style={{ height: scoreH, width: w, overflow: 'hidden', flexShrink: 0 }}>
        <ScoreViewport
          musicXmlUrl={musicXmlUrl}
          timeline={timeline}
          currentTime={curTime}
          horizontal={isPortrait}
          scale={isPortrait ? 0.96 : 0.84}
          onReady={() => setScoreReady(true)}
        />
      </div>

      {/* Portrait Karaoke Lyric Strip */}
      {isPortrait && (
        <div
          style={{
            height: lyricBarH,
            background: '#16181e',
            borderTop: '1px solid rgba(255,255,255,0.08)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            padding: '0 20px',
            color: '#f59e0b',
            fontSize: 22,
            fontWeight: 700,
            letterSpacing: '0.04em',
            flexShrink: 0,
          }}
        >
          {activeLyric || '♪ 器乐演奏中 ♪'}
        </div>
      )}

      {/* Bottom Live Instrument Visualizer */}
      <div style={{ height: vizH, width: w, flexShrink: 0, borderTop: '1px solid rgba(255,255,255,0.1)' }}>
        <canvas ref={canvasRef} style={{ width: '100%', height: '100%', display: 'block' }} />
      </div>
    </div>
  )
}
