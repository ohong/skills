---
name: post-walk
description: Turn a walk or commute voice memo into a clean transcript, tasks the agent carries out, and a short list of things for the user to deal with at their desk. Use only when explicitly asked to process a walk memo.
---

# Post-Walk

A walk memo is a brain dump. The user talks to capture as much as possible in one go. Your job is to get every thought down, decide what should happen to each one, do the parts you can, and hand back only what needs the user.

This skill sets the workflow, not the tools. Pick whatever tools work best where you run: the Gemini client, audio utilities, file storage and task manager are your call.

**Prerequisite:** a Gemini API key is already available to you (usually `GEMINI_API_KEY`). Don't set one up. If it's missing, stop and say so.

## Workflow

1. **Find the memo.** If you were given a file, use it. Otherwise take the recordings made since the last run. On a Mac, Apple Voice Memos keeps them in `~/Library/Group Containers/group.com.apple.VoiceMemos.shared/Recordings/`, and an iCloud recording may only download once the Voice Memos app is opened. Skip a memo you've already processed; a hash of the audio makes a good key. If memos exist but you can't read them, stop and say so. Never report "nothing new" when you couldn't look.

2. **Transcribe** with Google's `gemini-3.5-transcribe` model in the Gemini API ([docs](https://ai.google.dev/gemini-api/docs/transcribe)). Pass names and jargon the user often says as custom vocabulary if you have a list. Compare the transcript's length with the audio's: one much shorter than the recording was probably cut off, so split the audio at silences and transcribe the parts. Keep the verbatim transcript as the record.

3. **Clean it up**, the way Descript does: drop silences, filler words ("um", "uh", "like", "you know"), stutters, repeats and false starts, and anything the user takes back ("strike that", "scratch that"). Fix words the model plainly misheard, using context. Keep the user's own words and meaning, add paragraph breaks, and don't summarize. The model's `smart` mode does most of this in the transcription call itself.

4. **Extract** with the prompt below.

5. **Act.** Do the agent tasks your permissions allow. Anything that spends money, speaks for the user, or can't be undone goes on the desk list as a yes or no instead.

6. **Archive** the audio, both transcripts and the outputs together, in one folder per memo. Use the user's Google Drive folder `Voice memos` unless they've named another place. If you can't reach it, save locally and say where.

7. **Report** in one message: which memos you processed, what you did, the desk list, where everything is saved, and anything that failed.

## Extraction prompt

Fill in the recording date and give the model the cleaned transcript.

```text
This is a voice memo the user recorded on a walk on {date}. It's a brain dump: they said everything on their mind so that you can decide what happens next. Read the whole transcript, then sort every thought into one of three lists.

1. Agent tasks: things an agent can do or move forward without the user, such as research, drafts, specs, reminders and to-dos to file. For each: a short title, what done looks like, the context from the memo it needs, and the paragraph it came from.
2. Desk list: things only the user can do or decide once they're back at their desk. Most important first, at most one screen. For each decision: the question, your recommended answer, and what the answer unblocks.
3. Notes: ideas and facts worth keeping that are neither, grouped by topic.

Rules:
- Every thought lands in exactly one list. Drop nothing and invent nothing.
- Only a commitment ("I need to", "remind me to") becomes a to-do. A musing is a note.
- Turn relative dates ("next Tuesday") into real dates using the recording date.
- When the user talks to the agent directly ("Claude, ..."), treat it as an instruction for that item.
- If you can't tell where something belongs, put it on the desk list.
```
