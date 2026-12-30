# Voice

Set `VOICE_ENABLED=true` and `VOICE_API_KEY`. The provider must offer OpenAI-compatible `/audio/transcriptions` and `/audio/speech`. Other variables: `VOICE_BASE_URL`, `VOICE_STT_MODEL`, `VOICE_TTS_MODEL`, `VOICE_NAME`, `VOICE_MAX_SESSION_SECONDS`, `VOICE_STT_COST_PER_MINUTE`, `VOICE_TTS_COST_PER_1K_CHARS`.

Needs HTTPS (or localhost), microphone permission and a WebSocket-capable proxy. The browser detects the end of speech after silence; this is turn-based, not a speech-to-speech realtime model. Recognition and spoken quality vary by language; Pashto and Dari are unverified. Audio is sent to the provider and not stored; transcripts are saved in your chat and deleted with it. The one-session limit is per web process.
