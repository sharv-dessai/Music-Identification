import React, { useRef, useEffect } from 'react'

export interface WordTimestamp {
  word: string
  start: number
  end: number
}

export interface LyricLine {
  id: number
  line_id?: number
  start: number
  end: number
  start_time?: number
  end_time?: number
  text?: string
  words: WordTimestamp[]
}

// ---------------------------------------------------------------------------
// Hinglish / Devanagari detection & client-side transliteration helper
// ---------------------------------------------------------------------------

/** Unicode range for Devanagari script. */
const DEVANAGARI_RE = /[\u0900-\u097F]/

/**
 * Returns true if the text contains Devanagari characters.
 * Used to decide whether the script toggle should be shown.
 */
export function containsDevanagari(words: WordTimestamp[]): boolean {
  return words.some((w) => DEVANAGARI_RE.test(w.word))
}

/**
 * Very lightweight client-side Devanagari → Latin romanization table.
 * This is a best-effort phonetic mapping for display purposes.
 * The authoritative transliteration is performed by the backend
 * (indic-transliteration library); this table handles common cases
 * when the toggle is flipped before a backend round-trip.
 *
 * Keys are Unicode Devanagari characters; values are IAST/ITRANS strings.
 */
const DEVA_TO_LATIN: Record<string, string> = {
  // Vowels
  'अ':'a','आ':'aa','इ':'i','ई':'ee','उ':'u','ऊ':'oo','ए':'e','ऐ':'ai','ओ':'o','औ':'au',
  'अं':'an','अः':'ah',
  // Consonants
  'क':'k','ख':'kh','ग':'g','घ':'gh','ङ':'ng',
  'च':'ch','छ':'chh','ज':'j','झ':'jh','ञ':'ny',
  'ट':'t','ठ':'th','ड':'d','ढ':'dh','ण':'n',
  'त':'t','थ':'th','द':'d','ध':'dh','न':'n',
  'प':'p','फ':'ph','ब':'b','भ':'bh','म':'m',
  'य':'y','र':'r','ल':'l','व':'v',
  'श':'sh','ष':'sh','स':'s','ह':'h',
  'क्ष':'ksh','त्र':'tr','ज्ञ':'gya',
  // Matras (vowel signs)
  'ा':'a','ि':'i','ी':'ee','ु':'u','ू':'oo','े':'e','ै':'ai','ो':'o','ौ':'au',
  'ं':'n','ः':'h','्':'',
  // Numerals
  '०':'0','१':'1','२':'2','३':'3','४':'4','५':'5','६':'6','७':'7','८':'8','९':'9',
}

/**
 * Lightweight client-side romanization of a single Devanagari word.
 * Character-by-character replacement using DEVA_TO_LATIN table.
 */
export function romanizeWord(word: string): string {
  if (!DEVANAGARI_RE.test(word)) return word
  let result = ''
  for (const ch of word) {
    result += DEVA_TO_LATIN[ch] ?? ch
  }
  // Capitalize first letter for natural Hinglish feel
  return result.charAt(0).toUpperCase() + result.slice(1)
}

type ScriptMode = 'hinglish' | 'original'

interface SimpleKaraokeViewProps {
  lines: LyricLine[]
  activeLineIndex: number
  currentTime: number
  duration?: number
  isPlaying: boolean
  isVocalOff: boolean
  hasInstrumental: boolean
  fileName: string | null
  isLoading: boolean
  currentStage?: string
  statusMessage?: string | null
  errorMessage?: string | null
  lyricsSource?: string | null
  jobId?: string | null
  hasTimestamps?: boolean
  /** 'hinglish' = Romanized display, 'original' = raw script from Whisper */
  scriptMode?: ScriptMode
  /** Called when the user taps the Hinglish / Hindi toggle inside Simple Mode */
  onToggleScript?: () => void
  onTogglePlay: () => void
  onRestart: () => void
  onToggleVocalOff: () => void
  onFileSelect: (e: React.ChangeEvent<HTMLInputElement>) => void
  onUploadAnother: () => void
}

export const SimpleKaraokeView: React.FC<SimpleKaraokeViewProps> = ({
  lines,
  activeLineIndex,
  currentTime,
  isPlaying,
  isVocalOff,
  hasInstrumental,
  fileName,
  isLoading,
  currentStage,
  statusMessage,
  errorMessage,
  lyricsSource,
  jobId,
  hasTimestamps = false,
  scriptMode = 'hinglish',
  onToggleScript,
  onTogglePlay,
  onRestart,
  onToggleVocalOff,
  onFileSelect,
  onUploadAnother,
}) => {  const activeLineRef = useRef<HTMLDivElement | null>(null)
  const fileInputRef = useRef<HTMLInputElement | null>(null)

  // Auto-scroll active line to center
  useEffect(() => {
    if (activeLineRef.current) {
      activeLineRef.current.scrollIntoView({
        behavior: 'smooth',
        block: 'center',
      })
    }
  }, [activeLineIndex])

  // Filter lyrics array to find the single current active line where currentTime falls between start and end
  // Also supports fallback indexing when between lines or starting song
  const currentLineIndex =
    activeLineIndex >= 0 && activeLineIndex < lines.length
      ? activeLineIndex
      : lines.findIndex((l) => {
          const s = l.start_time ?? l.start
          const e = l.end_time ?? l.end
          return currentTime >= s && currentTime <= e
        })

  const currentActiveLine =
    currentLineIndex >= 0 && currentLineIndex < lines.length
      ? lines[currentLineIndex]
      : null

  // Next line (smaller dimmed text below it)
  const nextLine =
    currentLineIndex >= 0 && currentLineIndex < lines.length - 1
      ? lines[currentLineIndex + 1]
      : null

  // When in a gap between lines (no active line), find the upcoming line to show as preview
  const upcomingLine = !currentActiveLine && lines.length > 0
    ? lines.find((l) => (l.start_time ?? l.start) > currentTime) ?? null
    : null

  // The line to show as "current" — either active or upcoming (dimmed) during gap
  const displayLine = currentActiveLine ?? upcomingLine
  const isGap = !currentActiveLine && !!upcomingLine

  /** Applies Hinglish romanization to a word when scriptMode is 'hinglish' */
  const displayWord = (word: string) =>
    scriptMode === 'hinglish' ? romanizeWord(word) : word

  /** True when at least one loaded line has Devanagari — shows the toggle */
  const hasDevanagari = lines.some((l) => containsDevanagari(l.words))

  return (
    <div className="w-full flex-1 flex flex-col justify-between items-center text-center select-none py-6 px-4">
      {/* Hidden file input for easy song selection in simple mode */}
      <input
        ref={fileInputRef}
        type="file"
        accept="audio/*,video/*"
        onChange={onFileSelect}
        className="hidden"
      />

      {/* Track Title Indicator + Upload Another Song */}
      <div className="flex items-center gap-3">
        {fileName ? (
          <div className="flex items-center gap-2 flex-wrap justify-center">
            <div className="flex items-center gap-2 px-4 py-1.5 rounded-full bg-slate-900/90 border border-slate-800 text-xs sm:text-sm text-slate-300 shadow">
              <span>🎵</span>
              <span className="font-semibold text-white truncate max-w-[180px] sm:max-w-xs">
                {fileName}
              </span>
              {lyricsSource && (
                <span
                  className={`text-[10px] font-bold px-2 py-0.5 rounded-full border ${
                    lyricsSource === 'lrclib'
                      ? 'bg-emerald-500/15 text-emerald-300 border-emerald-500/40'
                      : 'bg-purple-500/15 text-purple-300 border-purple-500/40'
                  }`}
                >
                  {lyricsSource === 'lrclib' ? '⚡ LRCLIB' : '🤖 AI Whisper'}
                </span>
              )}
            </div>
            {/* Upload Another Song button — prominent, always visible when a song is loaded */}
            <button
              type="button"
              onClick={onUploadAnother}
              title="Stop playback and upload a new song"
              className="flex items-center gap-1.5 px-4 py-1.5 rounded-full bg-slate-800 hover:bg-yellow-400 hover:text-slate-950 text-slate-300 text-xs font-bold border border-slate-700 hover:border-yellow-400 transition-all active:scale-95 shadow"
            >
              <span>➕</span>
              <span>Upload Another Song</span>
            </button>

            {/* Script Toggle — Hinglish / Hindi (shown only when Devanagari lyrics are detected) */}
            {hasDevanagari && onToggleScript && (
              <button
                type="button"
                onClick={onToggleScript}
                title={
                  scriptMode === 'hinglish'
                    ? 'Switch to Devanagari (हिंदी) script'
                    : 'Switch to Romanized Hinglish'
                }
                className={`flex items-center gap-1.5 px-4 py-1.5 rounded-full text-xs font-bold border transition-all active:scale-95 shadow ${
                  scriptMode === 'hinglish'
                    ? 'bg-orange-500/20 hover:bg-orange-500/30 text-orange-300 border-orange-500/40 hover:border-orange-400'
                    : 'bg-slate-700 hover:bg-slate-600 text-slate-200 border-slate-600'
                }`}
              >
                <span>{scriptMode === 'hinglish' ? '🔤' : 'अ'}</span>
                <span>{scriptMode === 'hinglish' ? 'Hinglish' : 'हिंदी'}</span>
              </button>
            )}
          </div>
        ) : (
          <button
            type="button"
            onClick={() => fileInputRef.current?.click()}
            className="px-5 py-2 rounded-full bg-yellow-400 hover:bg-yellow-300 text-slate-950 font-bold text-sm shadow-[0_0_20px_rgba(250,204,21,0.5)] transition hover:scale-105 active:scale-95"
          >
            📂 Tap to Choose Song
          </button>
        )}
      </div>

      {/* Main Full-Screen Lyrics Area with Glowing Text */}
      <div className="w-full max-w-4xl my-auto py-12 flex flex-col items-center justify-center min-h-[360px] sm:min-h-[420px] relative">
        {isLoading ? (
          <div className="flex flex-col items-center gap-6 animate-pulse text-center">
            <div className="w-16 h-16 rounded-full border-4 border-yellow-400/20 border-t-yellow-400 animate-spin" />
            <div className="flex flex-col items-center gap-1.5">
              <p className="text-2xl sm:text-3xl font-extrabold text-yellow-300 tracking-wider">
                {currentStage || 'Preparing Your Track...'}
              </p>
              <p className="text-xs sm:text-sm text-slate-400">
                {statusMessage || 'Separating stems & generating word-level lyrics...'}
              </p>
            </div>
          </div>
        ) : errorMessage ? (
          <div className="p-4 bg-red-500/10 border border-red-500/30 text-red-400 rounded-xl text-sm max-w-md">
            {errorMessage}
          </div>
        ) : lines.length > 0 && displayLine ? (
          <div className="flex flex-col items-center justify-center gap-10 w-full">
            {/* Render ONLY 2 lines: displayLine (large glowing text) and nextLine (smaller dimmed text below) */}

            {/* 1. Current Active Line (Large Glowing Text) — dimmed during gap */}
            <div
              ref={activeLineRef}
              className="py-4 px-6 flex flex-wrap justify-center items-center gap-x-3 sm:gap-x-4 gap-y-2 min-h-[90px]"
            >
              {displayLine.words.map((item, index) => {
                const isWordHighlighted =
                  !isGap && currentTime >= item.start && currentTime <= item.end
                const wordText = displayWord(item.word)

                return (
                  <span
                    key={`simple-word-${item.word}-${item.start}-${index}`}
                    className={`transition-all duration-150 inline-block text-3xl sm:text-5xl md:text-6xl font-black tracking-wide ${
                      isGap
                        ? 'text-white/30 drop-shadow-none'
                        : isWordHighlighted
                        ? 'text-yellow-300 scale-110 drop-shadow-[0_0_35px_rgba(253,224,71,0.95)] underline decoration-yellow-400 decoration-4 underline-offset-8'
                        : 'text-white/90 drop-shadow-[0_0_12px_rgba(255,255,255,0.25)]'
                    }`}
                  >
                    {wordText}
                  </span>
                )
              })}
            </div>

            {/* 2. Next Line (Smaller Dimmed Text below it) */}
            {nextLine && !isGap ? (
              <p className="text-lg sm:text-2xl font-medium text-slate-500/80 transition-all duration-300 truncate max-w-2xl">
                {nextLine.words.map((w) => displayWord(w.word)).join(' ')}
              </p>
            ) : isGap && upcomingLine ? (
              <p className="text-xs text-slate-600 tracking-widest uppercase animate-pulse">
                ♪ ♪ ♪
              </p>
            ) : (
              <div className="h-8" />
            )}
          </div>
        ) : (
          <div className="flex flex-col items-center gap-4 text-center">
            <div className="text-6xl sm:text-7xl">🎤</div>
            <h3 className="text-2xl sm:text-4xl font-extrabold text-slate-300 tracking-tight">
              Ready to Sing?
            </h3>
            <p className="text-sm sm:text-base text-slate-500 max-w-md">
              {fileName
                ? 'No synchronized lyrics found for this track. Use the controls below to sing with the backing track!'
                : 'Select an audio or video file to start karaoke mode.'}
            </p>
            {!fileName && (
              <button
                type="button"
                onClick={() => fileInputRef.current?.click()}
                className="mt-2 px-8 py-3.5 rounded-full bg-yellow-400 hover:bg-yellow-300 text-slate-950 font-black text-base shadow-[0_0_25px_rgba(250,204,21,0.6)] transition hover:scale-105 active:scale-95"
              >
                Choose Song
              </button>
            )}
          </div>
        )}
      </div>

      {/* Bottom Bar: Only Three Large, Touch-Friendly Controls & Download Actions */}
      <div className="w-full max-w-2xl flex flex-col items-center gap-3 pt-4 pb-2 border-t border-slate-800/60">
        <div className="flex flex-wrap items-center justify-center gap-4 sm:gap-8">
          {/* 1. Restart Control */}
          <button
            type="button"
            onClick={onRestart}
            title="Restart from beginning"
            className="w-14 h-14 sm:w-16 sm:h-16 rounded-full bg-slate-800 hover:bg-slate-700 text-white flex items-center justify-center text-xl sm:text-2xl shadow-xl border border-slate-700 active:scale-95 transition-all"
          >
            ⏮️
          </button>

          {/* 2. Play / Pause Control */}
          <button
            type="button"
            onClick={onTogglePlay}
            title={isPlaying ? 'Pause' : 'Play'}
            className="w-20 h-20 sm:w-24 sm:h-24 rounded-full bg-gradient-to-tr from-yellow-400 to-amber-300 hover:from-yellow-300 hover:to-amber-200 text-slate-950 font-black flex items-center justify-center text-3xl sm:text-4xl shadow-[0_0_30px_rgba(250,204,21,0.6)] active:scale-95 transition-all"
          >
            {isPlaying ? '⏸️' : '▶️'}
          </button>

          {/* 3. Vocal Off (Karaoke Mode) Toggle Control */}
          <button
            type="button"
            onClick={onToggleVocalOff}
            disabled={!hasInstrumental}
            title={
              !hasInstrumental
                ? 'Instrumental track processing...'
                : isVocalOff
                ? 'Switch to Original Vocals'
                : 'Switch to Vocal Off (Karaoke Mode)'
            }
            className={`h-14 sm:h-16 px-6 sm:px-8 rounded-full font-extrabold text-sm sm:text-base flex items-center gap-2.5 shadow-xl transition-all active:scale-95 ${
              !hasInstrumental
                ? 'bg-slate-800 text-slate-500 border border-slate-700/60 cursor-not-allowed'
                : isVocalOff
                ? 'bg-gradient-to-r from-amber-500 to-yellow-500 text-slate-950 shadow-[0_0_25px_rgba(245,158,11,0.5)] scale-105'
                : 'bg-slate-800 hover:bg-slate-700 text-slate-300 border border-slate-700'
            }`}
          >
            <span className="text-lg">{isVocalOff ? '🎙️❌' : '🎙️'}</span>
            <span>
              {isVocalOff ? 'Vocal Off (Karaoke)' : 'Vocal On (Original)'}
            </span>
          </button>
        </div>

        {/* Quick Download Subtitles/Lyrics row in Simple Mode if available */}
        {jobId && hasTimestamps && (
          <div className="flex items-center gap-3 pt-1">
            <a
              href={`/api/export/lrc/${jobId}`}
              download
              className="px-3 py-1.5 rounded-lg bg-slate-900/80 hover:bg-slate-800 text-xs font-semibold text-yellow-400 border border-yellow-500/30 hover:border-yellow-400/60 transition flex items-center gap-1.5"
            >
              <span>📄</span>
              <span>Download .LRC Lyrics</span>
            </a>
            <a
              href={`/api/export/srt/${jobId}`}
              download
              className="px-3 py-1.5 rounded-lg bg-slate-900/80 hover:bg-slate-800 text-xs font-semibold text-amber-300 border border-amber-500/30 hover:border-amber-400/60 transition flex items-center gap-1.5"
            >
              <span>🎬</span>
              <span>Download .SRT Subtitles</span>
            </a>
          </div>
        )}
      </div>
    </div>
  )
}

export default SimpleKaraokeView

