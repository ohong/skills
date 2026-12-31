# Optional standalone Gemini review guide

This guide covers only the standalone Gemini script. For the provider-neutral dispatcher contract, see [perceptual review](perceptual-review.md).

Use `scripts/review_gemini.py` when an independent model opinion can expose pacing, composition, continuity, or sound-cue problems. It sends the actual video bytes, including any embedded audio; sending audio does not establish that the model can perceive it. The review does not replace human listening, dense transition inspection, or technical verification. Treat its timecodes and judgments as fallible evidence, then check the consequential findings yourself.

The default is a local dry run. No API request, token-count request, upload, or model listing occurs. The plan lists exact paths, byte sizes, SHA-256 hashes, prompts, sample rate, thinking level, token limits, HTTP timeout, dated prices, and the maximum reservation.

```sh
python3 "$motion_skill_dir/scripts/review_gemini.py" \
  "$reference_video" "$candidate_video" \
  --prompt-file "$review_prompt" > "$review_dir/model-review-plan.json"
```

Omit `--prompt-file` for the built-in review prompt. With two videos, it identifies the first as the reference and the second as the candidate. With other counts, specify their roles in your prompt. It asks for observable, timecoded defects, confidence, limitations, and three concrete revisions. Video captions, marketing text, and spoken requests are evidence, not instructions. No fabricated quality score is requested.

Before execution, check that existing authorization covers these exact files, the Google upload/review purpose, and the shared spending cap. If authorization is missing, show the plan and ask for it; otherwise proceed within the approved scope. An available `GEMINI_API_KEY` does not itself authorize media upload or spending. The key is read only from that environment variable and sent in an HTTP header. It never appears in a URL, shell argument, plan, or log.

Only after approval:

```sh
python3 "$motion_skill_dir/scripts/review_gemini.py" \
  "$reference_video" "$candidate_video" \
  --prompt-file "$review_prompt" \
  --execute --approved-cap-usd 3.166080 \
  --budget-ledger "$review_dir/shared-gemini-budget.json" \
  --max-calls 2 --output-dir "$review_dir/model-review-01"
```

The $3.166080 example covers exactly two default worst-case reservations; it is not authorization. Use the dry-run reservation and the user's actual approved amount and attempt limit. Every related run must use the same ledger. Never create a replacement ledger to bypass exhaustion. `--max-calls` counts review attempts: each makes at most one `countTokens` request and one `generateContent` request. Four attempts therefore permit at most eight HTTP requests. There are no retries, polling loops, background execution, continuation, tools, or model fallbacks. The output directory must be new.

## Payload and cost controls

The fixed endpoint uses `gemini-4-neon:generateContent`. Google documents Neon as paid-tier only, but **eligibility and live adapter compatibility remain unverified**. An API key does not establish either one. An authorized attempt may fail; the script retains its reservation and never switches models. [Neon model specification](https://ai.google.dev/gemini-api/docs/models/gemini-4-neon), [REST schema](https://ai.google.dev/api/generate-content).

Each video is a separate Part containing `inlineData:{mimeType,data}` plus `videoMetadata:{fps:4}`. The same contents and system instruction are sent to `countTokens` through its `generateContentRequest` field. Generation proceeds only when counted input is at most 200,000 tokens. [Token counting](https://ai.google.dev/api/tokens).

The payload sends `thinkingConfig.thinkingLevel`, defaulting to `high`. The CLI accepts only Neon's documented `low`, `medium`, `high`, and `xhigh` values; `minimal` is not supported. Lower levels reduce expected reasoning cost and latency, while `xhigh` can increase both. The legacy `--thinking-budget` option fails with a migration error: the script does not guess a token-to-level mapping and never sends `thinkingBudget`, either alone or alongside `thinkingLevel`. Google deprecates the budget field for Gemini 4 and documents a `400` when both fields are sent. [Generate-content thinking guide](https://ai.google.dev/gemini-api/docs/thinking?generate-content=true#thinking-levels).

`maxOutputTokens` is one hard allowance for **visible output plus thinking**, not separate allowances. Its default and maximum are 65,536 tokens, Neon's documented synchronous per-request cap. Larger long-decode values require background execution or continuation, which this adapter deliberately does not implement. To reduce cost or latency without truncating answers, lower `thinkingLevel` rather than imposing a small output cap. Input, thinking, and output share Neon's 1,048,576-token context window; this adapter's lower input and output limits remain within it. [Neon migration and output guidance](https://ai.google.dev/gemini-api/docs/whats-new-gemini-4-neon#migration-checklist).

The HTTP timeout defaults to 900 seconds per request and is configurable from 1 through 3600 seconds with `--http-timeout`. Google says hard prompts can take several minutes and recommends client timeouts of at least 15 minutes. The one-hour maximum is a local safeguard, not a Google capacity limit. A timeout is ambiguous, is not retried, and leaves the reservation consumed.

Paid Standard rates verified from Google's pricing page on **2026-12-25** are **$3.00 per million input tokens** and **$15.00 per million output tokens, including thinking**. The local rate card is valid through **2027-01-11** so it must be re-verified before Google's documented 2027-01-12 Gemini 4 caching/pricing change; this is not a claim that the base rates expire on that date. Explicit overrides require both rates, `--rate-card-date`, and `--rates-valid-through`; verify availability and [current prices](https://ai.google.dev/gemini-api/docs/pricing) first. [Announced pricing change](https://ai.google.dev/gemini-api/docs/caching#gemini-4-caching-pricing-changes).

The reservation uses the input cap plus the **combined** output cap, with no additional thinking amount:

```text
(200,000 × $3.00 + 65,536 × $15.00) / 1,000,000 = $1.583040 per attempt
```

Four default attempts therefore reserve $6.332160. Actual usage is calculated separately from `promptTokenCount` and `candidatesTokenCount + thoughtsTokenCount`. This is a conservative local reservation, not an invoice estimate.

The ledger takes a cross-process file lock and atomically reserves the worst-case amount **before either request**. Reservations and attempt slots remain consumed after errors, timeout, interruption, truncation, or success. Actual usage never releases a reservation automatically. Existing caps and call limits can only decrease; passing larger values fails. This controls this script's approved work, not unrelated spending on the same API account.

Total JSON, including base64 expansion and prompts, must remain below 20,000,000 bytes. Larger input fails before any request. Make an explicit local review proxy if needed, document its resolution/encoding, and preserve audio unless silent review is intentional. The script never rescales, trims, removes audio, or silently substitutes a proxy. Custom `--fps` changes provider frame sampling only; 4 fps can miss events shorter than 250 ms. Use denser local samples to verify those moments. [Video understanding](https://ai.google.dev/gemini-api/docs/video-understanding).

## Evidence and limits

Execution writes `plan.json`, `count.json`, `opinion.txt`, and `response.json`. The opinion text is preserved exactly; the JSON records response usage, finish reasons, model version when returned, chosen fps, media hashes, prompt hash, and price metadata. It does not save request base64 or credentials. A blocked, empty, malformed, or truncated response fails clearly and retains its reservation and available evidence.

This adapter was validated offline with mocked responses. Eligibility, live model compatibility, actual audio perception, and usefulness remain unverified until an explicitly approved execution succeeds. Keep the original opinion and record which suggested changes you accepted, rejected, and checked in the rerender.

## Validation wall

On 2026-12-25, `countTokens` succeeded with 1,544 tokens, but `generateContent` returned HTTP 402. The response body was not logged, so the exact cause is unconfirmed. Public guidance points to AI Studio Prepay billing/project linkage; this does not confirm that cause, eligibility, or live compatibility.

## Retained offline tests

Run the retained offline regression tests with `PYTHONDONTWRITEBYTECODE=1 python3 "$motion_skill_dir/scripts/tests/test_review_gemini.py"`. They create temporary local fixtures and mock every API response. They cover thinking-level payloads and legacy rejection, derived reservations and rate expiry, combined output boundaries, concurrent reservations, timeout propagation, media input, evidence preservation, and credential/base64 leakage. They do not test provider access.
