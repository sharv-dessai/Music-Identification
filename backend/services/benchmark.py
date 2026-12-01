"""
Benchmark & Efficiency Metrics Service
Measures execution times across pipeline stages:
- FFmpeg video audio extraction time
- Demucs vocal/instrumental separation duration
- Faster-Whisper speech-to-text transcription speed
Logs metrics with audio duration, file size, and timestamp to backend/data/performance_log.json.
"""

import os
import sys
import time
import json
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Any, Optional

BACKEND_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BACKEND_DIR / "data"
LOG_FILE = DATA_DIR / "performance_log.json"

# Ensure data dir exists
DATA_DIR.mkdir(parents=True, exist_ok=True)


def get_audio_duration(file_path: Path) -> Optional[float]:
    """
    Retrieves the audio/video duration in seconds using ffprobe or wave.
    """
    file_path = Path(file_path)
    if not file_path.exists():
        return None

    # First attempt: wave module for .wav
    if file_path.suffix.lower() == ".wav":
        try:
            import wave
            with wave.open(str(file_path), "rb") as wf:
                frames = wf.getnframes()
                rate = wf.getframerate()
                if rate > 0:
                    return round(frames / float(rate), 2)
        except Exception:
            pass

    # Second attempt: ffprobe command
    ffprobe_bin = shutil.which("ffprobe")
    if not ffprobe_bin:
        # Check venv Scripts folder
        venv_ffprobe = Path(sys.executable).parent / ("ffprobe.exe" if sys.platform == "win32" else "ffprobe")
        if venv_ffprobe.exists():
            ffprobe_bin = str(venv_ffprobe)

    if ffprobe_bin:
        try:
            cmd = [
                ffprobe_bin,
                "-v", "error",
                "-show_entries", "format=duration",
                "-of", "default=noprint_wrappers=1:nokey=1",
                str(file_path)
            ]
            result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=5)
            if result.returncode == 0 and result.stdout.strip():
                return round(float(result.stdout.strip()), 2)
        except Exception:
            pass

    return None


class PipelineBenchmark:
    """
    Tracks and records timing for individual stages of the karaoke processing pipeline.
    """

    def __init__(self, filename: str, file_path: Optional[Path] = None):
        self.filename = filename
        self.file_path = Path(file_path) if file_path else None
        self.file_size_bytes: int = self.file_path.stat().st_size if (self.file_path and self.file_path.exists()) else 0
        self.audio_duration_seconds: Optional[float] = get_audio_duration(self.file_path) if self.file_path else None

        # Timing tracking in seconds
        self.ffmpeg_extraction_time: Optional[float] = None
        self.demucs_separation_time: Optional[float] = None
        self.whisper_transcription_time: Optional[float] = None

        self._start_times: Dict[str, float] = {}

    def start_stage(self, stage_name: str) -> None:
        """Starts a high-resolution timer for a pipeline stage."""
        self._start_times[stage_name] = time.perf_counter()

    def stop_stage(self, stage_name: str) -> float:
        """
        Stops the timer for a pipeline stage and records the elapsed time in seconds.
        """
        start = self._start_times.pop(stage_name, None)
        if start is None:
            return 0.0
        elapsed = round(time.perf_counter() - start, 3)

        if stage_name in ("ffmpeg", "extraction", "audio_extraction"):
            self.ffmpeg_extraction_time = elapsed
        elif stage_name in ("demucs", "separation", "isolation"):
            self.demucs_separation_time = elapsed
        elif stage_name in ("whisper", "transcription"):
            self.whisper_transcription_time = elapsed

        return elapsed

    def update_audio_info(self, file_path: Path) -> None:
        """Updates file size and duration when file path changes or is converted."""
        self.file_path = Path(file_path)
        if self.file_path.exists():
            self.file_size_bytes = self.file_path.stat().st_size
            if self.audio_duration_seconds is None:
                self.audio_duration_seconds = get_audio_duration(self.file_path)

    def to_dict(self) -> Dict[str, Any]:
        """Returns the benchmark metric record."""
        total_time = 0.0
        for val in (self.ffmpeg_extraction_time, self.demucs_separation_time, self.whisper_transcription_time):
            if val is not None:
                total_time += val

        file_size_mb = round(self.file_size_bytes / (1024 * 1024), 2)
        realtime_factor = None
        if self.audio_duration_seconds and self.audio_duration_seconds > 0 and total_time > 0:
            # How many times faster/slower than real-time playback
            realtime_factor = round(self.audio_duration_seconds / total_time, 2)

        return {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "filename": self.filename,
            "file_size_bytes": self.file_size_bytes,
            "file_size_mb": file_size_mb,
            "audio_duration_seconds": self.audio_duration_seconds,
            "metrics": {
                "ffmpeg_extraction_seconds": self.ffmpeg_extraction_time,
                "demucs_separation_seconds": self.demucs_separation_time,
                "whisper_transcription_seconds": self.whisper_transcription_time,
                "total_processing_seconds": round(total_time, 3),
                "speed_vs_realtime": realtime_factor
            }
        }

    def save(self) -> Dict[str, Any]:
        """Appends the benchmark entry to backend/data/performance_log.json."""
        record = self.to_dict()
        return append_benchmark_log(record)


def log_execution_metrics(
    filename: str,
    file_size_bytes: int,
    audio_duration_seconds: Optional[float] = None,
    ffmpeg_time: Optional[float] = None,
    demucs_time: Optional[float] = None,
    whisper_time: Optional[float] = None,
    additional_notes: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    """
    Direct functional logger that creates and appends an execution metric entry.

    Args:
        filename: Name of the uploaded track.
        file_size_bytes: Size of the track on disk in bytes.
        audio_duration_seconds: Length of audio playback in seconds.
        ffmpeg_time: Seconds elapsed for FFmpeg audio extraction.
        demucs_time: Seconds elapsed for Demucs stem isolation.
        whisper_time: Seconds elapsed for Whisper transcription.
        additional_notes: Optional arbitrary metadata for capstone reports.

    Returns:
        Dict[str, Any]: The written metric entry.
    """
    total_time = sum(t for t in (ffmpeg_time, demucs_time, whisper_time) if t is not None)
    file_size_mb = round(file_size_bytes / (1024 * 1024), 2)

    speed_ratio = None
    if audio_duration_seconds and audio_duration_seconds > 0 and total_time > 0:
        speed_ratio = round(audio_duration_seconds / total_time, 2)

    entry = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "filename": filename,
        "file_size_bytes": file_size_bytes,
        "file_size_mb": file_size_mb,
        "audio_duration_seconds": audio_duration_seconds,
        "metrics": {
            "ffmpeg_extraction_seconds": round(ffmpeg_time, 3) if ffmpeg_time is not None else None,
            "demucs_separation_seconds": round(demucs_time, 3) if demucs_time is not None else None,
            "whisper_transcription_seconds": round(whisper_time, 3) if whisper_time is not None else None,
            "total_processing_seconds": round(total_time, 3),
            "speed_vs_realtime": speed_ratio
        }
    }

    if additional_notes:
        entry["notes"] = additional_notes

    return append_benchmark_log(entry)


def append_benchmark_log(entry: Dict[str, Any]) -> Dict[str, Any]:
    """Reads backend/data/performance_log.json, appends the entry, and writes back."""
    data = []
    if LOG_FILE.exists():
        try:
            with open(LOG_FILE, "r", encoding="utf-8") as f:
                content = f.read().strip()
                if content:
                    loaded = json.loads(content)
                    if isinstance(loaded, list):
                        data = loaded
                    elif isinstance(loaded, dict) and "benchmarks" in loaded:
                        data = loaded["benchmarks"]
        except Exception:
            data = []

    data.append(entry)

    with open(LOG_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)

    return entry


def get_performance_logs() -> list:
    """Reads all recorded performance logs."""
    if not LOG_FILE.exists():
        return []
    try:
        with open(LOG_FILE, "r", encoding="utf-8") as f:
            content = f.read().strip()
            if not content:
                return []
            return json.loads(content)
    except Exception:
        return []


if __name__ == "__main__":
    # Self-test logging function
    print("Testing benchmark performance logger...")
    res = log_execution_metrics(
        filename="bohemian_rhapsody_test.mp3",
        file_size_bytes=4 * 1024 * 1024,
        audio_duration_seconds=180.0,
        ffmpeg_time=0.42,
        demucs_time=4.15,
        whisper_time=2.30
    )
    print(f"Logged entry successfully: {json.dumps(res, indent=2)}")
    print(f"Total entries in {LOG_FILE}: {len(get_performance_logs())}")

