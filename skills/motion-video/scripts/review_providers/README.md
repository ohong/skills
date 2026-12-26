# Local review adapters

Put inspected, trusted Python adapters directly in this directory as `<name>.py`. The dispatcher lists and executes only these local files; it bundles no provider adapter and performs no auto-selection. Adapters are executable code, not data.

See [the perceptual-review contract](../../references/perceptual-review.md) for the `plan`/`review` JSON protocol, spending controls, and trust boundaries. The [optional standalone Gemini review guide](../../references/gemini-review.md) documents that separate script; it is not a dispatcher adapter. Do not put credentials in adapter names, command arguments, or JSON.

Money fields are decimal strings, never JSON numbers: for example, a plan uses `"maximum_reserved_usd": "0.722880"` and a request uses `"approved_cap_usd": "2.000000"`. Numeric reservations are rejected rather than converted through float; comparisons use exact `Decimal` values parsed from strings.
