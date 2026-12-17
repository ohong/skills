"""Fixture-only checks. Real delete, move, and purge operations are never invoked."""
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timedelta, timezone
from io import StringIO
import json
import os
from pathlib import Path
import subprocess
import tarfile
from tempfile import mkdtemp
import unittest
from unittest.mock import patch

from actions import (
    QUARANTINE, archive_valuable, load_batch, move_path, purge_batches, records_for, rename_no_replace,
    remove_regenerable, restore_batch,
)
from disk_hygiene import main
from inventory import Inventory, LEFTOVER, REGENERABLE, UNKNOWN, VALUABLE
from safety import Guard, UnsafePath, directory_fd, file_stamp, write_new


class DiskCleanupTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixture = Path(mkdtemp(prefix="disk-cleanup-test-")).resolve()
        cls.project = cls.fixture / "project"
        cls.home = cls.fixture / "home"
        cls.external = cls.fixture / "outside"
        for directory in (cls.project, cls.home, cls.external):
            directory.mkdir()

        for name, content in {
            "src/app.py": "tracked original",
            "build/locked": "tracked build content",
            "build/generated.bin": "regenerable a",
            "build/source.bak": "mixed-tree backup",
            "build/sub/input.bak": "mixed-tree subfolder backup",
            "coverage/coverage.bin": "regenerable b",
            "dist/cached.bin": "regenerable c",
            "tmp/agent/a.dump": "dumpy",
            "tmp/agent/docs/research": "durable",
            "result.bak": "recoverable",
            "held.bak": "keep with rule",
            "old.settings": "standalone text",
            "old.log": "small log",
            "old-and-referenced.py": "local source unit",
            "src/config.py": "import or load old-and-referenced.py",
            "scratch/config (3).ts": "same content",
            "config.ts": "same content",
            "commands/first": "same executable bytes",
            "commands/second": "same executable bytes",
            "output/demo.png": "result pixels",
            "output/demo-prompt.md": "provenance",
            "mystery.xyz": "unknown",
            "audit/final-output.txt": "audit",
            ".claude/projects/example/history.jsonl": "valuable transcript despite its generic name",
            "traces/907.jsonl": "trace",
            "tmp-cache/keep/drop.log": "nested keep",
            "worktrees/forgotten/.git": "gitdir: ../../.git/worktrees/gone\n",
            "worktrees/forgotten/script.py": "worktree source",
            ".disk-hygiene-keep": "# Additive rules\nheld.bak\n/tmp-cache/keep/\n",
        }.items():
            cls.make(cls.project, name, content)
        for name, content in {"untouchable": "external only", "nested/untouchable": "more external"}.items():
            cls.make(cls.external, name, content)
        old = (datetime.now().astimezone() - timedelta(days=30)).timestamp()
        for filename in ("old.settings", "old.log", "old-and-referenced.py", "scratch/config (3).ts",
                         "commands/first", "output/demo-prompt.md"):
            os.utime(cls.project / filename, (old, old))
        for filename in ("commands/first", "commands/second"):
            (cls.project / filename).chmod(0o755)
        (cls.project / "dist/escape").symlink_to(cls.external, target_is_directory=True)
        (cls.project / "escape").symlink_to(cls.external, target_is_directory=True)

        subprocess.run(["git", "init", "-q", str(cls.project)], check=True)
        subprocess.run(
            ["git", "-C", str(cls.project), "add", "--", "src/app.py", "build/locked"],
            check=True,
        )

    @staticmethod
    def make(root, name, content):
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def run_cli(self, *args):
        out, err = StringIO(), StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            result = main(list(args))
        return result, out.getvalue(), err.getvalue()

    def test_shared_guard_refuses_escape_tracked_and_keep_rule(self):
        for rel in ("../outside/untouchable", str(self.external / "untouchable"), "escape/nested/new",
                    "dist/escape", "src/app.py", "src/APP.py", "build", "held.bak", "tmp-cache/keep/drop.log"):
            with self.subTest(path=rel), self.assertRaises((UnsafePath, OSError)):
                with Guard(self.project).at(rel, parents=True, tree=True):
                    self.fail("Unsafe path accepted")
        self.assertFalse((self.external / "nested/new").exists())

    def test_scan_preserves_sources_and_writes_audit_only(self):
        code, stdout, _ = self.run_cli("scan", "--root", str(self.project))
        self.assertEqual(code, 0)
        report = Path(stdout.strip())
        self.assertEqual(report.parent, self.project / "audit")
        text = report.read_text()
        for heading in ("Top 30", "Reclaimable space by class", "Context rot candidates", "Proposed .gitignore diff",
                        "Artifacts and scratch files", "apparent orphaned worktree"):
            self.assertIn(heading, text)
        self.assertFalse((self.project / ".gitignore").exists())
        self.assertFalse((self.project / "AGENTS.md").exists())
        self.assertEqual((self.project / "audit/final-output.txt").read_text(), "audit")

    def test_classification_and_disjoint_plan(self):
        inventory = Inventory(self.project)
        entries = inventory.entries
        self.assertEqual(entries["old.settings"].category, LEFTOVER)
        self.assertEqual(entries["old-and-referenced.py"].category, UNKNOWN)
        self.assertEqual(entries["build/generated.bin"].category, REGENERABLE)
        self.assertEqual(entries["mystery.xyz"].category, UNKNOWN)
        for valuable in ("tmp/agent/docs/research", "traces/907.jsonl", ".claude/projects/example/history.jsonl"):
            self.assertEqual(entries[valuable].category, VALUABLE)
        self.assertEqual(entries["scratch/config (3).ts"].duplicate_of, "config.ts")
        self.assertTrue(entries["config.ts"].keeper)
        candidates = {entry.rel for entry in inventory.candidates(classes={LEFTOVER, REGENERABLE})}
        self.assertTrue({"dist/cached.bin", "scratch", "tmp/agent/a.dump"} <= candidates)
        self.assertNotIn("build/generated.bin", candidates)
        explicit = inventory.candidates(classes=set(), paths={"build/generated.bin"})
        self.assertEqual([entry.rel for entry in explicit], ["build/generated.bin"])
        self.assertFalse({"build", "dist", "tmp", "traces", "mystery.xyz", "held.bak", "config.ts", "worktrees/forgotten"} & candidates)
        self.assertFalse(any(parent + "/" in child[:len(parent) + 1] for parent in candidates for child in candidates))

    def test_mixed_generated_roots_require_path_approval_for_both_classes(self):
        project = Inventory(self.project)
        candidates = {item.rel for item in project.candidates(classes={REGENERABLE, LEFTOVER})}
        self.assertNotIn("build/source.bak", candidates)
        mixed_root = Inventory(self.project / "build")
        self.assertFalse(mixed_root.candidates(classes={REGENERABLE, LEFTOVER}))
        subroot = Inventory(self.project / "build/sub")
        self.assertFalse(subroot.candidates(classes={REGENERABLE, LEFTOVER}))
        selected = mixed_root.candidates(classes=set(), paths={"source.bak"})
        self.assertEqual([item.rel for item in selected], ["source.bak"])

    def test_no_stale_keeps_age_only_logs_out_of_the_plan(self):
        self.assertEqual(Inventory(self.project).entries["old.log"].category, LEFTOVER)
        self.assertEqual(Inventory(self.project, stale=False).entries["old.log"].category, UNKNOWN)

    def test_preserve_executable_aliases_and_output_prompt_provenance(self):
        entries = Inventory(self.project).entries
        self.assertEqual(entries["commands/first"].duplicate_of, "commands/second")
        self.assertIn("executable", entries["commands/first"].blocked)
        self.assertEqual(entries["output/demo-prompt.md"].category, VALUABLE)

    def test_clean_requires_approval_and_dry_run_never_mutates(self):
        with patch("disk_hygiene.remove_regenerable") as remove, patch("disk_hygiene.quarantine_entry") as quarantine:
            status, summary, _ = self.run_cli("clean", "--root", str(self.project))
            self.assertEqual(status, 0)
            self.assertIn("Would delete", summary)
            self.assertIn("Would quarantine", summary)
            self.assertEqual(self.run_cli("clean", "--apply", "--root", str(self.project))[0], 2)
            remove.assert_not_called()
            quarantine.assert_not_called()

    def test_approved_path_passes_only_selected_candidate_to_apply(self):
        with patch("disk_hygiene.remove_regenerable") as remove, patch("disk_hygiene.quarantine_entry") as quarantine:
            status, _, _ = self.run_cli("clean", "--apply", "--root", str(self.project), "--path", "build/generated.bin")
            self.assertEqual(status, 0)
            self.assertEqual(remove.call_args.args[1].rel, "build/generated.bin")
            remove.assert_called_once()
            quarantine.assert_not_called()

    def test_regenerable_delete_callback_and_manifest_move_callback(self):
        fixture = self.project / "dist/cached.bin"
        inventory = Inventory(self.project, stale=False)
        entry = inventory.entries["dist/cached.bin"]
        with patch("actions.delete_tree") as delete:
            remove_regenerable(Guard(self.project), entry)
            delete.assert_called_once()
        backup = inventory.entries["result.bak"]
        with patch("actions.rename_no_replace") as rename:
            move_path(Guard(self.project), "result.bak", Guard(self.home), "payload/result.bak", records_for(backup))
            self.assertEqual(rename.call_args.args[1::2], ("result.bak", "result.bak"))
            rename.assert_called_once()
        self.assertTrue(fixture.exists())
        self.assertTrue((self.project / "result.bak").exists())

    def test_new_child_blocks_preapproved_tree(self):
        folder = self.project / "build-race/build"
        self.make(folder, "original", "generated")
        guard = Guard(self.project)
        candidate = Inventory(self.project, stale=False).entries["build-race/build"]
        self.make(folder, "new", "created after scan")
        with patch("actions.delete_tree") as delete, self.assertRaisesRegex(UnsafePath, "changed"):
            remove_regenerable(guard, candidate)
        delete.assert_not_called()

    def test_quarantine_manifest_restore_and_purge_validation(self):
        created = datetime.now(timezone.utc) - timedelta(days=8)
        batch = f"{created.date()}/{'b' * 32}"
        payload = self.make(self.home, str(QUARANTINE / batch / "files/save.bak"), "quarantined content")
        data = {
            "version": 1, "root": str(self.project), "created": created.isoformat(),
            "items": [{"path": "save.bak", "records": {"": list(file_stamp(payload.stat())[:-1])}}],
        }
        self.make(self.home, str(QUARANTINE / batch / "manifest.json"), json.dumps(data))
        project, home = Guard(self.project), Guard(self.home)
        self.assertEqual(load_batch(home, batch)[1], data)
        with self.assertRaises(UnsafePath):
            restore_batch(Guard(self.external), home, batch, set(), apply=True)
        with patch("actions.rename_no_replace") as rename, redirect_stdout(StringIO()):
            self.assertEqual(restore_batch(project, home, batch, set(), apply=False), 0)
            rename.assert_not_called()
            self.assertEqual(restore_batch(project, home, batch, set(), apply=True), 0)
            self.assertEqual(rename.call_args.args[1::2], ("save.bak", "save.bak"))
        with patch("actions.delete_tree") as delete, redirect_stdout(StringIO()) as out:
            self.assertEqual(purge_batches(home, 7, apply=False), 0)
            self.assertIn(f"Would purge {batch}", out.getvalue())
            delete.assert_not_called()
            self.assertEqual(purge_batches(home, 7, apply=True), 0)
            delete.assert_called_once()
        self.assertTrue(payload.exists())
        self.make(self.home, str(QUARANTINE / batch / "files/unexpected"), "unrecognized file")
        with patch("actions.delete_tree") as delete, redirect_stdout(StringIO()):
            self.assertEqual(purge_batches(home, 7, apply=True), 1)
            delete.assert_not_called()

    def test_restore_refuses_existing_destination(self):
        self.make(self.project, "held-untracked.dat", "existing work")
        inventory = Inventory(self.project, stale=False)
        with patch("actions.rename_no_replace") as rename, self.assertRaisesRegex(UnsafePath, "Destination exists"):
            move_path(Guard(self.project), "result.bak", Guard(self.project), "held-untracked.dat",
                      records_for(inventory.entries["result.bak"]))
        rename.assert_not_called()

    def test_atomic_rename_refuses_a_late_collision(self):
        source = self.make(self.home, "move-source", "preserve source")
        destination = self.make(self.home, "move-target", "preserve destination")
        with directory_fd(self.home) as fd, self.assertRaises(FileExistsError):
            rename_no_replace(fd, source.name, fd, destination.name)
        self.assertEqual(source.read_text(), "preserve source")
        self.assertEqual(destination.read_text(), "preserve destination")

    def test_failed_write_can_be_retried(self):
        guard = Guard(self.home)
        def fail(stream):
            stream.write(b"incomplete")
            raise ValueError("writer failed")
        with self.assertRaisesRegex(ValueError, "writer failed"):
            write_new(guard, "failed-output", fail)
        self.assertFalse((self.home / "failed-output").exists())

    def test_archive_copies_valuable_file_and_refuses_other_classes(self):
        guard = Guard(self.project)
        inventory = Inventory(self.project, stale=False)
        output = self.external / "durable.tar.zst"
        with self.assertRaisesRegex(UnsafePath, "only accepts VALUABLE"):
            archive_valuable(guard, output, inventory, {"mystery.xyz"}, apply=True)
        self.assertFalse(output.exists())
        if "zst" not in tarfile.TarFile.OPEN_METH:
            self.skipTest("Python stdlib lacks zstd")
        with redirect_stdout(StringIO()):
            archive_valuable(guard, output, inventory, {"audit/final-output.txt"}, apply=True)
        with tarfile.open(output, mode="r:zst") as result:
            self.assertEqual(result.getnames(), ["audit/final-output.txt"])
            self.assertEqual(result.extractfile("audit/final-output.txt").read(), b"audit")
        self.assertEqual((self.project / "audit/final-output.txt").read_text(), "audit")

    def test_regenerable_duplicates_are_not_reclassified_as_leftovers(self):
        for rel in ("node_modules/pkg-a/index.js", "node_modules/pkg-b/index.js"):
            target = self.project / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("same payload\n")
        inventory = Inventory(self.project, stale=False)
        for rel in ("node_modules/pkg-a/index.js", "node_modules/pkg-b/index.js"):
            self.assertEqual(inventory.entries[rel].category, REGENERABLE)
            self.assertEqual(inventory.entries[rel].duplicate_of, "")
        leftover_candidates = inventory.candidates(classes={LEFTOVER})
        self.assertFalse(any(item.rel.startswith("node_modules") for item in leftover_candidates))

    def test_clean_apply_reports_freed_space_summary(self):
        target = self.project / ".turbo/bundle.js"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("x" * 8192)
        out = StringIO()
        with redirect_stdout(out):
            rc = main(["clean", "--root", str(self.project), "--no-stale", "--apply", "--path", ".turbo"])
        self.assertEqual(rc, 0)
        self.assertIn("Summary: freed now", out.getvalue())
        self.assertIn("disk free", out.getvalue())

    @classmethod
    def tearDownClass(cls):
        print(f"Fixture retained at {cls.fixture}")


if __name__ == "__main__":
    unittest.main()
