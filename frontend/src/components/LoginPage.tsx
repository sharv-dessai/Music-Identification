import React, { useEffect, useRef, useState } from 'react'
import axios from 'axios'
import type { AuthConfigResponse, AuthResponse, AuthUser } from '../types/auth'

interface GoogleCredentialResponse {
  credential?: string
  select_by?: string
}

declare global {
  interface Window {
    google?: {
      accounts?: {
        id?: {
          initialize: (options: {
            client_id: string
            callback: (response: GoogleCredentialResponse) => void
            auto_select?: boolean
          }) => void
          renderButton: (
            parent: HTMLElement,
            options: {
              theme?: 'outline' | 'filled_blue' | 'filled_black'
              size?: 'large' | 'medium' | 'small'
              text?: 'signin_with' | 'signup_with' | 'continue_with' | 'signin'
              shape?: 'rectangular' | 'pill' | 'circle' | 'square'
              width?: number | string
              logo_alignment?: 'left' | 'center'
            }
          ) => void
        }
      }
    }
  }
}

interface LoginPageProps {
  onLoginSuccess: (token: string, user: AuthUser) => void
}

export const LoginPage: React.FC<LoginPageProps> = ({ onLoginSuccess }) => {
  const [authTab, setAuthTab] = useState<'login' | 'register'>('login')
  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)

  const [isSubmitting, setIsSubmitting] = useState(false)
  const [isGoogleSubmitting, setIsGoogleSubmitting] = useState(false)
  const [errorMessage, setErrorMessage] = useState<string | null>(null)

  const [googleClientId, setGoogleClientId] = useState<string>(
    (import.meta.env.VITE_GOOGLE_CLIENT_ID as string | undefined)?.trim() || ''
  )
  const [googleScriptReady, setGoogleScriptReady] = useState<boolean>(() =>
    Boolean(typeof window !== 'undefined' && window.google?.accounts?.id)
  )
  const [showGoogleSetupHint, setShowGoogleSetupHint] = useState(false)
  const googleButtonRef = useRef<HTMLDivElement | null>(null)

  // Fetch public auth configuration (allows backend .env GOOGLE_CLIENT_ID without rebuild)
  useEffect(() => {
    const controller = new AbortController()
    axios
      .get<AuthConfigResponse>('/api/auth/config', { signal: controller.signal })
      .then((res) => {
        if (controller.signal.aborted) return
        const serverClientId = (res.data?.google_client_id || '').trim()
        if (serverClientId && !googleClientId) {
          setGoogleClientId(serverClientId)
        }
      })
      .catch(() => {
        // Backend may still be booting; Vite env value (if any) will still work
      })
    return () => {
      controller.abort()
    }
  }, [googleClientId])

  // Wait for Google Identity Services script loaded in index.html
  useEffect(() => {
    if (!googleClientId || googleScriptReady) return

    const interval = setInterval(() => {
      if (window.google?.accounts?.id) {
        setGoogleScriptReady(true)
        clearInterval(interval)
      }
    }, 200)

    const timeout = setTimeout(() => clearInterval(interval), 10000)
    return () => {
      clearInterval(interval)
      clearTimeout(timeout)
    }
  }, [googleClientId, googleScriptReady])

  // Initialize & render the official Google Sign-In button when GIS + client ID are ready
  useEffect(() => {
    if (!googleClientId || !googleScriptReady || !googleButtonRef.current) return
    const gsi = window.google?.accounts?.id
    if (!gsi) return

    gsi.initialize({
      client_id: googleClientId,
      callback: async (response: GoogleCredentialResponse) => {
        if (!response.credential) {
          setErrorMessage('Google sign-in did not return a credential token.')
          return
        }
        setErrorMessage(null)
        setIsGoogleSubmitting(true)
        try {
          const authRes = await axios.post<AuthResponse>('/api/auth/google', {
            credential: response.credential,
          })
          onLoginSuccess(authRes.data.access_token, authRes.data.user)
        } catch (err: any) {
          const detail = err?.response?.data?.detail
          setErrorMessage(
            typeof detail === 'string'
              ? detail
              : 'Google sign-in verification failed. Please try again.'
          )
        } finally {
          setIsGoogleSubmitting(false)
        }
      },
    })

    googleButtonRef.current.innerHTML = ''
    gsi.renderButton(googleButtonRef.current, {
      theme: 'filled_black',
      size: 'large',
      text: 'continue_with',
      shape: 'pill',
      width: 340,
      logo_alignment: 'left',
    })
  }, [googleClientId, googleScriptReady, onLoginSuccess])

  const handleEmailSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setErrorMessage(null)

    if (authTab === 'register' && !name.trim()) {
      setErrorMessage('Please enter your display name.')
      return
    }
    if (!email.trim()) {
      setErrorMessage('Please enter your email address.')
      return
    }
    if (authTab === 'register' && password.length < 6) {
      setErrorMessage('Password must be at least 6 characters long.')
      return
    }

    setIsSubmitting(true)
    try {
      const endpoint = authTab === 'login' ? '/api/auth/login' : '/api/auth/register'
      const payload =
        authTab === 'login'
          ? { email: email.trim(), password }
          : { name: name.trim(), email: email.trim(), password }

      const res = await axios.post<AuthResponse>(endpoint, payload)
      onLoginSuccess(res.data.access_token, res.data.user)
    } catch (err: any) {
      const detail = err?.response?.data?.detail
      setErrorMessage(
        typeof detail === 'string'
          ? detail
          : authTab === 'login'
          ? 'Sign in failed. Please check your credentials.'
          : 'Registration failed. Please try again.'
      )
    } finally {
      setIsSubmitting(false)
    }
  }

  return (
    <div className="relative w-full flex-1 flex flex-col justify-between overflow-y-auto">
      {/* Ambient emerald & amber radial highlights */}
      <div className="absolute -top-32 -left-24 w-96 h-96 rounded-full bg-emerald-500/15 blur-3xl pointer-events-none" />
      <div className="absolute -bottom-32 -right-24 w-96 h-96 rounded-full bg-amber-400/15 blur-3xl pointer-events-none" />

      {/* Top Landing Header */}
      <header className="relative z-10 w-full flex items-center justify-between px-6 sm:px-10 py-6">
        <div className="flex items-center gap-2.5">
          <img
            src="/disc-logo.svg"
            alt="Disc logo"
            className="w-8 h-8 drop-shadow-[0_0_12px_rgba(255,255,255,0.45)]"
          />
          <span className="text-2xl font-bold tracking-tight text-white lowercase">
            disc
          </span>
        </div>

        <div className="hidden sm:flex items-center gap-2 px-3.5 py-1.5 rounded-full bg-white/[0.06] border border-white/15 text-xs text-white/75 backdrop-blur-xl">
          <span className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse" />
          <span>Music Identification &amp; Live Karaoke Studio</span>
        </div>
      </header>

      {/* Centered Login Card */}
      <main className="relative z-10 flex-1 flex items-center justify-center px-6 sm:px-10 pb-12 pt-2">
        <div className="w-full max-w-md rounded-3xl bg-white/[0.07] border border-white/15 backdrop-blur-2xl p-6 sm:p-8 shadow-[0_25px_70px_rgba(0,0,0,0.65)] flex flex-col gap-5">
              {/* Card Title + Mode Tabs */}
              <div className="flex flex-col gap-4">
                <div className="flex flex-col gap-1 text-center items-center">
                  <h2 className="text-2xl font-bold text-white tracking-tight">
                    {authTab === 'login' ? 'Welcome back' : 'Create your account'}
                  </h2>
                  <p className="text-xs text-white/60">
                    {authTab === 'login'
                      ? 'Sign in to access the karaoke studio and lyric teleprompter.'
                      : 'Get started with instant vocal isolation and synced lyrics.'}
                  </p>
                </div>

                <div className="grid grid-cols-2 p-1 rounded-full bg-black/30 border border-white/10">
                  <button
                    type="button"
                    onClick={() => {
                      setAuthTab('login')
                      setErrorMessage(null)
                    }}
                    className={`py-2 rounded-full text-xs font-semibold transition-all cursor-pointer ${
                      authTab === 'login'
                        ? 'bg-white text-slate-950 shadow-md font-bold'
                        : 'text-white/70 hover:text-white'
                    }`}
                  >
                    Sign In
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setAuthTab('register')
                      setErrorMessage(null)
                    }}
                    className={`py-2 rounded-full text-xs font-semibold transition-all cursor-pointer ${
                      authTab === 'register'
                        ? 'bg-white text-slate-950 shadow-md font-bold'
                        : 'text-white/70 hover:text-white'
                    }`}
                  >
                    Create Account
                  </button>
                </div>
              </div>

              {/* Google Account Sign-In */}
              <div className="flex flex-col items-center gap-2.5">
                {googleClientId ? (
                  <div className="w-full flex flex-col items-center gap-2">
                    <div
                      ref={googleButtonRef}
                      className="min-h-[44px] flex items-center justify-center w-full"
                    />
                    {isGoogleSubmitting && (
                      <p className="text-xs text-amber-300 animate-pulse">
                        Verifying Google account...
                      </p>
                    )}
                  </div>
                ) : (
                  <>
                    <button
                      type="button"
                      onClick={() => setShowGoogleSetupHint((prev) => !prev)}
                      className="w-full py-2.5 px-4 rounded-full bg-white text-slate-900 hover:bg-white/90 font-semibold text-sm flex items-center justify-center gap-3 shadow-[0_6px_25px_rgba(255,255,255,0.2)] transition-all cursor-pointer active:scale-[0.99]"
                    >
                      <svg className="w-4 h-4 shrink-0" viewBox="0 0 24 24" aria-hidden="true">
                        <path
                          fill="#4285F4"
                          d="M23.745 12.27c0-.7-.06-1.4-.19-2.07H12v4.51h6.6c-.29 1.52-1.14 2.82-2.4 3.68v3.05h3.88c2.27-2.09 3.665-5.17 3.665-9.17Z"
                        />
                        <path
                          fill="#34A853"
                          d="M12 24c3.24 0 5.95-1.08 7.93-2.91l-3.88-3.05c-1.08.72-2.45 1.16-4.05 1.16-3.12 0-5.77-2.11-6.72-4.96H1.29v3.14C3.26 21.3 7.31 24 12 24Z"
                        />
                        <path
                          fill="#FBBC05"
                          d="M5.28 14.24c-.24-.72-.38-1.49-.38-2.24s.14-1.52.38-2.24V6.62H1.29C.47 8.24 0 10.06 0 12s.47 3.76 1.29 5.38l3.99-3.14Z"
                        />
                        <path
                          fill="#EA4335"
                          d="M12 4.75c1.77 0 3.35.61 4.6 1.8l3.42-3.42C17.95 1.19 15.24 0 12 0 7.31 0 3.26 2.7 1.29 6.62l3.99 3.14c.95-2.85 3.6-4.96 6.72-4.96Z"
                        />
                      </svg>
                      <span>Continue with Google</span>
                    </button>

                    {showGoogleSetupHint && (
                      <div className="w-full rounded-2xl bg-amber-500/10 border border-amber-300/25 p-3 text-[11px] text-amber-100/90 leading-relaxed">
                        <p className="font-semibold text-amber-300 mb-1">
                          Google OAuth Client ID Required
                        </p>
                        <p>
                          Add <code className="px-1 py-0.5 rounded bg-black/40">GOOGLE_CLIENT_ID=...</code>{' '}
                          to <code className="px-1 py-0.5 rounded bg-black/40">.env</code> (see{' '}
                          <code className="px-1 py-0.5 rounded bg-black/40">.env.example</code>) with{' '}
                          <code className="px-1 py-0.5 rounded bg-black/40">http://localhost:5173</code>{' '}
                          in Authorized JavaScript origins, then restart the app.
                        </p>
                      </div>
                    )}
                  </>
                )}
              </div>

              {/* Divider */}
              <div className="flex items-center gap-3">
                <div className="h-px flex-1 bg-white/15" />
                <span className="text-[11px] uppercase tracking-wider text-white/45 font-medium">
                  or continue with email
                </span>
                <div className="h-px flex-1 bg-white/15" />
              </div>

              {/* Email / Password Form */}
              <form onSubmit={handleEmailSubmit} className="flex flex-col gap-3.5">
                {authTab === 'register' && (
                  <div className="flex flex-col gap-1.5">
                    <label htmlFor="auth-name" className="text-xs font-medium text-white/75">
                      Display Name
                    </label>
                    <input
                      id="auth-name"
                      type="text"
                      value={name}
                      onChange={(e) => setName(e.target.value)}
                      placeholder="Your name"
                      autoComplete="name"
                      className="w-full px-4 py-2.5 rounded-xl bg-black/30 border border-white/15 focus:border-white/45 text-sm text-white placeholder-white/35 focus:outline-none transition"
                    />
                  </div>
                )}

                <div className="flex flex-col gap-1.5">
                  <label htmlFor="auth-email" className="text-xs font-medium text-white/75">
                    Email Address
                  </label>
                  <input
                    id="auth-email"
                    type="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="you@example.com"
                    autoComplete="email"
                    className="w-full px-4 py-2.5 rounded-xl bg-black/30 border border-white/15 focus:border-white/45 text-sm text-white placeholder-white/35 focus:outline-none transition"
                  />
                </div>

                <div className="flex flex-col gap-1.5">
                  <label htmlFor="auth-password" className="text-xs font-medium text-white/75">
                    Password
                  </label>
                  <div className="relative flex items-center">
                    <input
                      id="auth-password"
                      type={showPassword ? 'text' : 'password'}
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      placeholder={authTab === 'register' ? 'At least 6 characters' : 'Enter password'}
                      autoComplete={authTab === 'login' ? 'current-password' : 'new-password'}
                      className="w-full px-4 py-2.5 pr-14 rounded-xl bg-black/30 border border-white/15 focus:border-white/45 text-sm text-white placeholder-white/35 focus:outline-none transition"
                    />
                    <button
                      type="button"
                      onClick={() => setShowPassword((prev) => !prev)}
                      className="absolute right-3 text-[11px] font-medium text-white/55 hover:text-white cursor-pointer"
                    >
                      {showPassword ? 'Hide' : 'Show'}
                    </button>
                  </div>
                </div>

                {errorMessage && (
                  <div className="rounded-xl bg-red-500/15 border border-red-400/30 px-3.5 py-2.5 text-xs text-red-200">
                    {errorMessage}
                  </div>
                )}

                <button
                  type="submit"
                  disabled={isSubmitting || isGoogleSubmitting}
                  className="mt-1 w-full py-3 rounded-full bg-gradient-to-r from-amber-300 to-emerald-300 text-slate-950 font-bold text-sm shadow-[0_0_25px_rgba(251,191,36,0.3)] hover:brightness-105 active:scale-[0.99] transition-all disabled:opacity-60 cursor-pointer"
                >
                  {isSubmitting
                    ? authTab === 'login'
                      ? 'Signing in...'
                      : 'Creating account...'
                    : authTab === 'login'
                    ? 'Sign In'
                    : 'Create Account'}
                </button>
              </form>
        </div>
      </main>
    </div>
  )
}

export default LoginPage
