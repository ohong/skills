# Local review adapters

Put inspected, trusted Python adapters directly in this directory as `<name>.py`. The dispatcher lists and executes only these local files; it bundles no provider adapter and performs no auto-selection. Adapters are executable code, not data.

See [the perceptual-review contract](../../references/perceptual-review.md) for the `plan`/`review` JSON protocol, spending controls, and trust boundaries. Do not put credentials in adapter names, command arguments, or JSON.
