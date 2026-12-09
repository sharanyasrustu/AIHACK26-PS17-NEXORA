"""Multilingual voice transcription and speech synthesis endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from backend.app.core.deps import get_current_user_optional
from backend.app.database import get_db
from backend.app.models.user import User
from backend.app.schemas.chat import (
    VoiceSynthesizeRequest,
    VoiceSynthesizeResponse,
    VoiceTranscribeResponse,
)
from backend.app.services.chat.voice_service import build_tts_metadata, get_stt_service

router = APIRouter(prefix="/api/voice", tags=["Voice Assistant"])


@router.post("/transcribe", response_model=VoiceTranscribeResponse)
async def transcribe_audio(
    audio: UploadFile | None = File(default=None),
    client_transcript: str | None = Form(default=None),
    current_user: User | None = Depends(get_current_user_optional),
    db: Session = Depends(get_db),
) -> VoiceTranscribeResponse:
    """Transcribe English, Telugu, or Telugu-English audio using faster-whisper (CPU int8)."""
    audio_bytes = await audio.read() if audio is not None else b""
    filename = audio.filename if audio and audio.filename else "recording.webm"
    try:
        return get_stt_service().transcribe_bytes(
            db,
            audio_bytes=audio_bytes,
            filename=filename,
            user=current_user,
            client_transcript=client_transcript,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post("/synthesize", response_model=VoiceSynthesizeResponse)
def synthesize_speech(payload: VoiceSynthesizeRequest) -> VoiceSynthesizeResponse:
    """Provide language-aware TTS metadata for browser SpeechSynthesis playback."""
    return build_tts_metadata(payload.text, payload.language)


@router.get("/languages")
def supported_voice_languages() -> dict[str, object]:
    """List supported speech-to-text and voice interaction languages."""
    stt = get_stt_service()
    return {
        "stt_backend": stt.backend_name,
        "languages": [
            {"code": "en", "bcp47": "en-IN", "label": "English (India)"},
            {"code": "te", "bcp47": "te-IN", "label": "Telugu (తెలుగు)"},
            {"code": "te-en", "bcp47": "en-IN", "label": "Telugu-English Code-Mixed / Tanglish"},
        ],
    }

