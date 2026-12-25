---
name: disk-cleanup
description: "Audit a named project for regenerable caches and agent leftovers, audit its Docker/OrbStack containers, images, and volumes read-only, delete approved caches and only exact approved Docker targets, move uncertain scratch to macOS Trash, and report disk space freed."
---

# Disk Cleanup

Use `spring-cleaning` first for a low Mac disk, offloading, duplicate checkouts, or worktree decisions. Start here for one named project. Never treat `~` or a folder of independent repos as one cleanup root.

For unattended disk-pressure checks, use the `pressure.py` helper as described in spring-cleaning's "Unattended checks" section (full skills checkout only).

1. **Scan.** Confirm the physical project root and run [scan](scripts/scan) with `--no-stale`. Add `--include-agent-dirs` for a read-only inventory of standard agent/cache/tmp roots (including global AI-tool state such as `Claude/vm_bundles`, `Cursor/snapshots`, `~/.bun`, and `~/.npm`; hand any large global cleanup to `spring-cleaning`). Show the audit link, reclaimable bytes by class, and largest candidates before asking for approval.
2. **Approve & clean.** Stop active builds or agents first, and wait for explicit approval on `--path` or `--class` selections (never wipe `node_modules` without explicit approval).
   - **Regenerable outputs** (`.turbo/cache`, `test-results`, `__pycache__`, `.vite`, `.next`, merged git worktrees): delete directly (`clean --apply --class REGENERABLE` or `--path ...`) so disk space is reclaimed immediately.
   - **Uncertain scratch / agent leftovers** (`tmp/`, old exports, dumps): on macOS, move the approved directory or files to Trash (`/usr/bin/trash <path>`), which is reversible. On Linux or headless hosts without `trash`, fall back to `clean --apply --class AGENT_LEFTOVER` (quarantines under `~/.disk-cleanup/quarantine/YYYY-MM-DD/<id>/` with `restore` and `purge --days 7`).
   - **Docker / OrbStack** (when in scope): keep this host-level audit separate from project `--path` or `--class` approval. Follow [Docker and OrbStack audit](#docker-and-orbstack-audit) below; inspection is read-only and broad prune commands are forbidden in this workflow.
   - Protect paths with `.disk-hygiene-keep` in the project root (one additive glob per line).
3. **Report space freed.** Lead the summary with `Freed now: X · Moved to Trash: Y · Disk free: Before → After` (from `df -h`), followed by completed actions, skips, and any proposed `.gitignore` updates.

## Run it

Requires Python 3.11+ and Git. Set `scripts` to the `scripts/` folder beside this file, following the symlink if the skill is installed as a link.

```sh
scripts="<skill-directory>/scripts"
"$scripts/scan" --root /path/to/project --no-stale
"$scripts/clean" --root /path/to/project --no-stale

# After approval:
"$scripts/clean" --root /path/to/project --no-stale --apply --path test-results
/usr/bin/trash /path/to/project/tmp   # macOS reversible scratch cleanup

# Headless/Linux fallback (when /usr/bin/trash is unavailable):
"$scripts/clean" --root /path/to/project --no-stale --apply --class AGENT_LEFTOVER
"$scripts/restore" --root /path/to/project YYYY-MM-DD/<id> --apply
"$scripts/purge" --days 7 --apply
```

## Docker and OrbStack audit

Use this section only when Docker or OrbStack resources are explicitly in scope. It does not widen project-cache approval. For OrbStack, use its UI or the selected Docker context; do not invent OrbStack CLI commands. Keep every inspection step read-only.

1. **Identify the context and candidates.** Run [`docker context show`](https://docs.docker.com/reference/cli/docker/context/show/), [`docker context ls`](https://docs.docker.com/reference/cli/docker/context/ls/), [`docker system df`](https://docs.docker.com/reference/cli/docker/system/df/), and [`docker ps -a`](https://docs.docker.com/reference/cli/docker/ps/). Use `docker image ls` and `docker volume ls` to find candidates. Confirm the selected context before any action and record the before usage.
2. **Inspect exact targets.** For each candidate, run [`docker inspect <exact-container-id>`](https://docs.docker.com/reference/cli/docker/inspect/), [`docker image inspect <exact-image-id>`](https://docs.docker.com/reference/cli/docker/image/inspect/), or [`docker volume inspect <exact-volume-name>`](https://docs.docker.com/reference/cli/docker/volume/inspect/). Inspection must establish the owning app, active use, mounts, dependencies, any unique writable-layer or database data, and recoverability before approval. If any is unknown, skip the target and ask its owner; stopped does not mean unused.
3. **Prefer selective removal.** First prefer the owning app's supported cleanup. When manual removal is appropriate, propose the exact inspected IDs and exact commands, such as [`docker container rm <exact-container-id>`](https://docs.docker.com/reference/cli/docker/container/rm/) or [`docker image rm --no-prune <exact-image-id>`](https://docs.docker.com/reference/cli/docker/image/rm/). These are placeholders, not approval: the approval must name the resolved exact targets and exact commands. Generic approval, "proceed after approval", and Docker's own confirmation are insufficient. Never substitute a broader target after approval. Do not add force flags. Do not add `-v` or `--volumes` to container removal; anonymous volume removal requires separate volume approval. Keep `--no-prune` on image removal so untagged parents are not deleted implicitly, and include that flag in the exact approval.
4. **Do not prune broadly.** Never use `docker container prune`, `docker image prune -a`, or `docker volume prune` in this workflow; see the official semantics for [container prune](https://docs.docker.com/reference/cli/docker/container/prune/), [image prune](https://docs.docker.com/reference/cli/docker/image/prune/), and [volume prune](https://docs.docker.com/reference/cli/docker/volume/prune/). Container prune removes all stopped containers and can make their images eligible for a following `docker image prune -a`; chaining commands defeats stopped-container protection and exact-target review. Any separate broad-prune runbook requires a new plan and separate explicit approval naming the command, exact scope, chain effects, and recovery path.
5. **Protect volumes.** Prefer no volume deletion. Any destructive volume operation, including [`docker volume rm <exact-volume-name>`](https://docs.docker.com/reference/cli/docker/volume/rm/) or anonymous volumes removed as a container-removal side effect, requires an exact target, a verified backup and restore path, and separate explicit approval for that operation. Container or image approval does not approve volume removal.
6. **Verify afterward.** Run `docker system df`, confirm retained workloads are present and application health is restored, and report before/after usage, exact removed IDs, skipped resources, and recovery verification. If the health check fails, stop and preserve remaining data for recovery.
