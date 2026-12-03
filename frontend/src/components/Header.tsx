import React, { useEffect, useRef, useState } from 'react'
import type { AuthUser } from '../types/auth'
import { MusicNoteIcon, SearchIcon } from './PlayerIcons'

interface HeaderProps {
  fileName?: string | null
  isLoading?: boolean
  scriptMode?: 'hinglish' | 'original'
  onToggleScript?: (mode: 'hinglish' | 'original') => void
  onUploadClick?: () => void
  onBackClick?: () => void
  onSearch?: (query: string) => void
  user?: AuthUser | null
  onLogout?: () => void
}

export const Header: React.FC<HeaderProps> = ({
  scriptMode = 'hinglish',
  onToggleScript,
  onUploadClick: _onUploadClick,
  onBackClick,
  onSearch,
  user,
  onLogout,
}) => {
  const [searchQuery, setSearchQuery] = useState('')
  const [menuOpen, setMenuOpen] = useState(false)
  const menuRef = useRef<HTMLDivElement | null>(null)

  useEffect(() => {
    const handleOutsideClick = (event: MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(event.target as Node)) {
        setMenuOpen(false)
      }
    }
    document.addEventListener('mousedown', handleOutsideClick)
    return () => document.removeEventListener('mousedown', handleOutsideClick)
  }, [])

  const initials = (user?.name || user?.email || 'D')
    .trim()
    .split(/\s+/)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase() || '')
    .join('')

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
              English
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
          <SearchIcon className="w-3.5 h-3.5 text-white/75 shrink-0" />
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="Search music"
            className="w-36 md:w-48 bg-transparent text-xs text-white placeholder-white/50 focus:outline-none"
          />
        </div>
        <div ref={menuRef} className="relative">
          <button
            type="button"
            onClick={() => setMenuOpen((prev) => !prev)}
            title={user ? `${user.name} (${user.email})` : 'Account'}
            className="w-9 h-9 rounded-full bg-gradient-to-tr from-amber-400 to-emerald-400 p-[1.5px] cursor-pointer shadow-[0_4px_15px_rgba(0,0,0,0.4)] hover:scale-105 transition-transform"
          >
            <div className="w-full h-full rounded-full bg-slate-900 flex items-center justify-center text-xs font-bold text-white overflow-hidden">
              {user?.picture ? (
                <img
                  src={user.picture}
                  alt={user.name}
                  referrerPolicy="no-referrer"
                  className="w-full h-full object-cover"
                />
              ) : user ? (
                <span>{initials}</span>
              ) : (
                <MusicNoteIcon className="w-4 h-4 text-white" />
              )}
            </div>
          </button>

          {menuOpen && user && (
            <div className="absolute right-0 mt-2.5 w-64 rounded-2xl bg-[#101a16]/95 border border-white/15 shadow-[0_20px_50px_rgba(0,0,0,0.75)] backdrop-blur-2xl p-3.5 z-50 flex flex-col gap-3">
              <div className="flex items-center gap-3">
                <div className="w-10 h-10 rounded-full bg-gradient-to-tr from-amber-400 to-emerald-400 p-[1.5px] shrink-0">
                  <div className="w-full h-full rounded-full bg-slate-900 flex items-center justify-center text-xs font-bold text-white overflow-hidden">
                    {user.picture ? (
                      <img
                        src={user.picture}
                        alt={user.name}
                        referrerPolicy="no-referrer"
                        className="w-full h-full object-cover"
                      />
                    ) : (
                      <span>{initials}</span>
                    )}
                  </div>
                </div>
                <div className="flex flex-col min-w-0">
                  <span className="text-sm font-semibold text-white truncate">{user.name}</span>
                  <span className="text-[11px] text-white/55 truncate">{user.email}</span>
                </div>
              </div>

              <div className="flex items-center justify-between px-2.5 py-1.5 rounded-xl bg-white/[0.05] border border-white/10 text-[11px]">
                <span className="text-white/60">Signed in via</span>
                <span className="font-semibold text-emerald-300 capitalize">
                  {user.provider === 'google' ? 'Google Account' : 'Email'}
                </span>
              </div>

              {onLogout && (
                <button
                  type="button"
                  onClick={() => {
                    setMenuOpen(false)
                    onLogout()
                  }}
                  className="w-full py-2 rounded-xl bg-red-500/15 hover:bg-red-500/25 border border-red-400/25 text-xs font-semibold text-red-200 transition cursor-pointer"
                >
                  Sign Out
                </button>
              )}
            </div>
          )}
        </div>
      </div>
    </header>
  )
}

export default Header
