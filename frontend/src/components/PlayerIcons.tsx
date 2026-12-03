import React from 'react'

interface IconProps {
  className?: string
}

/** Beamed double eighth-note music logo */
export const MusicNoteIcon: React.FC<IconProps> = ({ className = 'w-6 h-6' }) => (
  <svg viewBox="0 0 24 24" fill="currentColor" className={className} aria-hidden="true">
    <ellipse cx="6.2" cy="18.3" rx="3.4" ry="2.45" transform="rotate(-22 6.2 18.3)" />
    <ellipse cx="17.2" cy="15.8" rx="3.4" ry="2.45" transform="rotate(-22 17.2 15.8)" />
    <path d="M7.2 17.8V6.2c0-.95.64-1.78 1.56-2.01l9.5-2.37c1.12-.28 2.2.56 2.2 1.72v11.8h-2.5V6.7l-8.26 2.06v9.04H7.2Z" />
  </svg>
)

/** Crisp white outline magnifying glass search icon */
export const SearchIcon: React.FC<IconProps> = ({ className = 'w-3.5 h-3.5' }) => (
  <svg
    viewBox="0 0 24 24"
    fill="none"
    stroke="currentColor"
    strokeWidth="2.4"
    strokeLinecap="round"
    strokeLinejoin="round"
    className={className}
    aria-hidden="true"
  >
    <circle cx="10.5" cy="10.5" r="7" />
    <line x1="15.6" y1="15.6" x2="21" y2="21" />
  </svg>
)

export const SpeakerOnIcon: React.FC<IconProps> = ({ className = 'w-4 h-4' }) => (
  <svg
    viewBox="0 0 24 24"
    fill="none"
    stroke="currentColor"
    strokeWidth="1.9"
    strokeLinecap="round"
    strokeLinejoin="round"
    className={className}
    aria-hidden="true"
  >
    <polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5" />
    <path d="M15.54 8.46a5 5 0 0 1 0 7.07" />
    <path d="M18.5 5.5a9 9 0 0 1 0 13" />
  </svg>
)

export const SpeakerMutedIcon: React.FC<IconProps> = ({ className = 'w-4 h-4' }) => (
  <svg
    viewBox="0 0 24 24"
    fill="none"
    stroke="currentColor"
    strokeWidth="1.9"
    strokeLinecap="round"
    strokeLinejoin="round"
    className={className}
    aria-hidden="true"
  >
    <polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5" />
    <line x1="22" y1="9" x2="16" y2="15" />
    <line x1="16" y1="9" x2="22" y2="15" />
  </svg>
)

export const MicIcon: React.FC<IconProps> = ({ className = 'w-3.5 h-3.5' }) => (
  <svg
    viewBox="0 0 24 24"
    fill="none"
    stroke="currentColor"
    strokeWidth="2"
    strokeLinecap="round"
    strokeLinejoin="round"
    className={className}
    aria-hidden="true"
  >
    <rect x="9" y="2" width="6" height="11" rx="3" />
    <path d="M5 10v1a7 7 0 0 0 14 0v-1" />
    <line x1="12" y1="18" x2="12" y2="22" />
    <line x1="8" y1="22" x2="16" y2="22" />
  </svg>
)

export const MicOffIcon: React.FC<IconProps> = ({ className = 'w-3.5 h-3.5' }) => (
  <svg
    viewBox="0 0 24 24"
    fill="none"
    stroke="currentColor"
    strokeWidth="2"
    strokeLinecap="round"
    strokeLinejoin="round"
    className={className}
    aria-hidden="true"
  >
    <line x1="2" y1="2" x2="22" y2="22" />
    <path d="M18.89 13.23A7.12 7.12 0 0 0 19 11v-1" />
    <path d="M5 10v1a7 7 0 0 0 12 4.95" />
    <path d="M15 9.34V5a3 3 0 0 0-5.68-1.33" />
    <path d="M9 9v2a3 3 0 0 0 5.12 2.12" />
    <line x1="12" y1="18" x2="12" y2="22" />
    <line x1="8" y1="22" x2="16" y2="22" />
  </svg>
)

export const SkipBackIcon: React.FC<IconProps> = ({ className = 'w-4 h-4' }) => (
  <svg viewBox="0 0 24 24" fill="currentColor" className={className} aria-hidden="true">
    <rect x="4" y="5" width="2.4" height="14" rx="1" />
    <path d="M19 5.8a.8.8 0 0 0-1.26-.65L8.6 11.35a.8.8 0 0 0 0 1.3l9.14 6.2A.8.8 0 0 0 19 18.2V5.8Z" />
  </svg>
)

export const SkipForwardIcon: React.FC<IconProps> = ({ className = 'w-4 h-4' }) => (
  <svg viewBox="0 0 24 24" fill="currentColor" className={className} aria-hidden="true">
    <rect x="17.6" y="5" width="2.4" height="14" rx="1" />
    <path d="M5 5.8a.8.8 0 0 1 1.26-.65l9.14 6.2a.8.8 0 0 1 0 1.3l-9.14 6.2A.8.8 0 0 1 5 18.2V5.8Z" />
  </svg>
)

export const PlayIcon: React.FC<IconProps> = ({ className = 'w-5 h-5' }) => (
  <svg viewBox="0 0 24 24" fill="currentColor" className={className} aria-hidden="true">
    <path d="M7.5 4.8a1 1 0 0 1 1.54-.84l11.2 7.2a1 1 0 0 1 0 1.68l-11.2 7.2A1 1 0 0 1 7.5 19.2V4.8Z" />
  </svg>
)

export const PauseIcon: React.FC<IconProps> = ({ className = 'w-5 h-5' }) => (
  <svg viewBox="0 0 24 24" fill="currentColor" className={className} aria-hidden="true">
    <rect x="6.5" y="5" width="3.8" height="14" rx="1.2" />
    <rect x="13.7" y="5" width="3.8" height="14" rx="1.2" />
  </svg>
)

export const RepeatIcon: React.FC<IconProps> = ({ className = 'w-4 h-4' }) => (
  <svg
    viewBox="0 0 24 24"
    fill="none"
    stroke="currentColor"
    strokeWidth="2"
    strokeLinecap="round"
    strokeLinejoin="round"
    className={className}
    aria-hidden="true"
  >
    <polyline points="17 1 21 5 17 9" />
    <path d="M3 11V9a4 4 0 0 1 4-4h14" />
    <polyline points="7 23 3 19 7 15" />
    <path d="M21 13v2a4 4 0 0 1-4 4H3" />
  </svg>
)

export const MoreDotsIcon: React.FC<IconProps> = ({ className = 'w-4 h-4' }) => (
  <svg viewBox="0 0 24 24" fill="currentColor" className={className} aria-hidden="true">
    <circle cx="12" cy="5.5" r="1.75" />
    <circle cx="12" cy="12" r="1.75" />
    <circle cx="12" cy="18.5" r="1.75" />
  </svg>
)

// 5x7 dot-matrix glyphs matching the Nothing-style dotted clock in the reference screenshot
const DOT_GLYPHS: Record<string, string[]> = {
  '0': [
    '01110',
    '10001',
    '10001',
    '10001',
    '10001',
    '10001',
    '01110',
  ],
  '1': [
    '00100',
    '01100',
    '00100',
    '00100',
    '00100',
    '00100',
    '01110',
  ],
  '2': [
    '01110',
    '10001',
    '00001',
    '00110',
    '01000',
    '10000',
    '11111',
  ],
  '3': [
    '01110',
    '10001',
    '00001',
    '00110',
    '00001',
    '10001',
    '01110',
  ],
  '4': [
    '00010',
    '00110',
    '01010',
    '10010',
    '11111',
    '00010',
    '00010',
  ],
  '5': [
    '11111',
    '10000',
    '11110',
    '00001',
    '00001',
    '10001',
    '01110',
  ],
  '6': [
    '01110',
    '10000',
    '11110',
    '10001',
    '10001',
    '10001',
    '01110',
  ],
  '7': [
    '11111',
    '00001',
    '00010',
    '00100',
    '01000',
    '01000',
    '01000',
  ],
  '8': [
    '01110',
    '10001',
    '10001',
    '01110',
    '10001',
    '10001',
    '01110',
  ],
  '9': [
    '01110',
    '10001',
    '10001',
    '01111',
    '00001',
    '00001',
    '01110',
  ],
  ':': [
    '0',
    '0',
    '1',
    '0',
    '1',
    '0',
    '0',
  ],
}

export const DotMatrixClock: React.FC<{ time: string; className?: string }> = ({
  time,
  className = 'h-12 sm:h-14',
}) => {
  const step = 6
  const gap = 8
  let cursorX = 0
  const dots: Array<{ cx: number; cy: number }> = []

  for (const ch of time) {
    const glyph = DOT_GLYPHS[ch] || DOT_GLYPHS['0']
    const cols = glyph[0].length
    for (let r = 0; r < glyph.length; r++) {
      for (let c = 0; c < cols; c++) {
        if (glyph[r][c] === '1') {
          dots.push({
            cx: cursorX + c * step + 2.5,
            cy: r * step + 2.5,
          })
        }
      }
    }
    cursorX += cols * step + gap
  }

  const totalWidth = Math.max(1, cursorX - gap + 1)
  const totalHeight = 7 * step

  return (
    <svg
      viewBox={`0 0 ${totalWidth} ${totalHeight}`}
      className={`${className} w-auto text-white drop-shadow-[0_0_14px_rgba(255,255,255,0.45)]`}
      role="img"
      aria-label={time}
    >
      {dots.map((d, idx) => (
        <circle key={idx} cx={d.cx} cy={d.cy} r="2.05" fill="currentColor" />
      ))}
    </svg>
  )
}
