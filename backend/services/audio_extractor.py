import os
import sys
import uuid
import shutil
import mimetypes
import asyncio
from pathlib import Path
from typing import Optional, Union
import ffmpeg

BACKEND_DIR = Path(__file__).resolve().parent.parent
DEFAULT_UPLOAD_DIR = BACKEND_DIR / "data" / "uploads"


def get_ffmpeg_binary() -> str:
    """
    Locates the ffmpeg executable on PATH, in the virtual environment's Scripts,
    or bundled with imageio_ffmpeg.
    """
    system_ffmpeg = shutil.which("ffmpeg")
    if system_ffmpeg:
        return system_ffmpeg

    venv_ffmpeg = Path(sys.executable).parent / ("ffmpeg.exe" if sys.platform == "win32" else "ffmpeg")
    if venv_ffmpeg.exists():
        return str(venv_ffmpeg)

    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        pass

    return "ffmpeg"


def is_video_mime(file_path: Union[str, Path], content_type: Optional[str] = None) -> bool:
    """
    Determines if the given file or content_type represents a video format.
    """
    if content_type and content_type.lower().startswith("video/"):
        return True

    guessed_type, _ = mimetypes.guess_type(str(file_path))
    if guessed_type and guessed_type.lower().startswith("video/"):
        return True

    video_extensions = {".mp4", ".mkv", ".webm", ".avi", ".mov", ".flv", ".wmv", ".m4v"}
    return Path(file_path).suffix.lower() in video_extensions


def extract_audio_from_video(
    video_path: Union[str, Path],
    output_path: Union[str, Path],
    sample_rate: int = 16000,
    channels: int = 1
) -> str:
    """
    Uses ffmpeg-python to extract audio from a video and save it as a mono MP3.

    Args:
        video_path: Source video file path.
        output_path: Target .mp3 file path.
        sample_rate: Target audio sample rate in Hz (default: 16000).
        channels: Number of audio channels (1 for mono, default: 1).

    Returns:
        str: Path to the extracted audio file.
    """
    video_path = Path(video_path).resolve()
    output_path = Path(output_path).resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)

    ffmpeg_bin = get_ffmpeg_binary()

    try:
        (
            ffmpeg
            .input(str(video_path))
            .output(
                str(output_path),
                ar=sample_rate,
                ac=channels,
                acodec="libmp3lame"
            )
            .overwrite_output()
            .run(cmd=ffmpeg_bin, quiet=True)
        )
    except ffmpeg.Error as exc:
        stderr = exc.stderr.decode("utf-8", errors="ignore") if exc.stderr else str(exc)
        raise RuntimeError(f"FFmpeg audio extraction failed: {stderr}") from exc

    return str(output_path)


def process_audio_extraction(
    input_file_path: Union[str, Path],
    original_filename: Optional[str] = None,
    content_type: Optional[str] = None,
    output_dir: Optional[Union[str, Path]] = None
) -> str:
    """
    Inspects the mime type of an uploaded file.
    - If video: extracts audio as a 16kHz mono .mp3 in backend/data/uploads/.
    - If audio: saves/keeps the audio file directly in backend/data/uploads/.

    Args:
        input_file_path: Path to the input file.
        original_filename: Optional original upload filename for accurate extension detection.
        content_type: Optional MIME type from HTTP header.
        output_dir: Destination directory (defaults to backend/data/uploads/).

    Returns:
        str: Absolute path to the ready-to-process audio file.
    """
    input_path = Path(input_file_path).resolve()
    if not input_path.is_file():
        raise FileNotFoundError(f"Input file not found: {input_path}")

    if output_dir is None:
        output_dir = DEFAULT_UPLOAD_DIR
    else:
        output_dir = Path(output_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    eval_name = original_filename if original_filename else input_path.name

    if is_video_mime(eval_name, content_type=content_type):
        stem = Path(eval_name).stem
        unique_id = uuid.uuid4().hex[:8]
        extracted_mp3_path = output_dir / f"{stem}_{unique_id}_16k_mono.mp3"

        # Extract audio using ffmpeg-python
        extract_audio_from_video(
            video_path=input_path,
            output_path=extracted_mp3_path,
            sample_rate=16000,
            channels=1
        )

        # Remove the intermediate video file if it's located in the upload directory
        if input_path.parent == output_dir and input_path != extracted_mp3_path:
            try:
                os.remove(input_path)
            except OSError:
                pass

        return str(extracted_mp3_path)
    else:
        # File is already an audio file
        if input_path.parent == output_dir:
            return str(input_path)
        else:
            destination = output_dir / Path(eval_name).name
            shutil.copy2(input_path, destination)
            return str(destination)


async def async_process_audio_extraction(
    input_file_path: Union[str, Path],
    original_filename: Optional[str] = None,
    content_type: Optional[str] = None,
    output_dir: Optional[Union[str, Path]] = None
) -> str:
    """
    Asynchronously executes process_audio_extraction in a background thread
    so video transcoding does not block the asyncio event loop.
    """
    return await asyncio.to_thread(
        process_audio_extraction,
        input_file_path,
        original_filename,
        content_type,
        output_dir
    )

