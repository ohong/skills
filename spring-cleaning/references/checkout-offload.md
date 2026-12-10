# Audit duplicate checkouts for offloading

Given a project directory or named checkouts, answer two questions for each candidate. What still uses this exact path? Where could its code and local-only files be recovered if the directory were gone?

## Identify the copies

Start at the supplied paths. For a directory of projects, enumerate its children, including hidden containers and symlinks. This macOS command finds nested Git markers without following symlinks or crossing volumes. Set `root` to the absolute project directory. Keep errors and record skipped directories when reporting coverage. Inspect an excluded directory separately if the request includes its contents.

```sh
find -x "$root" \( -type d \( -name node_modules -o -name .build -o -name .next \) -prune \) -o \
  \( -name .git -print0 -prune \)
```

Read the NUL-delimited paths with a compatible reader. For each checkout, run `git -C "$checkout" rev-parse --path-format=absolute --git-common-dir`. Resolve the resulting path before grouping. Checkouts with the same common directory share repository storage. Inspect each group once with the existing inventory helper's `--repo` option. Its registration list can reveal worktrees outside the requested root. Identify those dependencies while keeping offload decisions within scope.

Separate Git directories can still be independent clones of the same project. Compare their remotes and commit ancestry. A matching origin, directory name, or HEAD only identifies a candidate. Account for symlink aliases, bare repositories, and folders with no Git marker separately. Some containers hold the only copy of exports, media, or configuration.

## Decide what would survive

- For a linked worktree, use the [worktree review](worktrees.md). Check open PRs and active sessions for the branch when they may explain why the checkout exists. A closed, unmerged PR needs a separate check for retained commits.
- For an independent clone, inspect *all* local branches, tags, stashes, and registered worktrees. A clean default branch can coexist with unpublished history. Verify important tips in a retained repository or backup. For a remote, use an advertised ref with the same object ID or prove the tip is an ancestor of that ref. Record the ref and verification date. Cached tracking refs alone leave publication unverified.
- Inspect staged, unstaged, untracked, and ignored files. Compare valuable files to the proposed retained copy by content, without displaying secrets. Check submodules or Git LFS objects when recovery depends on them. A Git bundle covers the refs and objects it contains. Verify separately any working files, databases, or logs stored alongside it.
- Check exact-path consumers where relevant, including running services, container mounts, installed skill links, and Git object alternates. Removing the checkout that holds the common directory can break every worktree registered to it. Repeating a shared object's size across rows inflates the estimated recovery.

Return one row per candidate with the exact path, relationship, retained source, local-only evidence, and decision. Use **keep** for active dependencies or unique work, **preserve first** for known items that need a copy, **unverified** for missing evidence, and **ready to offload** when the retained source and relevant use checks are verified. Name the specific blocker where one exists. An audit ends with this list.
