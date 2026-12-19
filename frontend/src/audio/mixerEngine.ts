import { TrackName, VocalVoice } from '../types/score'

export interface TrackMixState {
  volume: number
  muted: boolean
  solo: boolean
}

/**
 * Synchronized multi-stem audio player with:
 * - Zero-latency Original vs AI SoundFont A/B toggle
 * - Per-track Solo / Mute / Volume
 * - Pitch-preserving 0.5x - 1.5x playbackRate
 */
export class StudioMixerEngine {
  private stems: Map<string, HTMLAudioElement> = new Map()
  private original: HTMLAudioElement | null = null
  private mode: 'ai' | 'original' = 'ai'
  private rate = 1.0
  private mix: Record<string, TrackMixState> = {}
  private playing = false
  private duration = 0
  private jobId = ''
  private vocalVoice: VocalVoice = 'flute'

  loadJob(jobId: string, tracks: TrackName[], vocalVoice: VocalVoice, durationSec: number) {
    this.stop()
    this.stems.clear()
    this.jobId = jobId
    this.vocalVoice = vocalVoice
    this.duration = durationSec

    const orig = new Audio(`/api/jobs/${jobId}/audio/original_norm.wav`)
    orig.preload = 'auto'
    orig.preservesPitch = true
    this.original = orig

    for (const t of tracks) {
      const fn = t === 'vocals' ? `vocals_${vocalVoice}.wav` : `${t}.wav`
      const el = new Audio(`/api/jobs/${jobId}/audio/${fn}?t=${Date.now()}`)
      el.preload = 'auto'
      el.preservesPitch = true
      this.stems.set(t, el)
      if (!this.mix[t]) {
        this.mix[t] = { volume: 1.0, muted: false, solo: false }
      }
    }
    this.applyVolumes()
    this.setRate(this.rate)
  }

  reloadVocalStem(voice: VocalVoice) {
    this.vocalVoice = voice
    const cur = this.getCurrentTime()
    const wasPlaying = this.playing
    const old = this.stems.get('vocals')
    if (old) {
      old.pause()
    }
    const el = new Audio(`/api/jobs/${this.jobId}/audio/vocals_${voice}.wav?t=${Date.now()}`)
    el.preload = 'auto'
    el.preservesPitch = true
    el.playbackRate = this.rate
    el.currentTime = cur
    this.stems.set('vocals', el)
    this.applyVolumes()
    if (wasPlaying) {
      el.play().catch(() => {})
    }
  }

  setMode(mode: 'ai' | 'original') {
    this.mode = mode
    this.applyVolumes()
  }

  getMode(): 'ai' | 'original' {
    return this.mode
  }

  setTrackState(track: TrackName, patch: Partial<TrackMixState>) {
    this.mix[track] = { ...(this.mix[track] || { volume: 1, muted: false, solo: false }), ...patch }
    this.applyVolumes()
  }

  getTrackState(track: TrackName): TrackMixState {
    return this.mix[track] || { volume: 1, muted: false, solo: false }
  }

  setRate(rate: number) {
    this.rate = Math.max(0.5, Math.min(1.5, rate))
    if (this.original) this.original.playbackRate = this.rate
    for (const el of this.stems.values()) {
      el.playbackRate = this.rate
    }
  }

  private applyVolumes() {
    const isOrig = this.mode === 'original'
    if (this.original) {
      this.original.volume = isOrig ? 1.0 : 0.0
    }
    const anySolo = Array.from(this.stems.keys()).some((t) => this.mix[t]?.solo)
    for (const [t, el] of this.stems.entries()) {
      if (isOrig) {
        el.volume = 0.0
        continue
      }
      const st = this.mix[t] || { volume: 1, muted: false, solo: false }
      const audible = !st.muted && (!anySolo || st.solo)
      el.volume = audible ? Math.max(0, Math.min(1, st.volume)) : 0.0
    }
  }

  async play() {
    const t = this.getCurrentTime()
    this.seek(t)
    const all = [...this.stems.values(), ...(this.original ? [this.original] : [])]
    await Promise.all(all.map((el) => el.play().catch(() => {})))
    this.playing = true
  }

  pause() {
    for (const el of this.stems.values()) el.pause()
    if (this.original) this.original.pause()
    this.playing = false
  }

  stop() {
    this.pause()
    this.seek(0)
  }

  seek(sec: number) {
    const clamped = Math.max(0, Math.min(this.duration || 9999, sec))
    if (this.original && Number.isFinite(clamped)) {
      try { this.original.currentTime = clamped } catch {}
    }
    for (const el of this.stems.values()) {
      try { el.currentTime = clamped } catch {}
    }
  }

  getCurrentTime(): number {
    if (this.original && this.original.readyState >= 1) {
      return this.original.currentTime
    }
    const first = this.stems.values().next().value as HTMLAudioElement | undefined
    return first ? first.currentTime : 0
  }

  isPlaying(): boolean {
    return this.playing
  }
}
