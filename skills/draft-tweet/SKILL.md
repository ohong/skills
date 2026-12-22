---
name: draft-tweet
description: Draft or revise an X post, quote tweet, or reply from a rough idea, notes, or an existing draft. Use when the user wants natural wording, a post in their own voice, or help cutting AI-sounding copy.
---

# Draft a tweet

Write one clear post around a specific observation, claim, or experience the user actually supplied. Make the reader's reason to care apparent through the detail itself.

## Get the input

- Start with a short spark. For a new post, look for one plain line of roughly 8–18 words that captures what happened or what the user thinks. Keep any facts, links, caveats, or wording that must survive. If the user supplies a full brief, pull out the spark and keep the brief as evidence.
- If the user supplies voice examples, favor a few real posts of theirs with a similar purpose. Notice their vocabulary, rhythm, and directness. Use the examples for voice and the notes or source for facts. Without examples, carry over the user's own phrasing where it fits.
- For a reply or quote tweet, use the parent post to identify the specific point the user is responding to.
- If the material gives you a topic without a point to make, ask one short question about what the user noticed, thinks, or wants to say.

## Draft and select

For a new post, privately draft a few genuinely different candidates using the same facts. Try leading with the observation, consequence, or the user's own best line when each fits. For an existing draft, make the smallest edit that fixes the problem and preserve any strong lines.

1. Check sense and faithfulness first. Can a reader follow the thought? Does the claim follow from the input? Reject any version that invents a result, motive, anecdote, quote, or first-person experience, or turns a hunch into certainty. If the facts only support a narrower claim, write the narrower claim.
2. Cut stock copy. Remove curiosity bait, fake rankings, forced either/or contrasts, generic product praise, and tidy moral-of-the-story closers. Add a line break when it helps the reader follow a shift in thought. Let punctuation, casing, and sentence length follow the thought and the user's voice. Forced lowercase, slang, typos, and fragments can become tells of their own.
3. Pick the version with the clearest point, strongest supported detail, and closest fit to the user's voice. Use editorial judgment for selection. A detector score cannot tell whether the post makes sense or keeps faith with the source.

Return one copy-ready post as plain text by default. Give alternatives when asked, each with a distinct angle or emphasis. Use the user's length constraint, with 280 characters as the default budget for a standard post. Draft a thread only when requested. This skill produces drafts for the user to review and post.

## Examples

These are illustrative input and output pairs. Use the user's own posts as voice examples when available.

**Observation.** Spent twenty minutes looking for a parser bug. Found a trailing space in the test fixture.

> I spent twenty minutes looking for a parser bug. There was a trailing space in the test fixture.

**Launch.** The JSON export is live. It keeps the original row IDs, so people can join it with existing spreadsheets.

> The JSON export is live. It keeps the original row IDs so you can join it with the spreadsheet you already have.

**Light edit.** User draft reads “i keep a list of bugs i’m hoping are actually features. Ultimately, this is how you turn friction into opportunity.”

> i keep a list of bugs i’m hoping are actually features.

The short spark, candidate selection, and faithfulness check adapt the training and evaluation ideas in the [Inkling-2-Mini-tweet-v5 methodology](https://huggingface.co/poseljacob/Inkling-2-Mini-tweet-v5/blob/main/METHODOLOGY.md).
