"""
Demo Audio Generator
Synthesizes clean, lightweight sample audio stems (full mix, instrumental, and vocal)
for offline university presentation and evaluation.
"""
import math
import wave
import struct
from pathlib import Path

def generate_tone(freq: float, duration: float, sample_rate: int = 22050, amplitude: float = 0.4):
    """Generates sine wave samples with envelope smoothing."""
    num_samples = int(sample_rate * duration)
    samples = []
    fade_len = int(sample_rate * 0.05)  # 50ms smooth fade
    
    for i in range(num_samples):
        # Sine wave
        t = float(i) / sample_rate
        val = math.sin(2.0 * math.pi * freq * t)
        
        # Envelope attack/decay
        env = 1.0
        if i < fade_len:
            env = i / fade_len
        elif i > num_samples - fade_len:
            env = (num_samples - i) / fade_len
            
        samples.append(val * amplitude * env)
    return samples

def write_wav(path: Path, samples, sample_rate: int = 22050):
    """Writes floating point samples (-1.0 to 1.0) to a 16-bit PCM mono WAV file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), 'wb') as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        
        packed_frames = bytearray()
        for s in samples:
            clamped = max(-1.0, min(1.0, s))
            int_val = int(clamped * 32767.0)
            packed_frames.extend(struct.pack('<h', int_val))
        wf.writeframes(packed_frames)

def build_demo_audio_stems(target_dir: Path, duration: float = 16.0, sample_rate: int = 22050):
    """
    Creates 3 synchronized stems:
    1. vocals.wav: melodic lead vocal synth
    2. no_vocals.wav: rich chordal instrumental backing
    3. original_track.wav: full mix of vocals + backing
    """
    target_dir.mkdir(parents=True, exist_ok=True)
    total_samples = int(duration * sample_rate)
    
    inst_samples = [0.0] * total_samples
    vocal_samples = [0.0] * total_samples
    
    # Simple acoustic progression: C (261.63Hz) -> Am (220.0Hz) -> F (174.61Hz) -> G (196.0Hz)
    chords = [
        [261.63, 329.63, 392.00],  # C major
        [220.00, 261.63, 329.63],  # A minor
        [174.61, 220.00, 261.63],  # F major
        [196.00, 246.94, 293.66],  # G major
    ]
    
    # 1. Synthesize instrumental backing track (rhythmic arpeggio & bass)
    chord_duration = duration / 4.0
    for c_idx, chord in enumerate(chords):
        c_start_sample = int(c_idx * chord_duration * sample_rate)
        c_samples = int(chord_duration * sample_rate)
        
        for i in range(c_samples):
            idx = c_start_sample + i
            if idx >= total_samples:
                break
            t = float(i) / sample_rate
            # Bass fundamental
            bass = 0.22 * math.sin(2.0 * math.pi * (chord[0] / 2.0) * t)
            # Gentle pulsing chord harmonies
            harm = 0.12 * math.sin(2.0 * math.pi * chord[1] * t) + 0.10 * math.sin(2.0 * math.pi * chord[2] * t)
            # Rhythmic 8th-note pulse
            pulse = 0.7 + 0.3 * math.cos(2.0 * math.pi * 4.0 * t)
            inst_samples[idx] = (bass + harm) * pulse

    # 2. Synthesize vocal track (lead melody line with vibrato)
    vocal_melody = [
        (0.5, 2.5, 392.00),   # G4
        (3.0, 4.8, 440.00),   # A4
        (5.5, 7.2, 349.23),   # F4
        (7.8, 9.8, 392.00),   # G4
        (10.5, 12.0, 523.25), # C5
        (12.5, 14.5, 493.88), # B4
    ]
    
    for start_t, end_t, freq in vocal_melody:
        if end_t > duration:
            end_t = duration
        start_idx = int(start_t * sample_rate)
        seg_samples = int((end_t - start_t) * sample_rate)
        
        fade = int(0.08 * sample_rate)
        for i in range(seg_samples):
            idx = start_idx + i
            if idx >= total_samples:
                break
            t = float(i) / sample_rate
            # Vocal vibrato
            vibrato = 3.5 * math.sin(2.0 * math.pi * 5.5 * t)
            tone = 0.35 * math.sin(2.0 * math.pi * (freq + vibrato) * t)
            # Warm overtone
            overtone = 0.12 * math.sin(2.0 * math.pi * (freq * 2.0) * t)
            
            env = 1.0
            if i < fade:
                env = i / fade
            elif i > seg_samples - fade:
                env = (seg_samples - i) / fade
                
            vocal_samples[idx] = (tone + overtone) * env

    # 3. Create full original mix
    mix_samples = [0.0] * total_samples
    for i in range(total_samples):
        mix_samples[i] = max(-1.0, min(1.0, inst_samples[i] * 0.75 + vocal_samples[i] * 0.85))

    # Write files to target cache
    write_wav(target_dir / "vocals.wav", vocal_samples, sample_rate)
    write_wav(target_dir / "no_vocals.wav", inst_samples, sample_rate)
    write_wav(target_dir / "original_track.wav", mix_samples, sample_rate)

if __name__ == "__main__":
    cache_dir = Path(__file__).resolve().parent / "cache"
    print(f"Synthesizing demo audio stems in {cache_dir}...")
    build_demo_audio_stems(cache_dir / "bohemian-rhapsody", duration=18.0)
    build_demo_audio_stems(cache_dir / "fly-me-to-the-moon", duration=16.0)
    print("Demo audio stems generated successfully.")

