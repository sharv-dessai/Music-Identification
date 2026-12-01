import asyncio
import os
from pathlib import Path
from typing import Optional, Union, Dict, Callable
import torch
import demucs.api

# Cache the separator instance to avoid reloading weights repeatedly
_separator: Optional[demucs.api.Separator] = None


def get_demucs_separator(
    model_name: str = "htdemucs",
    device: Optional[str] = None,
    on_download_model: Optional[Callable[[], None]] = None
) -> demucs.api.Separator:
    """
    Initializes and returns a cached Demucs Separator instance.
    Calls on_download_model callback if model weights need to be downloaded/loaded.
    """
    global _separator
    if _separator is None:
        if on_download_model:
            on_download_model()
        if device is None:
            device = "cuda" if torch.cuda.is_available() else "cpu"
        _separator = demucs.api.Separator(
            model=model_name,
            device=device,
            shifts=0,       # 0 = no random shifts → 2-4x faster on CPU (slight quality tradeoff)
            split=True,
            overlap=0.1,    # reduce overlap from default 0.25 for faster chunk processing
            progress=False
        )
    return _separator


def _separate_stems_sync(
    audio_path: Union[str, Path],
    output_dir: Optional[Union[str, Path]] = None,
    model_name: str = "htdemucs",
    device: Optional[str] = None,
    on_stage_update: Optional[Callable[[str], None]] = None
) -> Dict[str, str]:
    """
    Synchronous worker that separates audio into vocals and instrumental (no_vocals) stems.
    Saves both as .wav files in output_dir (defaults to backend/data/stems/).
    """
    audio_path = Path(audio_path).resolve()
    if not audio_path.is_file():
        raise FileNotFoundError(f"Audio file not found: {audio_path}")

    if output_dir is None:
        backend_dir = Path(__file__).resolve().parent.parent
        output_dir = backend_dir / "data" / "stems"
    else:
        output_dir = Path(output_dir).resolve()

    output_dir.mkdir(parents=True, exist_ok=True)

    def notify_model_download():
        if on_stage_update:
            on_stage_update("Downloading AI Models...")

    separator = get_demucs_separator(
        model_name=model_name,
        device=device,
        on_download_model=notify_model_download
    )

    if on_stage_update:
        proc_type = "GPU" if torch.cuda.is_available() else "CPU"
        on_stage_update(f"Isolating Vocals ({proc_type} processing)...")

    # Separate audio file into stems (drums, bass, other, vocals)
    _, stems = separator.separate_audio_file(audio_path)

    if "vocals" not in stems:
        raise KeyError("Demucs did not produce a 'vocals' stem for this track.")

    # 1. Vocals stem
    vocals_tensor = stems["vocals"]
    vocals_filename = f"{audio_path.stem}_vocals.wav"
    vocals_file_path = output_dir / vocals_filename

    demucs.api.save_audio(
        wav=vocals_tensor,
        path=vocals_file_path,
        samplerate=separator.samplerate
    )

    # 2. Instrumental stem (sum of all non-vocal stems: drums + bass + other)
    non_vocal_stems = [tensor for name, tensor in stems.items() if name != "vocals"]
    if not non_vocal_stems:
        raise KeyError("Demucs did not produce instrumental stems for this track.")
    instrumental_tensor = sum(non_vocal_stems)
    instrumental_filename = f"{audio_path.stem}_no_vocals.wav"
    instrumental_file_path = output_dir / instrumental_filename

    demucs.api.save_audio(
        wav=instrumental_tensor,
        path=instrumental_file_path,
        samplerate=separator.samplerate
    )

    return {
        "vocals_path": str(vocals_file_path),
        "instrumental_path": str(instrumental_file_path),
        "vocals_filename": vocals_filename,
        "instrumental_filename": instrumental_filename,
    }


async def isolate_vocals(
    audio_path: Union[str, Path],
    output_dir: Optional[Union[str, Path]] = None,
    model_name: str = "htdemucs",
    device: Optional[str] = None,
    on_stage_update: Optional[Callable[[str], None]] = None
) -> Dict[str, str]:
    """
    Asynchronously separates vocals and instrumental stems from an audio file using Demucs.
    Runs processing in a separate thread to prevent blocking the asyncio event loop.
    Emits stage updates ('Downloading AI Models...', 'Isolating Vocals (CPU processing)...').
    """
    return await asyncio.to_thread(
        _separate_stems_sync,
        audio_path,
        output_dir,
        model_name,
        device,
        on_stage_update
    )


if __name__ == "__main__":
    async def main():
        sample_audio = Path(__file__).resolve().parent.parent / "data" / "dummy.mp3"
        print(f"Testing Demucs stem isolation on: {sample_audio}")
        try:
            result = await isolate_vocals(sample_audio)
            print("Successfully isolated stems:")
            print(f"  Vocals: {result['vocals_path']}")
            print(f"  Instrumental: {result['instrumental_path']}")
        except Exception as e:
            print(f"Error during stem isolation: {e}")

    asyncio.run(main())
