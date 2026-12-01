import os
import logging
import unicodedata
import re
from typing import List, Dict, Any
import av

# Ensure compatibility between faster-whisper and PyAV >= 14
_orig_av_open = av.open
def _compat_av_open(*args, **kwargs):
    kwargs.pop("metadata_errors", None)
    return _orig_av_open(*args, **kwargs)
av.open = _compat_av_open

from faster_whisper import WhisperModel

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Hinglish / Devanagari → Romanized transliteration
# ---------------------------------------------------------------------------
_DEVANAGARI_RANGE = range(0x0900, 0x097F + 1)

def _is_devanagari(text: str) -> bool:
    """Returns True if the text contains any Devanagari Unicode characters."""
    return any(ord(ch) in _DEVANAGARI_RANGE for ch in text)


def transliterate_to_hinglish(text: str) -> str:
    """
    Converts Devanagari Hindi script to Romanized Hinglish using
    indic-transliteration (ITRANS scheme -> Latin).

    Applies Unicode NFC normalization, explicit combining marks mapping,
    regex cleanup of remaining Devanagari characters, and clean word
    capitalization (e.g. 'Hooँ' -> 'Hoon', 'Rफ़tar' -> 'Raftar').

    Falls back to the original text if the library is unavailable or the
    text contains no Devanagari characters.
    """
    if not _is_devanagari(text):
        return text

    try:
        from indic_transliteration import sanscript

        # Pre-clean mixed Latin + Devanagari combinations (e.g. Rफ़tar -> Raftar)
        cleaned = re.sub(r'([A-Za-z])फ़', r'\1af', text)

        # 1. Normalize the text using unicodedata.normalize('NFC', text)
        normalized = unicodedata.normalize('NFC', cleaned)

        # 2. Map common Devanagari combining marks explicitly before transliteration:
        # replace Chandrabindu (\u0901) with n or empty space
        # replace Anusvara (\u0902) with n/m
        mapped = normalized.replace('\u0901', 'n').replace('\u0902', 'n')

        # 3. Transliterate using sanscript
        trans = sanscript.transliterate(mapped, sanscript.DEVANAGARI, sanscript.ITRANS)

        # 4. Strip out any remaining raw Devanagari combining symbols, dots, or unmapped characters
        cleaned_trans = re.sub(r'[\u0900-\u097F]', '', trans)
        cleaned_trans = re.sub(r'\.([Ddnrmh])', r'\1', cleaned_trans)

        # 5. Capitalize word beginnings cleanly so words like Hooँ become clean Hoon and Rफ़tar becomes Raftar
        def capitalize_word(match: re.Match) -> str:
            w = match.group(0)
            if w.lower() in ('hun', 'hoon'):
                return 'Hoon'
            w = re.sub(r'[oO][oO]n', 'oon', w)
            if len(w) > 4 and w.endswith('a') and not w.endswith(('aa', 'ya', 'ha', 'ka', 'ta', 'da', 'sa', 'la')):
                w = w[:-1]
            return w[0].upper() + w[1:].lower() if len(w) > 1 else w.upper()

        result = re.sub(r'[A-Za-z]+', capitalize_word, cleaned_trans)
        return result
    except ImportError:
        logger.warning(
            "indic-transliteration is not installed. "
            "pip install indic-transliteration to enable Hinglish support. "
            "Returning original Devanagari text."
        )
        return text
    except Exception as exc:
        logger.warning(f"Hinglish transliteration failed: {exc}")
        return text


# ---------------------------------------------------------------------------
# Line segmentation
# ---------------------------------------------------------------------------

# Silence gap (seconds) that triggers a new lyric line
LINE_BREAK_GAP_SECONDS: float = 0.6
MAX_WORDS_PER_LINE: int = 7


def segment_into_lines(
    word_timestamps: List[Dict[str, Any]],
    gap_threshold: float = LINE_BREAK_GAP_SECONDS,
    max_words: int = MAX_WORDS_PER_LINE,
) -> List[Dict[str, Any]]:
    """
    Groups a flat list of word-timestamp dicts into discrete lyric lines by
    inserting a line break whenever the silence gap between adjacent words
    exceeds `gap_threshold` seconds (> 0.6s) OR when a line reaches `max_words` (7 max).

    Each returned line is a dict with explicit:
      - line_id: int
      - start_time: float
      - end_time: float
      - text: str
      - words: List[Dict[str, Any]] (word-level timestamps for teleprompter highlighting)
    """
    if not word_timestamps:
        return []

    lines: List[Dict[str, Any]] = []
    current_words: List[Dict[str, Any]] = []

    for i, curr_word in enumerate(word_timestamps):
        current_words.append(curr_word)
        is_last = i == len(word_timestamps) - 1

        if is_last:
            lines.append({
                "line_id": len(lines) + 1,
                "start_time": float(current_words[0]["start"]),
                "end_time": float(current_words[-1]["end"]),
                "text": " ".join(w["word"] for w in current_words),
                "words": current_words,
            })
            break

        next_word = word_timestamps[i + 1]
        gap = float(next_word["start"]) - float(curr_word["end"])
        reached_max = len(current_words) >= max_words

        if gap > gap_threshold or reached_max:
            lines.append({
                "line_id": len(lines) + 1,
                "start_time": float(current_words[0]["start"]),
                "end_time": float(current_words[-1]["end"]),
                "text": " ".join(w["word"] for w in current_words),
                "words": current_words,
            })
            current_words = []

    return lines


# ---------------------------------------------------------------------------
# Model factory — cached singleton to avoid reloading weights on every call
# ---------------------------------------------------------------------------

_whisper_model: "WhisperModel | None" = None


def get_transcription_model(
    model_size: str = "small",
    device: str = "cpu",
    compute_type: str = "int8"
) -> "WhisperModel":
    """
    Returns a cached faster-whisper model instance.
    Reuses the same instance across calls to avoid reloading weights.
    """
    global _whisper_model
    if _whisper_model is None:
        _whisper_model = WhisperModel(model_size, device=device, compute_type=compute_type)
    return _whisper_model


# ---------------------------------------------------------------------------
# Core transcription
# ---------------------------------------------------------------------------

def transcribe_audio(file_path: str) -> List[Dict[str, Any]]:
    """
    Transcribes an audio file using faster-whisper with word-level timestamps.

    Key transcription flags used to prevent repetition loops:
    - ``condition_on_previous_text=False`` – disables context conditioning that
      causes Whisper to loop identical phrases on vocal pauses.
    - ``vad_filter=True``               – skips silent / non-speech regions via
      Silero VAD, preventing hallucinated repetitions over drum loops.
    - ``no_speech_threshold=0.6``       – segments below this no-speech
      probability are dropped before word extraction.

    Falls back gracefully if zero words are detected or on decoding warnings.

    Args:
        file_path (str): Path to the vocal-isolated audio file.

    Returns:
        List[Dict[str, Any]]: A flat list of ``{"word", "start", "end"}`` dicts,
        or an empty list if no speech/words are detected.
    """
    if not os.path.isfile(file_path):
        raise FileNotFoundError(f"Audio file not found at: {file_path}")

    try:
        # Load faster-whisper with 'small' model on CPU with int8 quantization
        model = get_transcription_model(model_size="small", device="cpu", compute_type="int8")

        # Transcribe with anti-repetition flags and robust VAD for musical tracks
        segments, _ = model.transcribe(
            file_path,
            word_timestamps=True,
            beam_size=1,                        # fastest decoding (greedy)
            condition_on_previous_text=False,   # prevents hallucination propagation across chunks
            repetition_penalty=1.2,             # penalizes repeated tokens to stop infinite loops
            no_repeat_ngram_size=3,             # prevents repeating 3-grams
            vad_filter=True,                    # skip silent regions
            no_speech_threshold=0.5,            # balanced speech threshold
            vad_parameters={
                "threshold": 0.25,              # sensitive to quiet/accented singing
                "min_silence_duration_ms": 1500,# don't cut off on short musical beats
                "speech_pad_ms": 400,           # pad 400ms around speech to avoid clipping edges
            },
            compression_ratio_threshold=2.4,    # drops repetitive gzip-dense hallucination segments
            log_prob_threshold=-1.0,
        )

        raw_word_timestamps: List[Dict[str, Any]] = []

        if segments is not None:
            for segment in segments:
                if segment and segment.words:
                    for word in segment.words:
                        cleaned_word = word.word.strip()
                        if cleaned_word:
                            raw_word_timestamps.append({
                                "word": cleaned_word,
                                "start": float(word.start),
                                "end": float(word.end),
                            })

        # Deduplicate extreme repeating token loops (> 3 consecutive identical words)
        # and filter out standalone hallucinated religious/mantra symbols
        deduped_words: List[Dict[str, Any]] = []
        consecutive_count = 1
        last_word_text = None

        for item in raw_word_timestamps:
            curr_text = item["word"].strip().lower()
            if curr_text == last_word_text:
                consecutive_count += 1
            else:
                consecutive_count = 1
                last_word_text = curr_text

            # Allow up to 3 repeats (e.g. "Boom Boom Boom"), suppress infinite loop runaway
            if consecutive_count <= 3:
                # Filter out standalone sacred/symbol hallucination loops (e.g. ॐ, ༀ)
                if item["word"] not in ("ॐ", "ༀ", "ཨོཾ", "🙏"):
                    deduped_words.append(item)

        return deduped_words

    except Exception as exc:
        # Graceful fallback: do not crash on silence, unusual encoding, or empty audio
        logger.warning(f"Whisper transcription returned no speech or caught error: {exc}")
        return []


def transcribe_audio_with_status(file_path: str) -> Dict[str, Any]:
    """
    Helper function that returns a clear structured JSON status dictionary.
    """
    timestamps = transcribe_audio(file_path)
    if timestamps:
        return {
            "status": "success",
            "speech_detected": True,
            "timestamps": timestamps,
            "message": f"Successfully transcribed {len(timestamps)} words."
        }
    else:
        return {
            "status": "no_speech_detected",
            "speech_detected": False,
            "timestamps": [],
            "message": "No spoken words were detected in the audio file."
        }


def _create_dummy_mp3(dummy_path: str) -> None:
    """
    Generates a silent 1-second dummy MP3 file if one does not already exist.
    """
    import av
    import numpy as np

    os.makedirs(os.path.dirname(dummy_path), exist_ok=True)

    sample_rate = 16000
    duration_seconds = 1.0
    samples = int(sample_rate * duration_seconds)
    audio_data = np.zeros((1, samples), dtype=np.int16)

    container = av.open(dummy_path, mode="w")
    stream = container.add_stream("mp3", rate=sample_rate)
    stream.bit_rate = 64000

    frame = av.AudioFrame.from_ndarray(audio_data, format="s16", layout="mono")
    frame.sample_rate = sample_rate

    for packet in stream.encode(frame):
        container.mux(packet)
    for packet in stream.encode():
        container.mux(packet)
    container.close()


if __name__ == "__main__":
    dummy_audio_file = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "data",
        "dummy.mp3"
    )

    if not os.path.exists(dummy_audio_file):
        print(f"Creating dummy MP3 at: {dummy_audio_file}")
        _create_dummy_mp3(dummy_audio_file)

    print(f"Testing transcribe_audio on: {dummy_audio_file}")
    results = transcribe_audio(dummy_audio_file)

    print("\n--- Transcription Timestamps ---")
    if results:
        for item in results:
            print(f"[{item['start']:.2f}s -> {item['end']:.2f}s]: {item['word']}")
    else:
        print("No speech detected (dummy file is silent). Transcription timestamps returned empty list: []")

