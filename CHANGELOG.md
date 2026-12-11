# Changelog

## 2026-12-11

- Rewrote `post-walk` as a tool-agnostic workflow: transcribe with Gemini's `gemini-3.5-transcribe`, clean the transcript, then sort it into agent tasks, a desk list of decisions, and notes. Removed the fal.ai Wizper helper.

## 2026-08-03

- Added the `transcribe-youtube` skill for cache-first YouTube transcription through usetranscribe.io.
