"""
LRCLIB Synchronized Lyrics Fetcher
Queries the free LRCLIB API (https://lrclib.net/api/search) using sanitized
'Artist - Track Name' queries. Strips YouTube noise (e.g. 'Official Video', 'VEVO',
'ft.', 'feat', bracketed tags, and file extensions). If timestamped lyrics exist,
returns them to skip Demucs/Whisper pipelines and save compute.
"""

import re
import os
import asyncio
from pathlib import Path
from typing import Optional, List, Dict, Any, Union
import requests

LRCLIB_SEARCH_URL = "https://lrclib.net/api/search"
LRCLIB_GET_URL = "https://lrclib.net/api/get"
USER_AGENT = "KaraokeMusicSystem/2.0 (https://github.com/)"

# Known audio and video extensions to strip
COMMON_EXTENSIONS = (
    ".mp3", ".wav", ".mp4", ".mkv", ".webm", ".flac",
    ".ogg", ".m4a", ".aac", ".avi", ".mov", ".wmv"
)

# Regex pattern for YouTube/VEVO/metadata noise keywords
NOISE_PATTERNS = [
    r"\b(official\s+video|official\s+music\s+video|official\s+audio|official\s+lyric\s+video|official\s+lyrics\s+video)\b",
    r"\b(music\s+video|lyric\s+video|lyrics\s+video|visualizer|audio|full\s+song|video)\b",
    r"\b(vevo|vevo\s+lyrics|hd|hq|4k|1080p|720p|remastered|remaster|live|performance|acoustic)\b",
    r"\b(feat\.?|ft\.?|featuring)\b.*$",  # strip secondary featured artists for broader LRCLIB matching
]


def sanitize_youtube_query(filename_or_title: str) -> str:
    """
    Sanitizes noisy YouTube/metadata filenames to extract clean 'Artist - Track Name' queries.

    Strips:
    - Audio/video file extensions (.mp3, .mp4, etc.)
    - Leading track index numbers (e.g., '01.', '01 -', '01_')
    - Bracketed/parenthetical text: [Official Video], (Lyrics), {HQ}, etc.
    - YouTube/VEVO channel suffixes: 'VEVO', 'Official Video', 'Music Video'
    - 'ft.', 'feat.', 'featuring' annotations
    - Normalizes punctuation, separators (underscores/hyphens), and duplicate spaces.

    Example inputs -> outputs:
    - "Queen - Bohemian Rhapsody (Official Video) [HQ].mp3" -> "Queen - Bohemian Rhapsody"
    - "Adele - Hello (Official Music Video) ft. Greg Kurstin.mp4" -> "Adele - Hello"
    - "01. Ed Sheeran - Shape of You [Official Lyric Video].wav" -> "Ed Sheeran - Shape of You"
    - "Coldplay_Yellow_VEVO.mp3" -> "Coldplay Yellow"
    """
    text = str(filename_or_title).strip()

    # 1. Strip file extension if present
    for ext in COMMON_EXTENSIONS:
        if text.lower().endswith(ext):
            text = text[:-len(ext)].strip()
            break

    # 2. Strip leading track order / numbering: e.g. "01 -", "01.", "1. ", "01_"
    text = re.sub(r"^\d+[\s\.\-_]+", "", text)

    # 3. Normalize separators: replace underscores and pluses with space BEFORE stripping noise
    text = re.sub(r"[_\+]+", " ", text)
    text = re.sub(r"\.{2,}", " ", text)

    # 4. Strip bracketed and parenthetical noise: (...), [...], {...}
    text = re.sub(r"[\(\[\{].*?[\)\]\}]", " ", text)

    # 5. Strip specific noise phrases (case-insensitive)
    for pattern in NOISE_PATTERNS:
        text = re.sub(pattern, " ", text, flags=re.IGNORECASE)

    # 6. Preserve standard "Artist - Track" hyphen separator while cleaning duplicate hyphens
    # E.g. "Artist -- Track" -> "Artist - Track"
    text = re.sub(r"\s*-\s*", " - ", text)
    text = re.sub(r"( - )+", " - ", text)

    # 7. Collapse all multiple spaces
    cleaned = " ".join(text.split()).strip()

    # 8. Strip trailing or leading dashes
    cleaned = cleaned.strip("- \t")

    return cleaned


def clean_query_from_filename(filename: str) -> str:
    """Alias for sanitize_youtube_query maintaining backward compatibility."""
    return sanitize_youtube_query(filename)


def parse_lrc_to_word_timestamps(lrc_text: str) -> List[Dict[str, Any]]:
    """
    Parses an LRC-formatted string (e.g. '[00:12.34] line of lyrics')
    into a list of word dictionaries: [{'word': str, 'start': float, 'end': float}].
    """
    if not lrc_text or not lrc_text.strip():
        return []

    lines_data: List[Dict[str, Any]] = []

    # Regex matches standard LRC timestamp: [mm:ss.xx] or [mm:ss]
    lrc_pattern = re.compile(r"\[(\d{1,2}):(\d{1,2}(?:\.\d{1,3})?)\](.*)")

    for raw_line in lrc_text.splitlines():
        match = lrc_pattern.match(raw_line.strip())
        if match:
            minutes = int(match.group(1))
            seconds = float(match.group(2))
            text = match.group(3).strip()

            # Skip metadata lines like [ar: ...], [ti: ...]
            if re.match(r"^[a-zA-Z]+:.*", text):
                continue

            if text:
                start_time = round(minutes * 60 + seconds, 2)
                lines_data.append({"start": start_time, "text": text})

    if not lines_data:
        return []

    word_timestamps: List[Dict[str, Any]] = []

    for i, line_item in enumerate(lines_data):
        line_start = line_item["start"]
        # Estimate end of line based on next line's start, or fallback to +3.5s
        if i + 1 < len(lines_data):
            next_start = lines_data[i + 1]["start"]
            # Ensure line duration is sensible (between 0.4s and 10s)
            line_end = max(line_start + 0.4, min(next_start, line_start + 10.0))
        else:
            line_end = line_start + 3.5

        words = line_item["text"].split()
        if not words:
            continue

        line_duration = line_end - line_start
        word_duration = line_duration / len(words)

        for w_idx, word in enumerate(words):
            w_start = round(line_start + w_idx * word_duration, 2)
            w_end = round(w_start + word_duration, 2)
            word_timestamps.append({
                "word": word,
                "start": w_start,
                "end": w_end
            })

    return word_timestamps


def parse_plain_lyrics_to_word_timestamps(
    plain_text: str,
    total_duration: float = 180.0
) -> List[Dict[str, Any]]:
    """
    Converts plain text lyrics into synchronized word timestamps evenly distributed
    across the track duration when an LRC timestamped file is unavailable.
    Filters out metadata bracket lines like [Chorus], [Verse 1], etc.
    """
    if not plain_text or not plain_text.strip():
        return []

    lines = [line.strip() for line in plain_text.splitlines() if line.strip()]
    # Remove bracketed metadata or chorus tags like [Chorus], [Verse 1], etc.
    lines = [l for l in lines if not (l.startswith('[') and l.endswith(']'))]
    if not lines:
        return []

    # Allocate intro lead and outro buffer based on total audio duration
    intro_lead = min(8.0, total_duration * 0.05) if total_duration > 30 else 1.0
    outro_buffer = min(6.0, total_duration * 0.04) if total_duration > 30 else 1.0
    singing_duration = max(10.0, total_duration - intro_lead - outro_buffer)
    line_duration = singing_duration / len(lines)

    word_timestamps: List[Dict[str, Any]] = []
    current_time = intro_lead

    for line in lines:
        words = line.split()
        if not words:
            continue
        words_duration = line_duration * 0.90
        word_time = words_duration / len(words)

        w_start = current_time
        for w in words:
            w_end = round(w_start + word_time, 2)
            word_timestamps.append({
                "word": w,
                "start": round(w_start, 2),
                "end": w_end
            })
            w_start = w_end
        current_time += line_duration

    return word_timestamps


def fetch_timestamped_lyrics(
    filename_or_path: str,
    metadata: Optional[Dict[str, Any]] = None,
    timeout: int = 8,
    audio_duration: Optional[float] = None
) -> Optional[List[Dict[str, Any]]]:
    """
    Queries the free LRCLIB API for synchronized or plain lyrics using
    sanitized Artist and Title queries.
    Returns:
        List[Dict[str, Any]]: Word-level timestamps if found.
        None: If the API returns a 404, empty results, or no lyrics exist.
    """
    headers = {"User-Agent": USER_AGENT}

    # 1. Attempt using metadata (track_name and artist_name) if available
    track_name = None
    artist_name = None
    if metadata:
        track_name = metadata.get("title") or metadata.get("track")
        artist_name = metadata.get("artist")

    if track_name and artist_name:
        try:
            resp = requests.get(
                LRCLIB_GET_URL,
                params={
                    "track_name": sanitize_youtube_query(track_name),
                    "artist_name": sanitize_youtube_query(artist_name)
                },
                headers=headers,
                timeout=timeout
            )
            if resp.status_code == 200:
                data = resp.json()
                synced_lyrics = data.get("syncedLyrics")
                if synced_lyrics:
                    parsed = parse_lrc_to_word_timestamps(synced_lyrics)
                    if parsed:
                        return parsed
                plain_lyrics = data.get("plainLyrics")
                if plain_lyrics:
                    eff_dur = float(audio_duration or data.get("duration") or 180.0)
                    parsed = parse_plain_lyrics_to_word_timestamps(plain_lyrics, eff_dur)
                    if parsed:
                        return parsed
        except Exception:
            pass

    # 2. Query search endpoint using sanitized YouTube query
    query = sanitize_youtube_query(filename_or_path)
    if not query:
        return None

    queries_to_try = [query]
    if " - " in query:
        # Also try searching just the track title part
        title_only = query.split(" - ", 1)[1].strip()
        if title_only and title_only not in queries_to_try:
            queries_to_try.append(title_only)

    for q in queries_to_try:
        try:
            resp = requests.get(
                LRCLIB_SEARCH_URL,
                params={"q": q},
                headers=headers,
                timeout=timeout
            )

            if resp.status_code != 200:
                continue

            results = resp.json()
            if not isinstance(results, list) or len(results) == 0:
                continue

            # Pass 1: Look for first result that has syncedLyrics
            for item in results:
                synced_lyrics = item.get("syncedLyrics")
                if synced_lyrics:
                    parsed = parse_lrc_to_word_timestamps(synced_lyrics)
                    if parsed:
                        return parsed

            # Pass 2: Fall back to plainLyrics if syncedLyrics is unavailable
            for item in results:
                plain_lyrics = item.get("plainLyrics")
                if plain_lyrics:
                    eff_dur = float(audio_duration or item.get("duration") or 180.0)
                    parsed = parse_plain_lyrics_to_word_timestamps(plain_lyrics, eff_dur)
                    if parsed:
                        return parsed

        except Exception:
            continue

    return None


async def async_fetch_timestamped_lyrics(
    filename_or_path: str,
    metadata: Optional[Dict[str, Any]] = None,
    timeout: int = 8,
    audio_duration: Optional[float] = None
) -> Optional[List[Dict[str, Any]]]:
    """
    Asynchronously queries LRCLIB in a worker thread to prevent blocking
    the asyncio event loop.
    """
    return await asyncio.to_thread(
        fetch_timestamped_lyrics,
        filename_or_path,
        metadata,
        timeout,
        audio_duration
    )


if __name__ == "__main__":
    test_queries = [
        "Queen - Bohemian Rhapsody (Official Video) [HQ].mp3",
        "01. Coldplay - Yellow (Official Music Video) [4K Remastered].wav",
        "Adele - Hello (Lyrics) ft. Greg Kurstin.mp4",
        "Eagles_Hotel California_VEVO.mp3"
    ]

    print("Testing string sanitizer on YouTube filenames:")
    for t in test_queries:
        print(f"  Raw   : {t}")
        print(f"  Clean : {sanitize_youtube_query(t)}\n")
