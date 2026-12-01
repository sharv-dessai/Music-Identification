import React, { useState, useRef, useEffect, useMemo } from 'react'
import axios from 'axios'
import { Header } from './Header'
import { romanizeWord } from './SimpleKaraokeView'
import type { LyricLine, WordTimestamp } from './SimpleKaraokeView'

interface JobResult {
  status: string
  source?: 'lrclib' | 'ai_transcription' | string
  speech_detected?: boolean
  message?: string
  filename: string
  original_audio_url?: string
  instrumental_audio_url?: string
  vocals_audio_url?: string
  timestamps: WordTimestamp[]
}

type ProcessingStage =
  | 'Extracting Audio'
  | 'Isolating Vocals'
  | 'Transcribing'
  | 'Completed'
  | 'Failed'
  | string

interface StatusResponse {
  job_id: string
  stage: ProcessingStage
  result?: JobResult
  error?: string
}

export interface UploadedTrack {
  id: string
  fileName: string
  title: string
  artist: string
  durationSec: number
  durationStr: string
  coverUrl: string
  originalUrl?: string
  instrumentalUrl?: string
  timestamps?: WordTimestamp[]
  source?: string
  active?: boolean
  liked?: boolean
}

type AudioMode = 'original' | 'karaoke'
type ScriptMode = 'hinglish' | 'original'

// Deterministic cover generator for songs based on song title
const COVER_COLLECTION = [
  'https://images.unsplash.com/photo-1518495973542-4542c06a5843?w=800&auto=format&fit=crop&q=80',
  'https://images.unsplash.com/photo-1510312305653-8ed496efae75?w=800&auto=format&fit=crop&q=80',
  'https://images.unsplash.com/photo-1507525428034-b723cf961d3e?w=800&auto=format&fit=crop&q=80',
  'https://images.unsplash.com/photo-1519681393784-d120267933ba?w=800&auto=format&fit=crop&q=80',
  'https://images.unsplash.com/photo-1470225620780-dba8ba36b745?w=800&auto=format&fit=crop&q=80',
  'https://images.unsplash.com/photo-1493225457124-a3eb161ffa5f?w=800&auto=format&fit=crop&q=80',
  'https://images.unsplash.com/photo-1511671782779-c97d3d27a1d4?w=800&auto=format&fit=crop&q=80',
]

function getCoverForName(name: string): string {
  let hash = 0
  for (let i = 0; i < name.length; i++) {
    hash = name.charCodeAt(i) + ((hash << 5) - hash)
  }
  const index = Math.abs(hash) % COVER_COLLECTION.length
  return COVER_COLLECTION[index]
}

function formatDigitalTime(seconds: number): string {
  if (isNaN(seconds) || seconds < 0) return '00:00'
  const mins = Math.floor(seconds / 60)
  const secs = Math.floor(seconds % 60)
  return `${mins.toString().padStart(2, '0')}:${secs.toString().padStart(2, '0')}`
}

export const KaraokePlayer: React.FC = () => {
  const [scriptMode, setScriptMode] = useState<ScriptMode>('hinglish')
  const [currentTime, setCurrentTime] = useState<number>(0)
  const [duration, setDuration] = useState<number>(0)
  const [isPlaying, setIsPlaying] = useState<boolean>(false)
  const [volume] = useState<number>(1)
  const [isMuted, setIsMuted] = useState<boolean>(false)
  const [isDragOver, setIsDragOver] = useState<boolean>(false)

  // Real uploaded track list - strictly driven by user uploads
  const [tracks, setTracks] = useState<UploadedTrack[]>([])
  const [activeTrackId, setActiveTrackId] = useState<string | null>(null)

  const fileInputRef = useRef<HTMLInputElement | null>(null)

  // Background job tracking & polling state
  const [isLoading, setIsLoading] = useState<boolean>(false)
  const [currentStage, setCurrentStage] = useState<ProcessingStage>('')
  const [statusMessage, setStatusMessage] = useState<string | null>(null)
  const [errorMessage, setErrorMessage] = useState<string | null>(null)
  const [jobId, setJobId] = useState<string | null>(null)

  // Dual audio tracks for seamless stem crossfading
  const [originalUrl, setOriginalUrl] = useState<string | null>(null)
  const [instrumentalUrl, setInstrumentalUrl] = useState<string | null>(null)
  const [timestamps, setTimestamps] = useState<WordTimestamp[]>([])
  const [lyricsSource, setLyricsSource] = useState<string | null>(null)
  const [audioMode, setAudioMode] = useState<AudioMode>('original')
  const [crossfadeBlend, setCrossfadeBlend] = useState<number>(0) // 0 = original, 100 = karaoke

  // Dual synchronized HTML5 Audio refs
  const originalAudioRef = useRef<HTMLAudioElement | null>(null)
  const instrumentalAudioRef = useRef<HTMLAudioElement | null>(null)

  const pollIntervalRef = useRef<ReturnType<typeof setInterval> | null>(null)
  const crossfadeAnimRef = useRef<number | null>(null)

  useEffect(() => {
    return () => {
      if (pollIntervalRef.current) clearInterval(pollIntervalRef.current)
      if (crossfadeAnimRef.current) cancelAnimationFrame(crossfadeAnimRef.current)
    }
  }, [])

  // Currently selected track object (or null if queue is empty)
  const activeTrack = useMemo(() => {
    if (!activeTrackId) return tracks[0] || null
    return tracks.find((t) => t.id === activeTrackId) || tracks[0] || null
  }, [tracks, activeTrackId])

  // Dynamic background cover: changes per song cover with smooth transitions
  const currentCoverUrl = activeTrack?.coverUrl || '/app-bg.jpg'

  // Line segmentation matching 7 words max or >0.6s silence gap
  const lines: LyricLine[] = useMemo(() => {
    if (!timestamps || timestamps.length === 0) return []

    const grouped: LyricLine[] = []
    let currentWords: WordTimestamp[] = []

    for (let i = 0; i < timestamps.length; i++) {
      const currentWord = timestamps[i]
      currentWords.push(currentWord)

      const isLast = i === timestamps.length - 1
      if (isLast) {
        grouped.push({
          id: grouped.length + 1,
          line_id: grouped.length + 1,
          start: currentWords[0].start,
          end: currentWords[currentWords.length - 1].end,
          start_time: currentWords[0].start,
          end_time: currentWords[currentWords.length - 1].end,
          text: currentWords.map((w) => w.word).join(' '),
          words: currentWords,
        })
        break
      }

      const nextWord = timestamps[i + 1]
      const pauseDuration = nextWord.start - currentWord.end
      const reachedMaxWords = currentWords.length >= 7

      if (pauseDuration > 0.6 || reachedMaxWords) {
        grouped.push({
          id: grouped.length + 1,
          line_id: grouped.length + 1,
          start: currentWords[0].start,
          end: currentWords[currentWords.length - 1].end,
          start_time: currentWords[0].start,
          end_time: currentWords[currentWords.length - 1].end,
          text: currentWords.map((w) => w.word).join(' '),
          words: currentWords,
        })
        currentWords = []
      }
    }

    return grouped
  }, [timestamps])

  const activeLineIndex = useMemo(() => {
    if (lines.length === 0) return -1
    const exactIndex = lines.findIndex(
      (line) => currentTime >= line.start && currentTime <= line.end
    )
    if (exactIndex !== -1) return exactIndex

    const upcomingIndex = lines.findIndex((line) => line.start > currentTime)
    if (upcomingIndex > 0) return upcomingIndex - 1
    if (upcomingIndex === -1 && currentTime >= lines[lines.length - 1].end) {
      return lines.length - 1
    }
    return 0
  }, [lines, currentTime])

  const currentActiveLine =
    activeLineIndex >= 0 && activeLineIndex < lines.length ? lines[activeLineIndex] : null

  const nextLine =
    activeLineIndex >= 0 && activeLineIndex < lines.length - 1
      ? lines[activeLineIndex + 1]
      : null

  const displayWord = (word: string) => {
    return scriptMode === 'hinglish' ? romanizeWord(word) : word
  }

  const setBlendImmediate = (blendPercent: number) => {
    setCrossfadeBlend(blendPercent)
    // If no instrumental stem is available yet, play original track at full volume
    const effectiveBlend = instrumentalUrl ? blendPercent : 0
    const instVol = (effectiveBlend / 100) * (isMuted ? 0 : volume)
    const origVol = (1 - effectiveBlend / 100) * (isMuted ? 0 : volume)
    if (instrumentalAudioRef.current) {
      instrumentalAudioRef.current.volume = Math.max(0, Math.min(1, instVol))
    }
    if (originalAudioRef.current) {
      originalAudioRef.current.volume = Math.max(0, Math.min(1, origVol))
    }
  }

  const crossfadeTo = (targetMode: AudioMode) => {
    if (crossfadeAnimRef.current) {
      cancelAnimationFrame(crossfadeAnimRef.current)
      crossfadeAnimRef.current = null
    }

    setAudioMode(targetMode)
    const startBlend = crossfadeBlend
    const targetBlend = targetMode === 'karaoke' ? 100 : 0
    const durationMs = 250
    const startTime = performance.now()

    const step = (now: number) => {
      const elapsed = now - startTime
      const progress = Math.min(1, elapsed / durationMs)
      const current = startBlend + (targetBlend - startBlend) * progress
      setBlendImmediate(current)

      if (progress < 1) {
        crossfadeAnimRef.current = requestAnimationFrame(step)
      } else {
        crossfadeAnimRef.current = null
      }
    }

    crossfadeAnimRef.current = requestAnimationFrame(step)
  }

  const handleTimeUpdate = () => {
    if (originalAudioRef.current) {
      const curr = originalAudioRef.current.currentTime
      setCurrentTime(curr)
      if (
        instrumentalAudioRef.current &&
        instrumentalUrl &&
        Math.abs(instrumentalAudioRef.current.currentTime - curr) > 0.15
      ) {
        instrumentalAudioRef.current.currentTime = curr
      }
    }
  }

  const handleTogglePlay = () => {
    if (!originalAudioRef.current || !originalUrl) {
      fileInputRef.current?.click()
      return
    }

    if (isPlaying) {
      originalAudioRef.current?.pause()
      if (instrumentalAudioRef.current && !instrumentalAudioRef.current.paused) {
        instrumentalAudioRef.current.pause()
      }
      setIsPlaying(false)
    } else {
      const orig = originalAudioRef.current
      const inst = instrumentalAudioRef.current
      if (orig) {
        if (inst && instrumentalUrl) {
          inst.currentTime = orig.currentTime
          inst.play().catch(() => {})
        }
        orig.play().then(() => setIsPlaying(true)).catch(() => {})
      }
    }
  }

  const seekTo = (time: number) => {
    const validTime = Math.max(0, Math.min(time, duration || time))
    setCurrentTime(validTime)
    if (originalAudioRef.current) originalAudioRef.current.currentTime = validTime
    if (instrumentalAudioRef.current && instrumentalUrl) instrumentalAudioRef.current.currentTime = validTime
  }

  const handleToggleVocalOff = () => {
    if (!instrumentalUrl) {
      if (isLoading) {
        setStatusMessage('AI Vocal separation is in progress. Karaoke mode will activate shortly.')
      } else {
        setStatusMessage('Instrumental stem is not available for this track.')
      }
      return
    }

    // Ensure both audio elements are active and synchronized before crossfading
    if (isPlaying && instrumentalAudioRef.current && originalAudioRef.current) {
      const targetTime = originalAudioRef.current.currentTime
      if (Math.abs(instrumentalAudioRef.current.currentTime - targetTime) > 0.1) {
        instrumentalAudioRef.current.currentTime = targetTime
      }
      if (instrumentalAudioRef.current.paused) {
        instrumentalAudioRef.current.play().catch(() => {})
      }
      if (originalAudioRef.current.paused) {
        originalAudioRef.current.play().catch(() => {})
      }
    }

    if (audioMode === 'karaoke') {
      crossfadeTo('original')
    } else {
      crossfadeTo('karaoke')
    }
  }

  const handleToggleMute = () => {
    const nextMuted = !isMuted
    setIsMuted(nextMuted)
    if (originalAudioRef.current) originalAudioRef.current.muted = nextMuted
    if (instrumentalAudioRef.current) instrumentalAudioRef.current.muted = nextMuted
  }

  const processFile = async (file: File) => {
    if (pollIntervalRef.current) {
      clearInterval(pollIntervalRef.current)
      pollIntervalRef.current = null
    }

    setIsLoading(true)
    setCurrentStage('Extracting Audio')
    setStatusMessage('Uploading track and isolating vocals...')
    setErrorMessage(null)
    setTimestamps([])
    setLyricsSource(null)
    setCurrentTime(0)
    setInstrumentalUrl(null)
    setAudioMode('original')
    setCrossfadeBlend(0)
    if (instrumentalAudioRef.current) {
      instrumentalAudioRef.current.pause()
      instrumentalAudioRef.current.currentTime = 0
      instrumentalAudioRef.current.volume = 0
    }
    if (originalAudioRef.current) {
      originalAudioRef.current.volume = 1
    }

    // Generate blob preview url for instant playback while processing
    const localAudioUrl = URL.createObjectURL(file)
    setOriginalUrl(localAudioUrl)

    const tempJobId = `upload-${Date.now()}`
    const songTitle = file.name.replace(/\.[^/.]+$/, '')
    const dynamicCover = getCoverForName(songTitle)

    const newTrack: UploadedTrack = {
      id: tempJobId,
      fileName: file.name,
      title: songTitle,
      artist: 'Uploaded Track • Vocal Stem Synced',
      durationSec: 0,
      durationStr: '00:00',
      coverUrl: dynamicCover,
      originalUrl: localAudioUrl,
      active: true,
      liked: false,
    }

    setTracks((prev) => [newTrack, ...prev.map((t) => ({ ...t, active: false }))])
    setActiveTrackId(tempJobId)

    const formData = new FormData()
    formData.append('file', file)

    try {
      const response = await axios.post<StatusResponse>(
        '/api/process-karaoke',
        formData,
        { headers: { 'Content-Type': 'multipart/form-data' } }
      )

      const realJobId = response.data.job_id
      setJobId(realJobId)
      setCurrentStage(response.data.stage)

      // Update the track with real job ID
      setTracks((prev) =>
        prev.map((t) => (t.id === tempJobId ? { ...t, id: realJobId } : t))
      )
      setActiveTrackId(realJobId)

      let consecutivePollErrors = 0
      pollIntervalRef.current = setInterval(async () => {
        try {
          const pollRes = await axios.get<StatusResponse>(
            `/api/job-status/${realJobId}`
          )
          consecutivePollErrors = 0
          const data = pollRes.data
          setCurrentStage(data.stage)

          if (data.stage === 'Completed' && data.result) {
            if (pollIntervalRef.current) {
              clearInterval(pollIntervalRef.current)
              pollIntervalRef.current = null
            }
            setIsLoading(false)
            const result = data.result
            if (!originalUrl) {
              setOriginalUrl(result.original_audio_url || localAudioUrl)
            }
            setTimestamps(result.timestamps || [])
            setLyricsSource(result.source || null)
            setStatusMessage(result.message || 'Processing complete!')

            if (result.instrumental_audio_url) {
              setInstrumentalUrl(result.instrumental_audio_url)
              setAudioMode('karaoke')
              setBlendImmediate(100)

              // Synchronize and start instrumental stem if currently playing
              if (instrumentalAudioRef.current && originalAudioRef.current) {
                instrumentalAudioRef.current.currentTime = originalAudioRef.current.currentTime
                if (isPlaying) {
                  instrumentalAudioRef.current.play().catch(() => {})
                }
              }
            }

            // Update track metadata in list
            setTracks((prev) =>
              prev.map((t) =>
                t.id === realJobId
                  ? {
                      ...t,
                      source: result.source,
                      timestamps: result.timestamps,
                      originalUrl: result.original_audio_url || localAudioUrl,
                      instrumentalUrl: result.instrumental_audio_url || undefined,
                    }
                  : t
              )
            )
          } else if (data.stage === 'Failed') {
            if (pollIntervalRef.current) {
              clearInterval(pollIntervalRef.current)
              pollIntervalRef.current = null
            }
            setIsLoading(false)
            setErrorMessage(data.error || 'Track processing failed.')
          }
        } catch (pollErr: any) {
          consecutivePollErrors++
          if (consecutivePollErrors >= 10) {
            if (pollIntervalRef.current) {
              clearInterval(pollIntervalRef.current)
              pollIntervalRef.current = null
            }
            setIsLoading(false)
            const errMsg = pollErr?.response?.data?.detail || pollErr?.message || 'Connection refused'
            setErrorMessage(`Processing timed out or backend stopped responding (${errMsg}). Try restarting with npm start.`)
          }
        }
      }, 1500)
    } catch (err: any) {
      setIsLoading(false)
      const detail = err.response?.data?.detail
      setErrorMessage(typeof detail === 'string' ? detail : 'Upload failed. Check file format.')
    }
  }

  const handleFileChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    if (!file) return
    await processFile(file)
  }

  const handleDrop = async (e: React.DragEvent<HTMLDivElement>) => {
    e.preventDefault()
    setIsDragOver(false)
    const file = e.dataTransfer.files?.[0]
    if (!file) return
    await processFile(file)
  }

  const handleSelectTrack = (track: UploadedTrack) => {
    setActiveTrackId(track.id)
    setTracks((prev) =>
      prev.map((t) => ({ ...t, active: t.id === track.id }))
    )
    if (track.originalUrl) {
      setOriginalUrl(track.originalUrl)
      const hasInst = !!track.instrumentalUrl
      setInstrumentalUrl(track.instrumentalUrl || null)
      setTimestamps(track.timestamps || [])
      setLyricsSource(track.source || null)
      setCurrentTime(0)
      if (hasInst) {
        setAudioMode('karaoke')
        setBlendImmediate(100)
      } else {
        setAudioMode('original')
        setBlendImmediate(0)
      }
    }
  }

  const handleToggleLike = (trackId: string, e: React.MouseEvent) => {
    e.stopPropagation()
    setTracks((prev) =>
      prev.map((t) => (t.id === trackId ? { ...t, liked: !t.liked } : t))
    )
  }

  return (
    <div className="relative w-full flex-1 flex flex-col justify-between overflow-hidden">
      {/* Dynamic Background Image: Smoothly transforms to active track's cover */}
      <div
        className="absolute inset-0 bg-cover bg-center transition-all duration-700 ease-in-out transform scale-105 filter blur-2xl opacity-60 pointer-events-none"
        style={{ backgroundImage: `url("${currentCoverUrl}")` }}
      />
      
      {/* Secondary soft background overlay */}
      <div
        className="absolute inset-0 bg-cover bg-center transition-all duration-700 ease-in-out opacity-25 pointer-events-none"
        style={{ backgroundImage: `url("${currentCoverUrl}")` }}
      />

      {/* Cinematic dark tint overlay for readability */}
      <div className="absolute inset-0 bg-gradient-to-b from-[#0a120e]/85 via-[#0a120e]/65 to-[#070d0a]/95 pointer-events-none" />

      {/* Hidden file input */}
      <input
        ref={fileInputRef}
        type="file"
        accept="audio/*,video/*"
        onChange={handleFileChange}
        className="hidden"
      />

      {/* Audio tags */}
      <audio
        ref={originalAudioRef}
        src={originalUrl || undefined}
        onTimeUpdate={handleTimeUpdate}
        onLoadedMetadata={() => {
          if (originalAudioRef.current) {
            const effectiveBlend = instrumentalUrl ? crossfadeBlend : 0
            const origVol = (1 - effectiveBlend / 100) * (isMuted ? 0 : volume)
            originalAudioRef.current.volume = Math.max(0, Math.min(1, origVol))
            const dur = originalAudioRef.current.duration
            setDuration(dur)
            // Update active track duration in list
            if (activeTrack) {
              setTracks((prev) =>
                prev.map((t) =>
                  t.id === activeTrack.id
                    ? { ...t, durationSec: dur, durationStr: formatDigitalTime(dur) }
                    : t
                )
              )
            }
          }
        }}
        onPlay={() => {
          setIsPlaying(true)
          if (instrumentalAudioRef.current && instrumentalUrl) {
            instrumentalAudioRef.current.currentTime = originalAudioRef.current?.currentTime || 0
            if (instrumentalAudioRef.current.paused) {
              instrumentalAudioRef.current.play().catch(() => {})
            }
          }
        }}
        onPause={() => {
          setIsPlaying(false)
          if (instrumentalAudioRef.current && !instrumentalAudioRef.current.paused) {
            instrumentalAudioRef.current.pause()
          }
        }}
        onEnded={() => setIsPlaying(false)}
        preload="auto"
        className="hidden"
      />

      <audio
        ref={instrumentalAudioRef}
        src={instrumentalUrl || undefined}
        onLoadedMetadata={() => {
          if (instrumentalAudioRef.current) {
            const effectiveBlend = instrumentalUrl ? crossfadeBlend : 0
            const instVol = (effectiveBlend / 100) * (isMuted ? 0 : volume)
            instrumentalAudioRef.current.volume = Math.max(0, Math.min(1, instVol))
          }
        }}
        onCanPlay={() => {
          if (instrumentalAudioRef.current && originalAudioRef.current) {
            const curr = originalAudioRef.current.currentTime
            if (Math.abs(instrumentalAudioRef.current.currentTime - curr) > 0.1) {
              instrumentalAudioRef.current.currentTime = curr
            }
            if (isPlaying && instrumentalAudioRef.current.paused) {
              instrumentalAudioRef.current.play().catch(() => {})
            }
          }
        }}
        onEnded={() => setIsPlaying(false)}
        preload="auto"
        className="hidden"
      />

      {/* Top Header Bar: Disc brand + Capsule toggle + Search/Avatar */}
      <Header
        fileName={activeTrack?.title}
        isLoading={isLoading}
        scriptMode={scriptMode}
        onToggleScript={(m) => setScriptMode(m)}
        onUploadClick={() => fileInputRef.current?.click()}
        onBackClick={() => {
          if (tracks.length > 0) {
            // Deselect tracks and return to upload view
            setTracks([])
            setActiveTrackId(null)
            setOriginalUrl(null)
            setInstrumentalUrl(null)
            setTimestamps([])
            setCurrentTime(0)
            setIsPlaying(false)
            setAudioMode('original')
            setCrossfadeBlend(0)
          } else if (window.history.length > 1) {
            window.history.back()
          }
        }}
      />

      {/* ============================================================== */}
      {/* MAIN CONTENT AREA: Empty Drop Zone OR Player Stage & Queue    */}
      {/* ============================================================== */}
      {tracks.length === 0 ? (
        /* Empty State: Center Drag-and-Drop file zone styled with screenshot's frosted aesthetics */
        <div className="relative z-10 flex-1 flex items-center justify-center px-6 pb-12">
          <div
            onDrop={handleDrop}
            onDragOver={(e) => {
              e.preventDefault()
              setIsDragOver(true)
            }}
            onDragLeave={() => setIsDragOver(false)}
            className={`flex flex-col items-center justify-center gap-5 w-full max-w-lg rounded-3xl border-2 border-dashed p-12 text-center transition-all duration-300 backdrop-blur-2xl shadow-2xl ${
              isDragOver
                ? 'border-white bg-white/15 shadow-[0_0_50px_rgba(255,255,255,0.3)]'
                : 'border-white/20 bg-white/[0.06] hover:border-white/40 hover:bg-white/[0.09]'
            }`}
          >
            <div className={`text-5xl transition-transform duration-300 ${isDragOver ? 'scale-125' : ''}`}>
              🎵
            </div>
            <div className="flex flex-col gap-1.5">
              <h3 className="text-xl font-bold text-white tracking-tight">
                Upload your audio or video file
              </h3>
              <p className="text-sm text-white/60">
                MP3, WAV, MP4, MKV supported · Background cover updates automatically
              </p>
            </div>
            <button
              type="button"
              onClick={() => fileInputRef.current?.click()}
              className="px-8 py-3 rounded-full bg-white text-slate-950 font-bold text-sm shadow-[0_0_25px_rgba(255,255,255,0.4)] hover:scale-105 active:scale-95 transition-all"
            >
              Browse Files
            </button>
            <p className="text-[11px] text-white/50">
              AI separates vocal stems & syncs real-time lyrics
            </p>
          </div>
        </div>
      ) : (
        /* Active State: Centered Teleprompter Lyrics + Bottom Left Player and Right Stacked Pills */
        <div className="relative z-10 flex-1 flex flex-col justify-between overflow-hidden">
          {/* -------------------------------------------------------- */}
          {/* CENTER STAGE: Centered Lyrics Teleprompter               */}
          {/* -------------------------------------------------------- */}
          <div className="flex-1 flex flex-col items-center justify-center text-center px-6 sm:px-12 py-4">
            {isLoading ? (
              <div className="flex items-center gap-3 text-amber-300 text-base sm:text-lg font-semibold animate-pulse">
                <div className="w-5 h-5 rounded-full border-2 border-amber-400 border-t-transparent animate-spin" />
                <span>{statusMessage || currentStage || 'Separating vocal stems and synchronizing lyrics...'}</span>
              </div>
            ) : errorMessage ? (
              <p className="text-sm sm:text-base text-red-400 font-medium max-w-2xl">{errorMessage}</p>
            ) : currentActiveLine ? (
              <div className="flex flex-col items-center gap-3 teleprompter-line max-w-4xl">
                <p className="text-3xl sm:text-4xl lg:text-[2.65rem] font-bold text-amber-300 neon-glow-amber leading-snug">
                  {currentActiveLine.words.map((w) => displayWord(w.word)).join(' ')}
                </p>
                {nextLine && (
                  <p className="text-base sm:text-xl text-white/55 font-medium leading-relaxed">
                    {nextLine.words.map((w) => displayWord(w.word)).join(' ')}
                  </p>
                )}
              </div>
            ) : (
              <p className="text-sm sm:text-base text-white/70 max-w-xl leading-relaxed">
                Real-time synchronized karaoke teleprompter. Press play or scrub the timeline to navigate lyrics.
              </p>
            )}
          </div>

          <div className="w-full px-6 sm:px-10 pb-8 pt-2 grid grid-cols-1 lg:grid-cols-12 gap-8 items-end">

            {/* -------------------------------------------------------- */}
            {/* LEFT STAGE: Dynamic Track info, Clock & Controls         */}
            {/* -------------------------------------------------------- */}
            <div className="lg:col-span-7 flex flex-col gap-3">
              
              {/* Metadata line with artist & source */}
              <div className="flex items-center gap-2 text-xs sm:text-sm text-white/80 font-medium">
                <span className="w-5 h-5 rounded-full overflow-hidden bg-white/20 inline-block border border-white/20">
                  <img
                    src={activeTrack?.coverUrl}
                    alt="Track cover"
                    className="w-full h-full object-cover"
                  />
                </span>
                <span>{activeTrack?.artist || 'Uploaded Audio'}</span>
                {lyricsSource && (
                  <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-white/10 text-emerald-300 border border-white/15 ml-2">
                    {lyricsSource === 'lrclib' ? '⚡ LRCLIB' : '🤖 AI Whisper'}
                  </span>
                )}
              </div>

              {/* Dynamic Track Title */}
              <h3 className="text-2xl sm:text-4xl font-bold tracking-tight text-white leading-tight truncate">
                {activeTrack?.title || 'No track selected'}
              </h3>

            {/* Huge Digital Clock Display: direct binding to HTML5 Audio */}
            <div className="flex items-baseline gap-4 mt-1">
              <span 
                className="font-mono text-5xl sm:text-7xl font-light tracking-widest text-white/95 select-all drop-shadow-[0_0_20px_rgba(255,255,255,0.25)]"
                style={{ letterSpacing: '0.08em' }}
              >
                {formatDigitalTime(currentTime)}
              </span>
              <span className="text-[11px] font-mono text-white/60 px-3 py-1 rounded-full bg-white/[0.08] border border-white/10 backdrop-blur-md">
                / {formatDigitalTime(duration)}
              </span>
            </div>

            {/* Progress Timeline Slider */}
            <div className="flex items-center gap-3 w-full max-w-lg mt-1">
              <input
                type="range"
                min="0"
                max={duration || 1}
                step="0.1"
                value={currentTime}
                onChange={(e) => seekTo(parseFloat(e.target.value))}
                className="w-full accent-white cursor-pointer h-1.5 bg-white/20 rounded-full hover:h-2 transition-all"
              />
            </div>

            {/* Bottom Player Action Row: 7 buttons matching screenshot */}
            <div className="flex items-center gap-3 sm:gap-4 mt-2">
              {/* 1. Mute / Unmute */}
              <button
                type="button"
                onClick={handleToggleMute}
                title={isMuted ? 'Unmute' : 'Mute'}
                className="w-10 h-10 rounded-full bg-white/[0.08] hover:bg-white/[0.16] border border-white/15 flex items-center justify-center text-sm text-white/80 hover:text-white transition backdrop-blur-xl"
              >
                {isMuted ? '🔇' : '🔊'}
              </button>

              {/* 2. Vocal / Karaoke Stem Toggle */}
              <button
                type="button"
                onClick={handleToggleVocalOff}
                title={
                  !instrumentalUrl
                    ? isLoading
                      ? 'Separating vocals (AI processing)... Karaoke mode ready soon'
                      : 'Instrumental stem not available'
                    : audioMode === 'karaoke'
                    ? 'Switch to Original Vocals'
                    : 'Switch to Karaoke (Vocals Removed)'
                }
                className={`px-3 py-1.5 rounded-full border text-xs font-semibold transition backdrop-blur-xl flex items-center gap-1.5 cursor-pointer ${
                  audioMode === 'karaoke'
                    ? 'bg-white text-slate-950 border-white font-bold shadow-[0_0_15px_rgba(255,255,255,0.4)]'
                    : !instrumentalUrl && isLoading
                    ? 'bg-white/[0.04] text-white/50 border-white/10 animate-pulse'
                    : 'bg-white/[0.08] text-white/80 border-white/15 hover:bg-white/[0.16]'
                }`}
              >
                <span>
                  {!instrumentalUrl && isLoading
                    ? '⏳'
                    : audioMode === 'karaoke'
                    ? '🎙️❌'
                    : '🎙️'}
                </span>
                <span>
                  {!instrumentalUrl && isLoading
                    ? 'Isolating...'
                    : audioMode === 'karaoke'
                    ? 'Karaoke'
                    : 'Vocal'}
                </span>
              </button>

              {/* 3. Previous Track / Restart */}
              <button
                type="button"
                onClick={() => seekTo(0)}
                title="Restart Track"
                className="w-10 h-10 rounded-full bg-white/[0.08] hover:bg-white/[0.16] border border-white/15 flex items-center justify-center text-sm text-white/80 hover:text-white transition backdrop-blur-xl"
              >
                ⏮
              </button>

              {/* 4. Large Circular Glowing White Play/Pause Button */}
              <button
                type="button"
                onClick={handleTogglePlay}
                className="w-13 h-13 sm:w-14 sm:h-14 rounded-full bg-white text-slate-950 flex items-center justify-center text-xl sm:text-2xl font-black shadow-[0_0_25px_rgba(255,255,255,0.7)] hover:scale-105 active:scale-95 transition-all cursor-pointer"
              >
                {isPlaying ? '⏸' : '▶'}
              </button>

              {/* 5. Next Line */}
              <button
                type="button"
                onClick={() => {
                  if (nextLine) seekTo(nextLine.start)
                }}
                title="Skip to Next Lyric Line"
                className="w-10 h-10 rounded-full bg-white/[0.08] hover:bg-white/[0.16] border border-white/15 flex items-center justify-center text-sm text-white/80 hover:text-white transition backdrop-blur-xl"
              >
                ⏭
              </button>

              {/* 6. Repeat / Reset */}
              <button
                type="button"
                onClick={() => seekTo(0)}
                title="Replay from Beginning"
                className="w-10 h-10 rounded-full bg-white/[0.08] hover:bg-white/[0.16] border border-white/15 flex items-center justify-center text-sm text-white/80 hover:text-white transition backdrop-blur-xl"
              >
                🔁
              </button>

              {/* 7. Export / Upload Options */}
              {jobId && timestamps.length > 0 ? (
                <div className="flex items-center gap-1.5 ml-1">
                  <a
                    href={`/api/export/lrc/${jobId}`}
                    download
                    title="Download LRC Lyrics"
                    className="px-2.5 py-1.5 rounded-full bg-white/[0.08] hover:bg-white/[0.16] border border-white/15 text-[11px] font-semibold text-amber-300 transition backdrop-blur-xl"
                  >
                    LRC
                  </a>
                  <a
                    href={`/api/export/srt/${jobId}`}
                    download
                    title="Download SRT Subtitles"
                    className="px-2.5 py-1.5 rounded-full bg-white/[0.08] hover:bg-white/[0.16] border border-white/15 text-[11px] font-semibold text-sky-300 transition backdrop-blur-xl"
                  >
                    SRT
                  </a>
                </div>
              ) : (
                <button
                  type="button"
                  onClick={() => fileInputRef.current?.click()}
                  title="Upload Another Song"
                  className="w-10 h-10 rounded-full bg-white/[0.08] hover:bg-white/[0.16] border border-white/15 flex items-center justify-center text-sm text-white/80 hover:text-white transition backdrop-blur-xl"
                >
                  +
                </button>
              )}
            </div>
          </div>

          {/* -------------------------------------------------------- */}
          {/* RIGHT PLAYLIST: Dynamic Stacked Glass Pills for Uploads  */}
          {/* -------------------------------------------------------- */}
          <div className="lg:col-span-5 flex flex-col gap-3">
            <div className="flex items-center justify-between px-2">
              <span className="text-xs uppercase tracking-wider text-white/60 font-semibold">
                Uploaded Tracks ({tracks.length})
              </span>
              <button
                type="button"
                onClick={() => fileInputRef.current?.click()}
                className="text-xs text-amber-300 hover:text-amber-200 font-medium"
              >
                + Add Track
              </button>
            </div>

            <div className="flex flex-col gap-2.5 max-h-[360px] overflow-y-auto pr-1">
              {tracks.map((track) => {
                const isItemActive = track.id === activeTrack?.id
                return (
                  <div
                    key={track.id}
                    onClick={() => handleSelectTrack(track)}
                    className={`group flex items-center justify-between p-2 sm:p-2.5 rounded-full border backdrop-blur-2xl cursor-pointer transition-all duration-300 ${
                      isItemActive
                        ? 'bg-white/[0.18] border-white/35 shadow-[0_10px_35px_rgba(0,0,0,0.5)] translate-x-1'
                        : 'bg-white/[0.06] hover:bg-white/[0.12] border-white/10'
                    }`}
                  >
                    {/* Left Thumbnail + Play symbol + Title */}
                    <div className="flex items-center gap-3.5 min-w-0">
                      <div className="relative w-11 h-11 sm:w-12 sm:h-12 rounded-full overflow-hidden shrink-0 border border-white/20">
                        <img
                          src={track.coverUrl}
                          alt={track.title}
                          className="w-full h-full object-cover group-hover:scale-110 transition-transform duration-300"
                        />
                        {isItemActive && (
                          <div className="absolute inset-0 bg-black/40 flex items-center justify-center text-white text-xs">
                            {isPlaying ? '⏸' : '▶'}
                          </div>
                        )}
                      </div>

                      <div className="flex flex-col min-w-0">
                        <h4 className="text-xs sm:text-sm font-semibold text-white truncate max-w-[170px] sm:max-w-[210px]">
                          {track.title}
                        </h4>
                        <p className="text-[10px] sm:text-xs text-white/50 truncate">
                          {track.artist}
                        </p>
                      </div>
                    </div>

                    {/* Right Duration Pill + Heart Button */}
                    <div className="flex items-center gap-3 pr-2 shrink-0">
                      <span className="text-[11px] font-mono text-white/70 bg-white/[0.06] border border-white/10 px-2.5 py-1 rounded-full backdrop-blur-md">
                        {track.durationStr}
                      </span>
                      <button
                        type="button"
                        onClick={(e) => handleToggleLike(track.id, e)}
                        className={`transition text-sm hover:scale-110 ${
                          track.liked ? 'text-rose-400' : 'text-white/40 hover:text-rose-300'
                        }`}
                      >
                        {track.liked ? '❤️' : '🤍'}
                      </button>
                    </div>
                  </div>
                )
              })}
            </div>
          </div>

          </div>
        </div>
      )}
    </div>
  )
}

export default KaraokePlayer
