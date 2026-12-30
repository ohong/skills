"""Exercise the paid CLIs with a local queue, disposable ledger and no provider SDK."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))
import spend

# Stop at the network boundary even when the machine has real provider clients installed.
OFFLINE = """
import io, json, os, sys, urllib.request
def record(event):
    with open("events", "a") as file:
        print(event, file=file)
def offline(req, **kwargs):
    record("network")
    if os.getenv("SUNO_JOB"):
        if req.get_method() == "POST":
            return io.BytesIO(b'{"data":{"taskId":"test-id"}}')
        if "record-info" in req.full_url:
            return io.BytesIO(b'{"data":{"status":"SUCCESS","response":{"sunoData":[{"audio_url":"https://fixture.invalid/test"}]}}}')
        return io.BytesIO(b'fixture')
    raise RuntimeError("unexpected network")
urllib.request.urlopen = offline
"""
QUEUE = """
from sitecustomize import *
class Completed: pass
class Queued: pass
class InProgress: pass
class Handle:
    request_id = "local-job"
    def status(self, **kwargs):
        if os.getenv("WAIT"):
            record("poll")
            sys.stdin.readline()
        return Completed()
    def get(self):
        return {}
def upload_file(path):
    record("upload")
    return "uploaded"
def submit(endpoint, arguments):
    record("submit")
    if os.getenv("FAIL"):
        raise TimeoutError("uncertain")
    return Handle()
"""


class SpendTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root / 'sitecustomize.py').write_text(OFFLINE)
        (self.root / 'fal_client.py').write_text(QUEUE)
        (self.root / 'script.md').write_text('## B01\nVO: Hello\n')
        (self.root / 'ref.png').touch()
        self.events = self.root / 'events'
        self.events.touch()
        self.log = self.root / 'spend.jsonl'
        self.env = dict(PATH=os.environ['PATH'], HOME=str(self.root), PYTHONPATH=str(self.root),
                        FAL_KEY='fixture', SUNO_API_KEY='fixture', PYTHONDONTWRITEBYTECODE='1')
        self.fal = [SCRIPTS / 'fal_run.py', 'unknown', '--input', '{"image":"@ref.png"}', '--out', 'out']
        self.suno = [SCRIPTS / 'suno.py', '--prompt', 'fixture', '--out', 'bed']
        self.tts = [SCRIPTS / 'tts.py', 'script.md', '--out', 'vo']
        self.budget = ['--spend-log', self.log, '--cap-usd', '0.30', '--est-usd', '0.20']

    def cli(self, args, *, ok=False, **env):
        result = subprocess.run([sys.executable, *args], cwd=self.root, env=self.env | env,
                                stdin=subprocess.DEVNULL, text=True, capture_output=True, timeout=8)
        self.assertEqual(result.returncode == 0, ok, result.stdout + result.stderr)
        return result.stderr

    def rows(self):
        return [json.loads(line) for line in self.log.read_text().splitlines()]

    def test_guard_precedes_upload_and_submit(self):
        for command in (self.fal, self.suno, self.tts):
            for flags in (self.budget, ['--exe', *self.budget], ['--execute', *self.budget[2:]],
                          ['--execute', '--spend-log', 'relative.jsonl', *self.budget[2:]],
                          ['--execute', *self.budget[:2], *self.budget[4:]]):
                with self.subTest(script=command[0], flags=flags):
                    self.cli(command + flags)
        self.assertEqual(self.events.read_text(), '')
        self.assertFalse(self.log.exists())

    def test_unknown_invalid_and_underpriced_calls(self):
        for command in (self.fal, self.suno):
            self.assertIn('--est-usd', self.cli(command + ['--execute', *self.budget[:-2]]))
        for value in ('nan', 'inf', '-1', '0'):
            for i in (3, 5):
                budget = self.budget.copy()
                budget[i] = value
                self.cli(self.fal + ['--execute', *budget])
        priced = [SCRIPTS / 'fal_run.py', 'fal-ai/veo3.1', '--input', '{"duration":"4s"}', '--out', 'out']
        self.assertIn('below', self.cli(priced + ['--execute', *self.budget]))
        self.assertIn('Cap exceeded', self.cli(priced + ['--execute', *self.budget[:-2]]))
        self.assertEqual(self.events.read_text(), '')
        self.assertFalse(self.log.exists())

    def test_legacy_log_and_exact_cap(self):
        self.log.write_text('{"est_usd":0.1,"status":"failed"}\n')
        self.cli(self.fal + ['--execute', *self.budget], ok=True)
        self.assertEqual(self.events.read_text().splitlines(), ['upload', 'submit'])
        self.assertEqual(len(self.rows()), 2)
        self.assertEqual(self.rows()[1]['request_id'], 'local-job')
        self.assertEqual(self.rows()[1]['status'], 'ok')
        self.assertIn('Cap exceeded', self.cli(self.tts + ['--execute', *self.budget[:-2]]))
        self.assertIn('raise', self.cli(self.suno + ['--execute', '--cap-usd', '5', *self.budget[:2], *self.budget[4:]]))
        self.assertEqual(self.events.read_text().splitlines(), ['upload', 'submit'])

    def test_corrupt_or_unpriced_history_is_preserved(self):
        for line in ('', ' \n', '{', '[]', '{}', '{"est_usd":true}', '{"est_usd":null}', '{"est_usd":-2}',
                     '{"est_usd":NaN}', '{"est_usd":0.01,"cap_usd":0}'):
            self.log.write_text(line)
            self.assertIn('Reconcile', self.cli(self.fal + ['--execute', *self.budget]))
            self.assertEqual(self.log.read_text(), line)
        self.assertEqual(self.events.read_text(), '')

    def test_a_lost_ledger_never_resets_the_cap(self):
        self.cli(self.fal + ['--execute', *self.budget], ok=True)
        self.log.unlink()
        self.assertIn('missing spend log', self.cli(self.suno + ['--execute', *self.budget]))
        self.assertFalse(self.log.exists())
        self.assertEqual(self.events.read_text().splitlines(), ['upload', 'submit'])

    def test_shared_log_serializes_simultaneous_reservations(self):
        start = threading.Barrier(3, timeout=5)

        def attempt(_):
            start.wait()
            try:
                spend.reserve(self.log, 0.30, 0.15, 'fixture', None)
                return True
            except spend.BudgetError:
                return False

        with ThreadPoolExecutor(max_workers=3) as pool:
            self.assertEqual(sum(pool.map(attempt, range(3))), 2)
        self.assertEqual(len(self.rows()), 2)

    def test_suno_and_narration_use_the_same_cap(self):
        self.cli(self.suno + ['--execute', *self.budget], SUNO_JOB='1', ok=True)
        self.assertEqual(self.rows()[0]['task_id'], 'test-id')
        self.assertEqual(self.rows()[0]['status'], 'ok')
        # The fake queue returns no audio. A post-submission failure still costs one beat.
        self.assertIn('no wav', self.cli(self.tts + ['--execute', *self.budget[:-2]]))
        self.assertEqual(self.rows()[1]['est_usd'], 0.000225)
        self.assertEqual(self.rows()[1]['label'], 'B01')
        self.assertIn('Cap exceeded', self.cli(self.suno + ['--execute', *self.budget]))

    def test_uncertain_submission_stays_charged(self):
        self.cli(self.fal + ['--execute', *self.budget], FAIL='1')
        self.assertEqual(self.rows()[0]['status'], 'failed-or-ambiguous')
        self.assertIn('Cap exceeded', self.cli(self.fal + ['--execute', *self.budget]))
        self.assertEqual(self.events.read_text().splitlines(), ['upload', 'submit'])

    def test_suno_reserves_before_post(self):
        self.cli(self.suno + ['--execute', *self.budget])
        self.assertEqual(self.events.read_text().splitlines(), ['network'])
        self.assertEqual(self.rows()[0]['endpoint'], 'suno')
        self.assertIn('Cap exceeded', self.cli(self.fal + ['--execute', *self.budget]))
        self.assertEqual(self.events.read_text().splitlines(), ['network'])

    def test_in_flight_worker_survives_contention_and_interruption(self):
        with subprocess.Popen([sys.executable, *self.fal, '--execute', *self.budget], cwd=self.root,
                              env=self.env | {'WAIT': '1'}, stdin=subprocess.PIPE, stderr=subprocess.PIPE) as worker:
            try:
                deadline = time.monotonic() + 5
                while 'poll' not in self.events.read_text() and time.monotonic() < deadline:
                    time.sleep(.01)
                self.assertIn('poll', self.events.read_text())
                self.assertIsNone(worker.poll())
                self.assertIn('Cap exceeded', self.cli(self.suno + ['--execute', *self.budget]))
                self.assertIn('Cap exceeded', self.cli(self.fal + ['--execute', *self.budget]))
            finally:
                worker.kill()
                worker.wait(timeout=5)
        self.assertIn('Cap exceeded', self.cli(self.fal + ['--execute', *self.budget]))
        self.assertEqual(self.events.read_text().splitlines(), ['upload', 'submit', 'poll'])
        self.assertEqual(len(self.rows()), 1)


if __name__ == '__main__':
    unittest.main()
