"""
Automated Pytest Suite for Video-to-Audio Extraction Service
Tests standard audio/video MIME types, extension resolution, and ffmpeg extraction.
"""
import sys
import tempfile
from pathlib import Path
import pytest

# Ensure backend root is on sys.path
BACKEND_DIR = Path(__file__).resolve().parent.parent
ROOT_DIR = BACKEND_DIR.parent
for p in (str(BACKEND_DIR), str(ROOT_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from services.audio_extractor import (
    is_video_mime,
    extract_audio_from_video,
    process_audio_extraction,
    get_ffmpeg_binary
)


class TestIsVideoMime:
    """Tests MIME type and file extension detection for audio vs video."""

    @pytest.mark.parametrize("mime", [
        "video/mp4",
        "video/webm",
        "video/x-matroska",
        "video/quicktime",
        "video/x-msvideo",
        "VIDEO/MP4"
    ])
    def test_video_mime_header_detected(self, mime):
        assert is_video_mime("sample.file", content_type=mime) is True

    @pytest.mark.parametrize("mime", [
        "audio/mpeg",
        "audio/wav",
        "audio/x-wav",
        "audio/flac",
        "audio/aac",
        "audio/ogg"
    ])
    def test_audio_mime_header_detected(self, mime):
        assert is_video_mime("sample.file", content_type=mime) is False

    @pytest.mark.parametrize("filename", [
        "movie.mp4",
        "clip.mkv",
        "animation.webm",
        "video.avi",
        "stream.mov",
        "record.m4v",
        "VIDEO.MP4"
    ])
    def test_video_filename_extension_fallback(self, filename):
        assert is_video_mime(filename, content_type=None) is True

    @pytest.mark.parametrize("filename", [
        "song.mp3",
        "recording.wav",
        "lossless.flac",
        "track.ogg",
        "audio.m4a"
    ])
    def test_audio_filename_extension_fallback(self, filename):
        assert is_video_mime(filename, content_type=None) is False


class TestVideoAudioConversion:
    """Tests FFmpeg audio extraction from sample video files."""

    def test_ffmpeg_binary_availability(self):
        binary = get_ffmpeg_binary()
        assert binary is not None
        assert len(binary) > 0

    def test_video_to_mono_audio_extraction(self, tmp_path):
        sample_video = BACKEND_DIR / "data" / "dummy.mp4"
        if not sample_video.exists():
            pytest.skip("backend/data/dummy.mp4 not found for video conversion test.")

        out_audio = tmp_path / "extracted.mp3"
        result_path = extract_audio_from_video(
            video_path=sample_video,
            output_path=out_audio,
            sample_rate=16000,
            channels=1
        )

        assert Path(result_path).exists()
        assert Path(result_path).stat().st_size > 0
        assert Path(result_path).suffix.lower() == ".mp3"

    def test_process_audio_extraction_with_video(self, tmp_path):
        sample_video = BACKEND_DIR / "data" / "dummy.mp4"
        if not sample_video.exists():
            pytest.skip("backend/data/dummy.mp4 not found for process_audio_extraction test.")

        out_dir = tmp_path / "uploads"
        processed_path = process_audio_extraction(
            input_file_path=sample_video,
            original_filename="performance_clip.mp4",
            content_type="video/mp4",
            output_dir=out_dir
        )

        assert Path(processed_path).exists()
        assert Path(processed_path).suffix.lower() == ".mp3"
        assert "_16k_mono.mp3" in Path(processed_path).name

    def test_process_audio_extraction_with_native_audio(self, tmp_path):
        sample_audio = BACKEND_DIR / "data" / "dummy.mp3"
        if not sample_audio.exists():
            pytest.skip("backend/data/dummy.mp3 not found for native audio test.")

        out_dir = tmp_path / "uploads"
        processed_path = process_audio_extraction(
            input_file_path=sample_audio,
            original_filename="vocal_track.mp3",
            content_type="audio/mpeg",
            output_dir=out_dir
        )

        assert Path(processed_path).exists()
        assert Path(processed_path).name == "vocal_track.mp3"

