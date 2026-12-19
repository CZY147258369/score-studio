import React, { useEffect, useRef } from 'react'
import { TimelineData, TrackName } from '../types/score'

interface Props {
  timeline: TimelineData | null
  currentTime: number
  focusTrack: TrackName | 'ensemble'
  width?: number
  height?: number
}

const WHITE_KEYS_IN_OCTAVE = [0, 2, 4, 5, 7, 9, 11]
const IS_BLACK = (midi: number) => !WHITE_KEYS_IN_OCTAVE.includes(midi % 12)

const DRUM_PADS: Array<{ id: string; pitch: number; label: string; color: string }> = [
  { id: 'kick', pitch: 36, label: '底鼓 KICK', color: '#fb7185' },
  { id: 'snare', pitch: 38, label: '军鼓 SNARE', color: '#f59e0b' },
  { id: 'closed_hihat', pitch: 42, label: '闭镲 CHH', color: '#38bdf8' },
  { id: 'open_hihat', pitch: 46, label: '开镲 OHH', color: '#2dd4bf' },
  { id: 'tom', pitch: 45, label: '通鼓 TOM', color: '#a78bfa' },
  { id: 'crash', pitch: 49, label: '吊镲 CRASH', color: '#facc15' },
  { id: 'ride', pitch: 51, label: '叮叮镲 RIDE', color: '#34d399' },
]

export function drawVisualizerFrame(
  ctx: CanvasRenderingContext2D,
  w: number,
  h: number,
  timeline: TimelineData | null,
  currentTime: number,
  focusTrack: TrackName | 'ensemble',
) {
  ctx.fillStyle = '#111216'
  ctx.fillRect(0, 0, w, h)
  if (!timeline) return

  const notes = timeline.notes
  if (focusTrack === 'piano' || (focusTrack === 'ensemble' && !timeline.tracks.includes('guitar') && timeline.tracks.includes('piano'))) {
    drawPianoWaterfall(ctx, w, h, notes.filter((n) => n.track === 'piano'), currentTime)
    return
  }
  if (focusTrack === 'guitar' || focusTrack === 'bass') {
    const isBass = focusTrack === 'bass'
    drawFretboard(ctx, w, h, notes.filter((n) => n.track === focusTrack), currentTime, isBass ? 4 : 6)
    return
  }
  if (focusTrack === 'drums') {
    drawDrumPads(ctx, w, h, notes.filter((n) => n.track === 'drums'), currentTime)
    return
  }

  // Ensemble multi-instrument strip: left piano waterfall + center fretboard + right drum pads
  const w1 = Math.floor(w * 0.44)
  const w2 = Math.floor(w * 0.34)
  const w3 = w - w1 - w2

  ctx.save()
  ctx.beginPath(); ctx.rect(0, 0, w1, h); ctx.clip()
  const pNotes = notes.filter((n) => n.track === 'piano' || n.track === 'vocals' || n.track === 'other')
  drawPianoWaterfall(ctx, w1, h, pNotes, currentTime)
  ctx.restore()

  ctx.save()
  ctx.translate(w1, 0)
  ctx.beginPath(); ctx.rect(0, 0, w2, h); ctx.clip()
  const gTrack = timeline.tracks.includes('guitar') ? 'guitar' : 'bass'
  drawFretboard(ctx, w2, h, notes.filter((n) => n.track === gTrack), currentTime, gTrack === 'bass' ? 4 : 6)
  ctx.restore()

  ctx.save()
  ctx.translate(w1 + w2, 0)
  ctx.beginPath(); ctx.rect(0, 0, w3, h); ctx.clip()
  drawDrumPads(ctx, w3, h, notes.filter((n) => n.track === 'drums'), currentTime)
  ctx.restore()

  ctx.strokeStyle = 'rgba(255,255,255,0.12)'
  ctx.beginPath()
  ctx.moveTo(w1, 0); ctx.lineTo(w1, h)
  ctx.moveTo(w1 + w2, 0); ctx.lineTo(w1 + w2, h)
  ctx.stroke()
}

function drawPianoWaterfall(
  ctx: CanvasRenderingContext2D,
  w: number,
  h: number,
  notes: TimelineData['notes'],
  t: number,
) {
  const minMidi = 21 // A0
  const maxMidi = 108 // C8
  const whiteKeys: number[] = []
  for (let m = minMidi; m <= maxMidi; m++) {
    if (!IS_BLACK(m)) whiteKeys.push(m)
  }
  const keyW = w / whiteKeys.length
  const kbH = Math.max(46, Math.floor(h * 0.34))
  const fallH = h - kbH
  const lookAheadSec = 2.6

  const midiToX = (midi: number): { x: number; kw: number } => {
    if (!IS_BLACK(midi)) {
      const idx = whiteKeys.indexOf(midi)
      return { x: idx * keyW, kw: keyW }
    }
    const prevIdx = whiteKeys.indexOf(midi - 1)
    return { x: (prevIdx + 0.65) * keyW, kw: keyW * 0.7 }
  }

  // Subtle octave vertical guide lines
  ctx.strokeStyle = 'rgba(255,255,255,0.04)'
  for (let i = 0; i < whiteKeys.length; i++) {
    if (whiteKeys[i] % 12 === 0) {
      ctx.beginPath()
      ctx.moveTo(i * keyW, 0)
      ctx.lineTo(i * keyW, fallH)
      ctx.stroke()
    }
  }

  const activeKeys = new Map<number, string>()
  for (const n of notes) {
    if (n.end_sec < t - 0.05 || n.start_sec > t + lookAheadSec) continue
    const { x, kw } = midiToX(n.pitch)
    const yBottom = fallH - ((n.start_sec - t) / lookAheadSec) * fallH
    const yTop = fallH - ((n.end_sec - t) / lookAheadSec) * fallH
    const bh = Math.max(4, yBottom - yTop)
    const isLeft = n.hand === 'left' || (n.hand === null && n.pitch < 60)
    const color = isLeft ? '#2dd4bf' : '#e5a93c'
    ctx.fillStyle = color
    ctx.beginPath()
    ctx.roundRect(x + 1, Math.max(0, yTop), Math.max(2, kw - 2), Math.min(fallH - Math.max(0, yTop), bh), 3)
    ctx.fill()
    if (n.start_sec <= t && n.end_sec >= t) {
      activeKeys.set(n.pitch, color)
    }
  }

  // Draw white keys
  for (let i = 0; i < whiteKeys.length; i++) {
    const m = whiteKeys[i]
    const activeColor = activeKeys.get(m)
    ctx.fillStyle = activeColor || '#f1efe9'
    ctx.fillRect(i * keyW, fallH, keyW - 0.8, kbH)
    ctx.strokeStyle = '#2a2d35'
    ctx.strokeRect(i * keyW, fallH, keyW - 0.8, kbH)
  }
  // Draw black keys on top
  for (let m = minMidi; m <= maxMidi; m++) {
    if (!IS_BLACK(m)) continue
    const { x, kw } = midiToX(m)
    const activeColor = activeKeys.get(m)
    ctx.fillStyle = activeColor || '#17191f'
    ctx.fillRect(x, fallH, kw, kbH * 0.62)
  }
}

function drawFretboard(
  ctx: CanvasRenderingContext2D,
  w: number,
  h: number,
  notes: TimelineData['notes'],
  t: number,
  nStrings: number,
) {
  const padX = 28
  const padY = 24
  const boardW = w - padX * 2
  const boardH = h - padY * 2
  const nFrets = 15

  ctx.fillStyle = '#1d1815'
  ctx.fillRect(padX, padY, boardW, boardH)
  ctx.strokeStyle = '#3f362e'
  ctx.strokeRect(padX, padY, boardW, boardH)

  // Nut + Frets
  for (let f = 0; f <= nFrets; f++) {
    const fx = padX + (f / nFrets) * boardW
    ctx.strokeStyle = f === 0 ? '#e5e7eb' : 'rgba(255,255,255,0.18)'
    ctx.lineWidth = f === 0 ? 3 : 1
    ctx.beginPath(); ctx.moveTo(fx, padY); ctx.lineTo(fx, padY + boardH); ctx.stroke()
    if ([3, 5, 7, 9, 12, 15].includes(f)) {
      ctx.fillStyle = 'rgba(255,255,255,0.22)'
      ctx.beginPath()
      ctx.arc(fx - (boardW / nFrets) * 0.5, padY + boardH / 2, 4, 0, Math.PI * 2)
      ctx.fill()
      ctx.fillStyle = '#9ca3af'
      ctx.font = '10px sans-serif'
      ctx.textAlign = 'center'
      ctx.fillText(String(f), fx - (boardW / nFrets) * 0.5, h - 6)
    }
  }
  ctx.lineWidth = 1

  const activeByString = new Map<number, number>()
  for (const n of notes) {
    if (n.start_sec <= t && n.end_sec >= t && n.string != null && n.fret != null) {
      activeByString.set(n.string, n.fret)
    }
  }

  // Strings (1 = top/highest, nStrings = bottom/lowest)
  for (let s = 1; s <= nStrings; s++) {
    const sy = padY + ((s - 0.5) / nStrings) * boardH
    const active = activeByString.has(s)
    ctx.strokeStyle = active ? '#34d399' : 'rgba(229,231,235,0.45)'
    ctx.lineWidth = active ? 2.4 : 1 + (s - 1) * 0.25
    ctx.beginPath(); ctx.moveTo(padX, sy); ctx.lineTo(padX + boardW, sy); ctx.stroke()
    if (active) {
      const fret = Math.min(nFrets, activeByString.get(s)!)
      const cx = fret === 0 ? padX : padX + ((fret - 0.5) / nFrets) * boardW
      ctx.fillStyle = '#34d399'
      ctx.beginPath(); ctx.arc(cx, sy, 10, 0, Math.PI * 2); ctx.fill()
      ctx.fillStyle = '#111216'
      ctx.font = 'bold 11px sans-serif'
      ctx.textAlign = 'center'
      ctx.textBaseline = 'middle'
      ctx.fillText(String(fret), cx, sy)
    }
  }
  ctx.lineWidth = 1
}

function drawDrumPads(
  ctx: CanvasRenderingContext2D,
  w: number,
  h: number,
  notes: TimelineData['notes'],
  t: number,
) {
  const narrow = w < 260
  const cols = narrow ? 2 : 4
  const rows = narrow ? 4 : 2
  const gap = narrow ? 5 : 8
  const padW = (w - gap * (cols + 1)) / cols
  const padH = (h - gap * (rows + 1)) / rows

  const intensity = new Map<number, number>()
  for (const n of notes) {
    const dt = t - n.start_sec
    if (dt >= 0 && dt <= 0.22) {
      const cur = intensity.get(n.pitch) || 0
      intensity.set(n.pitch, Math.max(cur, 1.0 - dt / 0.22))
    }
  }

  DRUM_PADS.forEach((pad, idx) => {
    const c = idx % cols
    const r = Math.floor(idx / cols)
    const x = gap + c * (padW + gap)
    const y = gap + r * (padH + gap)
    const hit = intensity.get(pad.pitch) || 0
    ctx.fillStyle = hit > 0.05 ? pad.color : '#1d2027'
    ctx.globalAlpha = hit > 0.05 ? 0.35 + 0.65 * hit : 1.0
    ctx.beginPath(); ctx.roundRect(x, y, padW, padH, 8); ctx.fill()
    ctx.globalAlpha = 1.0
    ctx.strokeStyle = hit > 0.05 ? pad.color : 'rgba(255,255,255,0.12)'
    ctx.strokeRect(x, y, padW, padH)
    ctx.fillStyle = hit > 0.3 ? '#111216' : '#e5e7eb'
    ctx.font = narrow ? 'bold 11px sans-serif' : 'bold 11px sans-serif'
    ctx.textAlign = 'center'
    ctx.textBaseline = 'middle'
    const text = narrow ? pad.label.split(' ')[0] : pad.label
    ctx.fillText(text, x + padW / 2, y + padH / 2)
  })
}

export const VisualizerCanvas: React.FC<Props> = ({ timeline, currentTime, focusTrack, width, height }) => {
  const canvasRef = useRef<HTMLCanvasElement | null>(null)

  useEffect(() => {
    const c = canvasRef.current
    if (!c) return
    const rect = c.getBoundingClientRect()
    const cw = width || Math.max(300, Math.floor(rect.width))
    const ch = height || Math.max(120, Math.floor(rect.height))
    if (c.width !== cw || c.height !== ch) {
      c.width = cw
      c.height = ch
    }
    const ctx = c.getContext('2d')
    if (ctx) {
      drawVisualizerFrame(ctx, cw, ch, timeline, currentTime, focusTrack)
    }
  }, [timeline, currentTime, focusTrack, width, height])

  return <canvas ref={canvasRef} style={{ width: '100%', height: '100%', display: 'block' }} />
}
