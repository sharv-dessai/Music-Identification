import re
from pathlib import Path
from typing import List, Dict, Any, Optional, Callable
from fastapi import APIRouter, HTTPException, Request, Response

router = APIRouter(tags=["export"])

# Fallback store reference
_jobs_store: Dict[str, Dict[str, Any]] = {}


def set_jobs_store(jobs: Dict[str, Dict[str, Any]]) -> None:
    """
    Sets the reference to the in-memory jobs dictionary.
    """
    global _jobs_store
    _jobs_store = jobs


def _get_job(request: Request, job_id: str) -> Optional[Dict[str, Any]]:
    """
    Retrieves job data from request.app.state.jobs or the fallback jobs store.
    """
    app_jobs = getattr(request.app.state, "jobs", None)
    if isinstance(app_jobs, dict) and job_id in app_jobs:
        return app_jobs[job_id]
    return _jobs_store.get(job_id)


def group_timestamps_into_lines(
    timestamps: List[Dict[str, Any]],
    pause_threshold: float = 0.75,
    max_words_per_line: int = 8
) -> List[Dict[str, Any]]:
    """
    Groups word-level timestamps into natural lyric lines/sentences based on
    speech pauses, sentence punctuation, and word count.

    Returns:
        List[Dict[str, Any]]: Each item contains:
            - 'text': str (line of lyrics)
            - 'start': float (start time in seconds)
            - 'end': float (end time in seconds)
            - 'words': List[Dict] (original word timestamps)
    """
    if not timestamps:
        return []

    lines: List[Dict[str, Any]] = []
    current_words: List[Dict[str, Any]] = []

    for i, current_word in enumerate(timestamps):
        current_words.append(current_word)
        is_last = i == len(timestamps) - 1

        if is_last:
            lines.append({
                "text": " ".join(w["word"] for w in current_words),
                "start": float(current_words[0]["start"]),
                "end": float(current_words[-1]["end"]),
                "words": current_words
            })
            break

        next_word = timestamps[i + 1]
        pause = float(next_word["start"]) - float(current_word["end"])
        word_text = current_word.get("word", "")
        ends_with_punctuation = bool(re.search(r"[.?!,]$", word_text))
        is_line_long = len(current_words) >= max_words_per_line

        if pause >= pause_threshold or ends_with_punctuation or (is_line_long and pause > 0.25):
            lines.append({
                "text": " ".join(w["word"] for w in current_words),
                "start": float(current_words[0]["start"]),
                "end": float(current_words[-1]["end"]),
                "words": current_words
            })
            current_words = []

    return lines


def format_lrc_timestamp(seconds: float) -> str:
    """
    Formats seconds into standard LRC timestamp format: [mm:ss.xx]
    Example: 74.35 -> [01:14.35]
    """
    total_seconds = max(0.0, float(seconds))
    minutes = int(total_seconds // 60)
    secs = total_seconds % 60
    return f"[{minutes:02d}:{secs:05.2f}]"


def generate_lrc(
    timestamps: List[Dict[str, Any]],
    track_title: Optional[str] = None,
    artist: Optional[str] = None
) -> str:
    """
    Generates standard .lrc lyrics file format from timestamps.
    """
    header_lines = ["[re:Music Identification & Karaoke System]"]
    if track_title:
        header_lines.append(f"[ti:{track_title}]")
    if artist:
        header_lines.append(f"[ar:{artist}]")

    lines = group_timestamps_into_lines(timestamps)
    body_lines = []

    for line in lines:
        timestamp_prefix = format_lrc_timestamp(line["start"])
        body_lines.append(f"{timestamp_prefix} {line['text']}")

    return "\n".join(header_lines + body_lines) + "\n"


def format_srt_time(seconds: float) -> str:
    """
    Formats seconds into standard SRT timestamp format: HH:MM:SS,mmm
    Example: 74.356 -> 00:01:14,356
    """
    total_seconds = max(0.0, float(seconds))
    millis = int(round((total_seconds % 1) * 1000))
    if millis >= 1000:
        total_seconds += 1
        millis = 0

    int_sec = int(total_seconds)
    secs = int_sec % 60
    total_mins = int_sec // 60
    mins = total_mins % 60
    hours = total_mins // 60

    return f"{hours:02d}:{mins:02d}:{secs:02d},{millis:03d}"


def generate_srt(timestamps: List[Dict[str, Any]]) -> str:
    """
    Generates standard SubRip (.srt) subtitle file format from timestamps.
    """
    lines = group_timestamps_into_lines(timestamps)
    srt_blocks = []

    for index, line in enumerate(lines, start=1):
        start_srt = format_srt_time(line["start"])
        end_srt = format_srt_time(line["end"])
        if line["end"] <= line["start"]:
            end_srt = format_srt_time(line["start"] + 1.0)

        block = f"{index}\n{start_srt} --> {end_srt}\n{line['text']}\n"
        srt_blocks.append(block)

    return "\n".join(srt_blocks) + "\n"


@router.get("/api/export/lrc/{job_id}")
def export_lrc_endpoint(request: Request, job_id: str):
    """
    Generates and downloads a synchronized .lrc lyrics file for the specified job.
    """
    job = _get_job(request, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")

    result = job.get("result")
    if not result or not isinstance(result, dict) or "timestamps" not in result:
        raise HTTPException(
            status_code=400,
            detail="Job has not completed or contains no timestamps to export."
        )

    timestamps = result.get("timestamps", [])
    raw_filename = job.get("filename", "lyrics")
    clean_stem = Path(raw_filename).stem or "lyrics"

    lrc_content = generate_lrc(timestamps, track_title=clean_stem)

    return Response(
        content=lrc_content,
        media_type="text/plain; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{clean_stem}.lrc"'
        }
    )


@router.get("/api/export/srt/{job_id}")
def export_srt_endpoint(request: Request, job_id: str):
    """
    Generates and downloads an SRT subtitle file for the specified job.
    """
    job = _get_job(request, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")

    result = job.get("result")
    if not result or not isinstance(result, dict) or "timestamps" not in result:
        raise HTTPException(
            status_code=400,
            detail="Job has not completed or contains no timestamps to export."
        )

    timestamps = result.get("timestamps", [])
    raw_filename = job.get("filename", "subtitles")
    clean_stem = Path(raw_filename).stem or "subtitles"

    srt_content = generate_srt(timestamps)

    return Response(
        content=srt_content,
        media_type="application/x-subrip; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{clean_stem}.srt"'
        }
    )
