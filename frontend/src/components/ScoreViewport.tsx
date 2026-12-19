import React, { useEffect, useRef, useState } from 'react'
import * as alphaTab from '@coderline/alphatab'
import { TimelineData } from '../types/score'

interface Props {
  musicXmlUrl: string | null
  timeline: TimelineData | null
  currentTime: number
  horizontal?: boolean
  scale?: number
  onReady?: () => void
  onSeek?: (sec: number) => void
}

export const ScoreViewport: React.FC<Props> = ({
  musicXmlUrl,
  timeline,
  currentTime,
  horizontal = false,
  scale = 0.92,
  onReady,
  onSeek,
}) => {
  const hostRef = useRef<HTMLDivElement | null>(null)
  const containerRef = useRef<HTMLDivElement | null>(null)
  const apiRef = useRef<alphaTab.AlphaTabApi | null>(null)
  const [rendered, setRendered] = useState(false)

  useEffect(() => {
    if (!hostRef.current || !musicXmlUrl) return
    setRendered(false)

    if (apiRef.current) {
      try { apiRef.current.destroy() } catch {}
      apiRef.current = null
    }
    hostRef.current.innerHTML = ''

    const settings = new alphaTab.Settings()
    settings.core.fontDirectory = '/font/'
    settings.core.useWorkers = false
    settings.display.layoutMode = horizontal ? alphaTab.LayoutMode.Horizontal : alphaTab.LayoutMode.Page
    settings.display.scale = scale
    settings.display.stretchForce = 0.85
    settings.player.enablePlayer = false

    const api = new alphaTab.AlphaTabApi(hostRef.current, settings)
    apiRef.current = api

    let tracksApplied = false
    api.scoreLoaded.on((score) => {
      if (!tracksApplied && score && score.tracks && score.tracks.length > 1) {
        tracksApplied = true
        api.renderTracks(score.tracks)
      }
    })
    api.renderFinished.on(() => {
      setRendered(true)
      onReady?.()
    })

    fetch(musicXmlUrl)
      .then((r) => r.text())
      .then((xml) => {
        api.tex('') // clear
        const bytes = new TextEncoder().encode(xml)
        api.load(bytes)
      })
      .catch(() => {
        setRendered(true)
        onReady?.()
      })

    return () => {
      try { api.destroy() } catch {}
      apiRef.current = null
    }
  }, [musicXmlUrl, horizontal, scale])

  // Auto-scroll smoothly proportional to song progress (deterministic for both live playback and video render!)
  useEffect(() => {
    const el = containerRef.current
    if (!el || !timeline || !rendered || timeline.duration_sec <= 0) return
    const ratio = Math.max(0, Math.min(1, currentTime / timeline.duration_sec))
    if (horizontal) {
      const maxScrollX = Math.max(0, el.scrollWidth - el.clientWidth)
      el.scrollLeft = ratio * maxScrollX
    } else {
      const maxScrollY = Math.max(0, el.scrollHeight - el.clientHeight)
      el.scrollTop = ratio * maxScrollY
    }
  }, [currentTime, timeline, rendered, horizontal])

  const progressPct = timeline && timeline.duration_sec > 0 ? Math.min(100, (currentTime / timeline.duration_sec) * 100) : 0

  return (
    <div
      ref={containerRef}
      style={{
        width: '100%',
        height: '100%',
        overflowX: horizontal ? 'auto' : 'hidden',
        overflowY: horizontal ? 'hidden' : 'auto',
        background: '#faf8f4',
        position: 'relative',
      }}
      onClick={(e) => {
        if (!onSeek || !timeline || !containerRef.current) return
        const rect = containerRef.current.getBoundingClientRect()
        const frac = (e.clientX - rect.left) / Math.max(1, rect.width)
        onSeek(frac * timeline.duration_sec)
      }}
    >
      {/* Subtle synced top reading progress line */}
      <div
        style={{
          position: 'sticky',
          top: 0,
          left: 0,
          height: 3,
          width: `${progressPct}%`,
          background: '#e5a93c',
          zIndex: 5,
          transition: 'width 60ms linear',
        }}
      />
      <div ref={hostRef} style={{ padding: horizontal ? '8px 18px' : '12px 20px' }} />
    </div>
  )
}
