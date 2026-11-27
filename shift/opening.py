from dataclasses import dataclass

from layout.catalog import get_sign
from protocol import BusinessError


@dataclass(frozen=True)
class Shift:
    shift_id: str
    sign_ids: tuple[str, ...]
    report_id: int | None


def create_shifts(db):
    db.execute('''CREATE TABLE IF NOT EXISTS shifts (
        shift_id TEXT PRIMARY KEY,
        report_id INTEGER
    )''')
    db.execute('''CREATE TABLE IF NOT EXISTS shift_signs (
        shift_id TEXT NOT NULL REFERENCES shifts(shift_id),
        position INTEGER NOT NULL,
        sign_id TEXT NOT NULL REFERENCES signs(sign_id),
        PRIMARY KEY(shift_id, position), UNIQUE(shift_id, sign_id)
    )''')


def get_shift(db, shift_id):
    row = db.execute('SELECT * FROM shifts WHERE shift_id = ?', (shift_id,)).fetchone()
    if row is None:
        raise BusinessError('unknown_shift', 404)
    signs = db.execute('SELECT sign_id FROM shift_signs WHERE shift_id = ? ORDER BY position', (shift_id,))
    return Shift(shift_id, tuple(sign['sign_id'] for sign in signs), row['report_id'])


def open_shift(db, shift_id, sign_ids):
    sign_ids = tuple(sign_ids)
    if not sign_ids or len(sign_ids) != len(set(sign_ids)):
        raise BusinessError('invalid_checklist', 400)
    if db.execute('SELECT 1 FROM shifts WHERE shift_id = ?', (shift_id,)).fetchone():
        existing = get_shift(db, shift_id)
        if existing.sign_ids != sign_ids:
            raise BusinessError('shift_conflict', 409)
        return existing
    for sign_id in sign_ids:
        get_sign(db, sign_id)
    db.execute('INSERT INTO shifts(shift_id) VALUES (?)', (shift_id,))
    db.executemany('INSERT INTO shift_signs(shift_id, position, sign_id) VALUES (?, ?, ?)',
                   ((shift_id, position, sign_id) for position, sign_id in enumerate(sign_ids)))
    return get_shift(db, shift_id)


def mark_closed(db, shift_id, report_id):
    db.execute('UPDATE shifts SET report_id = ? WHERE shift_id = ?', (report_id, shift_id))
