import { KaraokePlayer } from './components/KaraokePlayer'

function App() {
  return (
    <div className="relative min-h-screen w-full bg-[#0a0f0d] text-slate-100 flex items-center justify-center p-3 sm:p-6 lg:p-10 overflow-hidden font-sans select-none">
      {/* Cinematic Blurred Ambient Background (Directly from video reference) */}
      <div 
        className="fixed inset-0 bg-cover bg-center bg-no-repeat scale-110 filter blur-3xl opacity-40 pointer-events-none"
        style={{ backgroundImage: 'url("/app-bg.jpg")' }}
      />
      <div className="fixed inset-0 bg-gradient-to-b from-[#0a0f0d]/80 via-[#0a0f0d]/50 to-[#0a0f0d]/90 pointer-events-none" />

      {/* Main Glassmorphism Window Container (like the video mockup tablet/app window) */}
      <div className="relative z-10 w-full max-w-[1380px] min-h-[760px] lg:min-h-[820px] rounded-[36px] overflow-hidden border border-white/10 shadow-[0_30px_90px_rgba(0,0,0,0.85)] bg-[#0f1715]/75 backdrop-blur-2xl flex flex-col">
        <KaraokePlayer />
      </div>
    </div>
  )
}

export default App
