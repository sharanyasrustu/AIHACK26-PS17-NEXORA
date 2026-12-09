"""Multilingual speech-to-text (faster-whisper int8 CPU) and TTS guidance service."""

from __future__ import annotations

import logging
import os
import tempfile
import wave
from pathlib import Path
from threading import Lock

import numpy as np
from sqlalchemy.orm import Session

from backend.app.models.chat import VoiceInteraction
from backend.app.models.user import User
from backend.app.schemas.chat import VoiceSynthesizeResponse, VoiceTranscribeResponse
from backend.app.services.language_service import analyze_language, build_single_language_tts_segments

logger = logging.getLogger(__name__)

ALLOWED_AUDIO_EXTENSIONS = {".wav", ".webm", ".ogg", ".mp3", ".m4a", ".flac"}
MAX_AUDIO_BYTES = 10 * 1024 * 1024  # 10 MB (~2-3 minutes of compressed audio)


def _decode_audio_to_16k_mono(path: Path) -> np.ndarray:
    """Decode audio file to 16 kHz mono float32 PCM without hitting PyAV 19 metadata_errors."""
    try:
        import av

        resampler = av.AudioResampler(format="fltp", layout="mono", rate=16000)
        chunks: list[np.ndarray] = []
        with av.open(str(path)) as container:
            audio_streams = [s for s in container.streams if s.type == "audio"]
            if not audio_streams:
                raise ValueError("No audio stream found in uploaded recording.")
            for frame in container.decode(audio_streams[0]):
                for out_frame in resampler.resample(frame):
                    chunks.append(out_frame.to_ndarray().reshape(-1))
            for out_frame in resampler.resample(None):
                chunks.append(out_frame.to_ndarray().reshape(-1))
        if not chunks:
            return np.zeros(0, dtype=np.float32)
        return np.concatenate(chunks).astype(np.float32)
    except Exception:
        if path.suffix.lower() == ".wav":
            with wave.open(str(path), "rb") as wf:
                raw = wf.readframes(wf.getnframes())
                channels = wf.getnchannels()
                samples = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
                if channels > 1:
                    samples = samples.reshape(-1, channels).mean(axis=1)
                return samples
        raise


class WhisperSTTService:
    """CPU int8 multilingual Whisper transcription with safe temporary audio handling."""

    def __init__(self, model_size: str | None = None) -> None:
        self.model_size = model_size or os.getenv("WHISPER_MODEL_SIZE", "tiny")
        self._model = None
        self._load_attempted = False
        self._lock = Lock()
        self.backend_name = "unavailable"

    def _ensure_model(self) -> None:
        if self._load_attempted:
            return
        with self._lock:
            if self._load_attempted:
                return
            self._load_attempted = True
            if os.getenv("VYORA_OFFLINE_STT") == "1":
                self._model = None
                self.backend_name = "browser-speech-fallback"
                return
            try:
                from faster_whisper import WhisperModel

                try:
                    self._model = WhisperModel(
                        self.model_size,
                        device="cpu",
                        compute_type="int8",
                        local_files_only=True,
                    )
                except Exception:
                    self._model = WhisperModel(
                        self.model_size,
                        device="cpu",
                        compute_type="int8",
                    )
                self.backend_name = f"faster-whisper/{self.model_size}-int8-cpu"
                logger.info("Loaded Whisper STT model: %s", self.backend_name)
            except Exception as exc:  # pragma: no cover
                logger.warning("faster-whisper unavailable (%s); using fallback mode.", type(exc).__name__)
                self._model = None
                self.backend_name = "browser-speech-fallback"

    def transcribe_bytes(
        self,
        db: Session,
        *,
        audio_bytes: bytes,
        filename: str,
        user: User | None = None,
        client_transcript: str | None = None,
    ) -> VoiceTranscribeResponse:
        """Transcribe uploaded audio bytes without storing raw audio permanently."""
        suffix = Path(filename or "recording.webm").suffix.lower() or ".webm"
        if suffix not in ALLOWED_AUDIO_EXTENSIONS:
            raise ValueError(
                f"Unsupported audio format '{suffix}'. Allowed: {', '.join(sorted(ALLOWED_AUDIO_EXTENSIONS))}"
            )
        if not audio_bytes and not client_transcript:
            raise ValueError("Empty audio payload received.")
        if len(audio_bytes) > MAX_AUDIO_BYTES:
            raise ValueError("Audio recording exceeds 10 MB limit.")

        transcript_text = (client_transcript or "").strip()
        warning: str | None = None
        status = "SUCCESS"

        if audio_bytes and not transcript_text:
            self._ensure_model()
            if self._model is not None:
                tmp_path: Path | None = None
                try:
                    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
                        tmp.write(audio_bytes)
                        tmp_path = Path(tmp.name)
                    audio_pcm = _decode_audio_to_16k_mono(tmp_path)
                    segments, _ = self._model.transcribe(
                        audio_pcm,
                        beam_size=1,
                        vad_filter=True,
                    )
                    transcript_text = " ".join(seg.text.strip() for seg in segments).strip()
                    if not transcript_text:
                        status = "LOW_CONFIDENCE"
                        warning = "No clear speech detected in the recording. Please edit or type your message."
                except Exception as exc:
                    logger.warning("Audio transcription error: %s", exc)
                    status = "FAILED"
                    warning = "Audio could not be decoded on the server; please edit or type your message."
                finally:
                    if tmp_path and tmp_path.exists():
                        tmp_path.unlink(missing_ok=True)
            else:
                status = "FALLBACK"
                warning = (
                    "Server Whisper weights are not cached offline; using browser speech/text fallback."
                )

        lang_info = analyze_language(transcript_text or "")
        interaction = VoiceInteraction(
            user_id=user.id if user else None,
            transcription=transcript_text,
            detected_language=lang_info.detected_language if transcript_text else "unknown",
            processing_status=status,
        )
        db.add(interaction)
        db.commit()
        db.refresh(interaction)

        return VoiceTranscribeResponse(
            interaction_id=interaction.id,
            transcription=transcript_text,
            normalized_text=lang_info.normalized_text if transcript_text else "",
            detected_language=lang_info.detected_language if transcript_text else "unclear",
            response_language=lang_info.response_language if transcript_text else "en",
            language_confidence=lang_info.confidence if transcript_text else 0.0,
            needs_clarification=lang_info.needs_clarification if transcript_text else True,
            is_code_mixed=lang_info.is_code_mixed,
            stt_backend=self.backend_name,
            processing_status=status,
            warning=warning,
        )


def build_tts_metadata(text: str, language: str = "en") -> VoiceSynthesizeResponse:
    """Return strict single-language TTS metadata (Telugu for te/te-en/te-translit, English for en)."""
    target_lang = "te" if language in ("te", "te-en", "te-translit") else "en"
    segments = build_single_language_tts_segments(text, target_lang)
    bcp47 = "te-IN" if target_lang == "te" else "en-IN"
    note = (
        "Using Telugu voice (te-IN) when available, with clean text fallback if unavailable on this device."
        if target_lang == "te"
        else "Using English voice (en-IN) with text fallback."
    )
    return VoiceSynthesizeResponse(
        text=text,
        language=target_lang,
        bcp47_lang=bcp47,
        tts_segments=segments,
        use_browser_speech_synthesis=True,
        fallback_note=note,
    )


_stt_service: WhisperSTTService | None = None


def get_stt_service() -> WhisperSTTService:
    global _stt_service
    if _stt_service is None:
        _stt_service = WhisperSTTService()
    return _stt_service
