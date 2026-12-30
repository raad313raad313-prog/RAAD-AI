# Images, video, audio (Phase 7)

Set `VISION_MODELS` to model IDs registered in the admin panel that accept images. Audio uses the existing `VOICE_*` settings. Video needs ffmpeg.

`POST /api/media/ask` (multipart): `files` (up to 4 images of 5 MB, or one video/audio of 25 MB), `question`, optional `model`, `chat_id`. Page: `/media`.

Video is analysed from 6 still frames plus a transcript of the first 5 minutes of sound. Files are not stored, so follow-ups see the earlier text, not the earlier file.
