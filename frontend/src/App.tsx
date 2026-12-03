import { useCallback, useEffect, useState } from 'react'
import axios from 'axios'
import { KaraokePlayer } from './components/KaraokePlayer'
import { LoginPage } from './components/LoginPage'
import type { AuthUser } from './types/auth'

const TOKEN_STORAGE_KEY = 'disc_auth_token'
const USER_STORAGE_KEY = 'disc_auth_user'

function readStoredUser(): AuthUser | null {
  try {
    const token = localStorage.getItem(TOKEN_STORAGE_KEY)
    const rawUser = localStorage.getItem(USER_STORAGE_KEY)
    if (!token || !rawUser) return null
    return JSON.parse(rawUser) as AuthUser
  } catch {
    return null
  }
}

function App() {
  const [user, setUser] = useState<AuthUser | null>(() => readStoredUser())
  const [isCheckingSession, setIsCheckingSession] = useState<boolean>(() => {
    try {
      const token = localStorage.getItem(TOKEN_STORAGE_KEY)
      return Boolean(token && !readStoredUser())
    } catch {
      return false
    }
  })

  const clearSession = useCallback(() => {
    try {
      localStorage.removeItem(TOKEN_STORAGE_KEY)
      localStorage.removeItem(USER_STORAGE_KEY)
    } catch {
      // Ignore storage errors
    }
    delete axios.defaults.headers.common['Authorization']
    setUser(null)
  }, [])

  useEffect(() => {
    let token: string | null = null
    try {
      token = localStorage.getItem(TOKEN_STORAGE_KEY)
    } catch {
      token = null
    }

    if (!token) return

    axios.defaults.headers.common['Authorization'] = `Bearer ${token}`
    const controller = new AbortController()

    axios
      .get<{ user: AuthUser }>('/api/auth/me', {
        headers: { Authorization: `Bearer ${token}` },
        signal: controller.signal,
      })
      .then((res) => {
        if (controller.signal.aborted) return
        setUser(res.data.user)
        try {
          localStorage.setItem(USER_STORAGE_KEY, JSON.stringify(res.data.user))
        } catch {
          // Ignore storage errors
        }
      })
      .catch((err) => {
        if (controller.signal.aborted) return
        if (err?.response?.status === 401) {
          clearSession()
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) setIsCheckingSession(false)
      })

    return () => {
      controller.abort()
    }
  }, [clearSession])

  const handleLoginSuccess = useCallback((token: string, loggedInUser: AuthUser) => {
    try {
      localStorage.setItem(TOKEN_STORAGE_KEY, token)
      localStorage.setItem(USER_STORAGE_KEY, JSON.stringify(loggedInUser))
    } catch {
      // Ignore storage errors
    }
    axios.defaults.headers.common['Authorization'] = `Bearer ${token}`
    setUser(loggedInUser)
    setIsCheckingSession(false)
  }, [])

  return (
    <div className="relative min-h-screen w-full bg-[#0a0f0d] text-slate-100 flex items-center justify-center p-3 sm:p-6 lg:p-10 overflow-hidden font-sans select-none">
      {/* Cinematic Blurred Ambient Background (Directly from video reference) */}
      <div
        className="fixed inset-0 bg-cover bg-center bg-no-repeat scale-110 filter blur-3xl opacity-40 pointer-events-none"
        style={{ backgroundImage: 'url("/app-bg.jpg")' }}
      />
      <div className="fixed inset-0 bg-gradient-to-b from-[#0a0f0d]/80 via-[#0a0f0d]/50 to-[#0a0f0d]/90 pointer-events-none" />

      {/* Main Glassmorphism Window Container */}
      <div className="relative z-10 w-full max-w-[1380px] min-h-[760px] lg:min-h-[820px] rounded-[36px] overflow-hidden border border-white/10 shadow-[0_30px_90px_rgba(0,0,0,0.85)] bg-[#0f1715]/75 backdrop-blur-2xl flex flex-col">
        {isCheckingSession && !user ? (
          <div className="flex-1 flex flex-col items-center justify-center gap-3 text-white/75">
            <div className="w-7 h-7 rounded-full border-2 border-amber-300 border-t-transparent animate-spin" />
            <span className="text-sm font-medium">Restoring session...</span>
          </div>
        ) : !user ? (
          <LoginPage onLoginSuccess={handleLoginSuccess} />
        ) : (
          <KaraokePlayer user={user} onLogout={clearSession} />
        )}
      </div>
    </div>
  )
}

export default App
