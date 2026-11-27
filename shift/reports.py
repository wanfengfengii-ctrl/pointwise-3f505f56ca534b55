import json
from dataclasses import dataclass

from protocol import BusinessError


@dataclass(frozen=True)
class ShiftReport:
    report_id: int
    shift_id: str
    items: tuple[dict, ...]


def create_reports(db):
    db.execute('''CREATE TABLE IF NOT EXISTS shift_reports (
        report_id INTEGER PRIMARY KEY AUTOINCREMENT,
        shift_id TEXT NOT NULL UNIQUE REFERENCES shifts(shift_id),
        snapshot TEXT NOT NULL
    )''')


def store_report(db, shift_id, items):
    cursor = db.execute('INSERT INTO shift_reports(shift_id, snapshot) VALUES (?, ?)',
                        (shift_id, json.dumps(items, ensure_ascii=True, sort_keys=True)))
    return report(db, cursor.lastrowid)


def report(db, report_id):
    row = db.execute('SELECT * FROM shift_reports WHERE report_id = ?', (report_id,)).fetchone()
    if row is None:
        raise BusinessError('unknown_report', 404)
    return ShiftReport(report_id, row['shift_id'], tuple(json.loads(row['snapshot'])))
