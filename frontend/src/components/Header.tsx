import React, { useState } from 'react'

interface HeaderProps {
  fileName?: string | null
  isLoading?: boolean
  scriptMode?: 'hinglish' | 'original'
  onToggleScript?: (mode: 'hinglish' | 'original') => void
  onUploadClick?: () => void
  onBackClick?: () => void
  onSearch?: (query: string) => void
}

export const Header: React.FC<HeaderProps> = ({
  scriptMode = 'hinglish',
  onToggleScript,
  onUploadClick: _onUploadClick,
  onBackClick,
  onSearch,
}) => {
  const [searchQuery, setSearchQuery] = useState('')

  const handleBack = () => {
    if (onBackClick) {
      onBackClick()
    } else if (window.history.length > 1) {
      window.history.back()
    }
  }

  const handleKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'Enter' && onSearch) {
      onSearch(searchQuery)
    }
  }

  return (
    <header className="sticky top-0 z-50 w-full flex items-center justify-between px-6 sm:px-10 py-5 bg-transparent pointer-events-auto">
      {/* Left side: Disc logo (||>) and clean white text disc */}
      <div className="flex items-center gap-2.5">
        <img
          src="/disc-logo.svg"
          alt="Disc logo"
          className="w-7 h-7 text-white drop-shadow-[0_0_12px_rgba(255,255,255,0.4)]"
        />
        <span className="text-xl font-bold tracking-tight text-white lowercase">
          disc
        </span>
      </div>

      {/* Center Nav: Floating translucent pills for Back, Hinglish & Hindi */}
      <div className="flex items-center gap-2 sm:gap-2.5">
        {/* Back Button: floating frosted circle */}
        <button
          type="button"
          onClick={handleBack}
          title="Back"
          className="w-10 h-10 rounded-full bg-white/[0.08] hover:bg-white/[0.16] border border-white/20 flex items-center justify-center text-white/90 hover:text-white transition-all shadow-[0_8px_20px_rgba(0,0,0,0.3)] backdrop-blur-2xl cursor-pointer"
        >
          <span className="text-base font-light leading-none select-none">←</span>
        </button>

        {/* Separate Hinglish and Hindi buttons: floating translucent frosted pills with equal size */}
        {onToggleScript && (
          <div className="flex items-center gap-2">
            {/* Hinglish Button */}
            <button
              type="button"
              onClick={() => onToggleScript('hinglish')}
              className={`w-24 h-10 rounded-full text-xs font-semibold tracking-wide transition-all duration-200 select-none cursor-pointer backdrop-blur-2xl flex items-center justify-center ${
                scriptMode === 'hinglish'
                  ? 'bg-white/95 text-slate-950 border border-white shadow-[0_0_25px_rgba(255,255,255,0.4)] font-bold'
                  : 'bg-white/[0.08] text-white/85 hover:text-white hover:bg-white/[0.16] border border-white/20 shadow-[0_8px_20px_rgba(0,0,0,0.3)]'
              }`}
            >
              Hinglish
            </button>

            {/* Hindi Button */}
            <button
              type="button"
              onClick={() => onToggleScript('original')}
              className={`w-24 h-10 rounded-full text-xs font-semibold tracking-wide transition-all duration-200 select-none cursor-pointer backdrop-blur-2xl flex items-center justify-center ${
                scriptMode === 'original'
                  ? 'bg-white/95 text-slate-950 border border-white shadow-[0_0_25px_rgba(255,255,255,0.4)] font-bold'
                  : 'bg-white/[0.08] text-white/85 hover:text-white hover:bg-white/[0.16] border border-white/20 shadow-[0_8px_20px_rgba(0,0,0,0.3)]'
              }`}
            >
              हिंदी
            </button>
          </div>
        )}
      </div>

      {/* Right side: Search Text Box + Avatar Pill */}
      <div className="flex items-center gap-3">
        <div className="hidden sm:flex items-center gap-2 px-3.5 py-1.5 rounded-full bg-white/[0.08] hover:bg-white/[0.12] focus-within:bg-white/[0.14] focus-within:border-white/40 border border-white/20 shadow-[0_8px_20px_rgba(0,0,0,0.3)] backdrop-blur-2xl transition-all duration-200">
          <span className="text-white/60 text-xs select-none">🔍</span>
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="Search lyrics..."
            className="w-36 md:w-48 bg-transparent text-xs text-white placeholder-white/50 focus:outline-none"
          />
        </div>
        <div className="w-9 h-9 rounded-full bg-gradient-to-tr from-amber-400 to-emerald-400 p-[1.5px] cursor-pointer shadow-[0_4px_15px_rgba(0,0,0,0.4)]">
          <div className="w-full h-full rounded-full bg-slate-900 flex items-center justify-center text-xs font-bold text-white overflow-hidden">
            🎵
          </div>
        </div>
      </div>
    </header>
  )
}

export default Header
