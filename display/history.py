from dataclasses import dataclass


@dataclass(frozen=True)
class VisibleWrite:
    visible_id: str
    command_id: str
    request_id: str
    sign_id: str
    revision_id: int
    slot: int
    text: str | None
    sequence: int


def create_history(db):
    db.execute('''CREATE TABLE IF NOT EXISTS visible_writes (
        visible_id TEXT PRIMARY KEY,
        command_id TEXT NOT NULL,
        request_id TEXT NOT NULL REFERENCES accepted_targets(request_id),
        sign_id TEXT NOT NULL REFERENCES display_state(sign_id),
        revision_id INTEGER NOT NULL,
        slot INTEGER NOT NULL,
        text TEXT,
        sequence INTEGER NOT NULL,
        UNIQUE(sign_id, sequence)
    )''')
    db.execute('CREATE INDEX IF NOT EXISTS writes_by_command ON visible_writes(command_id)')
    db.execute('CREATE INDEX IF NOT EXISTS writes_by_request ON visible_writes(request_id, sequence)')


def find_write(db, command_id):
    row = db.execute('''SELECT * FROM visible_writes WHERE command_id = ? ORDER BY sequence LIMIT 1''',
                     (command_id,)).fetchone()
    return None if row is None else VisibleWrite(**dict(row))


def record_write(db, write):
    db.execute('''INSERT INTO visible_writes
        (visible_id, command_id, request_id, sign_id, revision_id, slot, text, sequence)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)''', (write.visible_id, write.command_id, write.request_id,
        write.sign_id, write.revision_id, write.slot, write.text, write.sequence))
    return write


def writes_for_request(db, request_id):
    rows = db.execute('SELECT * FROM visible_writes WHERE request_id = ? ORDER BY sequence', (request_id,))
    return tuple(VisibleWrite(**dict(row)) for row in rows)


def writes_for_frame(db, sign_id):
    rows = db.execute('''SELECT w.* FROM display_slots AS s JOIN visible_writes AS w USING(visible_id)
        WHERE s.sign_id = ? ORDER BY s.slot''', (sign_id,))
    return tuple(VisibleWrite(**dict(row)) for row in rows)
