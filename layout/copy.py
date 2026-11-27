import json
from dataclasses import dataclass

from layout.catalog import get_sign
from protocol import BusinessError, fields, label, strings


@dataclass(frozen=True)
class Draft:
    sign_id: str
    profile_id: str
    body: tuple[str, ...]
    source_id: str
    source_note: str


def supplied_draft(payload):
    sign, profile, body, source, note = fields(
        payload, 'sign_id', 'profile_id', 'body', 'source_id', 'source_note'
    )
    return Draft(label(sign), label(profile), tuple(strings(body)), label(source), label(note))


def create_drafts(db):
    db.execute('''CREATE TABLE IF NOT EXISTS drafts (
        sign_id TEXT PRIMARY KEY REFERENCES signs(sign_id),
        profile_id TEXT NOT NULL,
        body TEXT NOT NULL,
        source_id TEXT NOT NULL,
        source_note TEXT NOT NULL
    )''')


def _values(draft):
    return (draft.sign_id, draft.profile_id, json.dumps(draft.body),
            draft.source_id, draft.source_note)


def read_draft(db, sign_id):
    get_sign(db, sign_id)
    row = db.execute('SELECT * FROM drafts WHERE sign_id = ?', (sign_id,)).fetchone()
    if row is None:
        raise BusinessError('unknown_draft', 404)
    return Draft(row['sign_id'], row['profile_id'], tuple(json.loads(row['body'])),
                 row['source_id'], row['source_note'])


def save_draft(db, draft):
    get_sign(db, draft.sign_id)
    db.execute('''INSERT INTO drafts(sign_id, profile_id, body, source_id, source_note)
        VALUES (?, ?, ?, ?, ?) ON CONFLICT(sign_id) DO UPDATE SET
        profile_id = excluded.profile_id, body = excluded.body,
        source_id = excluded.source_id, source_note = excluded.source_note''', _values(draft))
    return draft


def seed_drafts(db, drafts):
    db.executemany('''INSERT OR IGNORE INTO drafts
        (sign_id, profile_id, body, source_id, source_note) VALUES (?, ?, ?, ?, ?)''',
        (_values(draft) for draft in drafts))
