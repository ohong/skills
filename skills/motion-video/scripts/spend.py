"""Durable reservations shared by Fal, narration and Suno workers."""
from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import Decimal
import fcntl
import json
import math
import os
from pathlib import Path
import tempfile
import uuid


def atomic_write(path, text):
    fd, name = tempfile.mkstemp(prefix='.' + path.name + '.', dir=path.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as file:
            file.write(text)
            file.flush()
            os.fsync(file.fileno())
        os.replace(name, path)
        directory = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        if os.path.exists(name):
            os.unlink(name)


@contextmanager
def locked_ledger(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    # A stable sidecar lock survives atomic replacement of the ledger itself.
    fd = os.open(str(path) + '.lock', os.O_CREAT | os.O_RDWR, 0o600)
    with os.fdopen(fd, 'a') as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        yield lock


class BudgetError(ValueError):
    pass


def add_arguments(parser):
    parser.add_argument('--execute', action='store_true', help='Allow a paid submission')
    parser.add_argument('--spend-log', type=Path, help='Absolute path to the shared project spend.jsonl')
    parser.add_argument('--cap-usd', type=float, help='Approved total across all workers')
    parser.add_argument('--est-usd', type=float, help='Conservative cost per submission if unpriced or higher')


def amount(value, name):
    if type(value) not in (float, int) or not math.isfinite(value) or value <= 0:
        raise BudgetError(f'{name} must be a finite positive amount in USD')
    return Decimal(str(value))


@contextmanager
def transactions(path):
    path = path.expanduser().resolve()
    with locked_ledger(path) as lock:
        initialized = os.fstat(lock.fileno()).st_size > 0
        rows = []
        if path.exists():
            for number, line in enumerate(path.read_text().splitlines(), 1):
                if not line.strip():
                    continue
                try:
                    row = json.loads(line)
                    amount(row['est_usd'], 'estimate')
                    if 'cap_usd' in row:
                        amount(row['cap_usd'], 'cap')
                except (KeyError, TypeError, ValueError, OverflowError):
                    raise BudgetError(f'Reconcile unknown or invalid spend in {path} line {number}') from None
                rows.append(row)
            if not rows:
                raise BudgetError(f'Reconcile empty spend log at {path}')
        elif initialized:
            raise BudgetError(f'Reconcile missing spend log at {path}')
        yield rows
        atomic_write(path, ''.join(json.dumps(row, allow_nan=False) + '\n' for row in rows))
        # A lost ledger must not silently reset a project budget on the next worker.
        if not initialized:
            lock.write('initialized\n')
            lock.flush()
            os.fsync(lock.fileno())


def reserve(path, cap_usd, est_usd, endpoint, label):
    if path is None or not path.expanduser().is_absolute():
        raise BudgetError('--execute requires an absolute --spend-log shared by all workers')
    cap = amount(cap_usd, '--cap-usd')
    estimate = amount(est_usd, 'estimate (--est-usd)')
    with transactions(path) as rows:
        if any('cap_usd' in row and cap > amount(row['cap_usd'], 'cap') for row in rows):
            raise BudgetError('Cannot raise the existing project cap')
        spent = sum(amount(row['est_usd'], 'estimate') for row in rows)
        if spent + estimate > cap:
            raise BudgetError(f'Cap exceeded: reserved {spent} + {estimate} > {cap} USD')
        reservation = uuid.uuid4().hex
        rows.append({'id': reservation, 'timestamp': datetime.now(timezone.utc).isoformat(timespec='seconds'),
                     'endpoint': endpoint, 'label': label, 'est_usd': est_usd, 'cap_usd': cap_usd,
                     'status': 'reserved'})
    return reservation


def update(path, reservation, status, *, request_id=None, task_id=None):
    # Failed and interrupted submissions stay charged. Only status and provider IDs change.
    with transactions(path) as rows:
        matches = [row for row in rows if row.get('id') == reservation]
        if len(matches) != 1:
            raise BudgetError('Missing or duplicate reservation')
        matches[0]['status'] = status
        if request_id:
            matches[0]['request_id'] = request_id
        if task_id:
            matches[0]['task_id'] = task_id
