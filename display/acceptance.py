import json
from dataclasses import dataclass

from display.frame import frame_matches, read_frame
from protocol import BusinessError


@dataclass(frozen=True)
class CompletionEvidence:
    request_id: str
    sign_id: str
    revision_id: int
    sequence: int


@dataclass(frozen=True)
class AcceptedTarget:
    request_id: str
    order_no: int
    sign_id: str
    revision_id: int
    target: tuple[str, ...]
    status: str
    superseded_by: str | None
    completion: CompletionEvidence | None


def create_acceptances(db):
    db.execute('''CREATE TABLE IF NOT EXISTS accepted_targets (
        request_id TEXT PRIMARY KEY,
        order_no INTEGER NOT NULL UNIQUE,
        sign_id TEXT NOT NULL REFERENCES display_state(sign_id),
        revision_id INTEGER NOT NULL,
        target TEXT NOT NULL,
        status TEXT NOT NULL CHECK(status IN ('pending', 'completed', 'superseded')),
        superseded_by TEXT REFERENCES accepted_targets(request_id),
        completion_sequence INTEGER
    )''')


def read_acceptance(db, request_id):
    row = db.execute('SELECT * FROM accepted_targets WHERE request_id = ?', (request_id,)).fetchone()
    if row is None:
        return None
    completion = None
    if row['completion_sequence'] is not None:
        completion = CompletionEvidence(request_id, row['sign_id'], row['revision_id'],
                                        row['completion_sequence'])
    return AcceptedTarget(request_id, row['order_no'], row['sign_id'], row['revision_id'],
                          tuple(json.loads(row['target'])), row['status'], row['superseded_by'], completion)


def mark_complete(db, accepted, frame):
    if (accepted.status == 'pending' and frame.sign_id == accepted.sign_id
        and frame.active_request_id == accepted.request_id and frame_matches(frame, accepted.target)):
        db.execute('''UPDATE accepted_targets SET status = 'completed', completion_sequence = ?
            WHERE request_id = ?''', (frame.sequence, accepted.request_id))
    return read_acceptance(db, accepted.request_id)


def accept_request(db, request_id, order_no, sign_id, revision_id, target):
    target = tuple(target)
    existing = read_acceptance(db, request_id)
    if existing is not None:
        if (existing.order_no, existing.sign_id, existing.revision_id, existing.target) != (
            order_no, sign_id, revision_id, target
        ):
            raise BusinessError('acceptance_conflict', 409)
        return existing
    if db.execute('SELECT 1 FROM accepted_targets WHERE order_no = ?', (order_no,)).fetchone():
        raise BusinessError('acceptance_conflict', 409)
    frame = read_frame(db, sign_id)
    active = read_acceptance(db, frame.active_request_id)
    overtaken = active is not None and active.order_no > order_no
    status = 'superseded' if overtaken else 'pending'
    db.execute('''INSERT INTO accepted_targets
        (request_id, order_no, sign_id, revision_id, target, status, superseded_by)
        VALUES (?, ?, ?, ?, ?, ?, ?)''',
        (request_id, order_no, sign_id, revision_id, json.dumps(target), status,
         active.request_id if overtaken else None))
    accepted = read_acceptance(db, request_id)
    if overtaken:
        return accepted
    if active is not None and active.status == 'pending':
        db.execute('''UPDATE accepted_targets SET status = 'superseded', superseded_by = ?
            WHERE request_id = ?''', (request_id, active.request_id))
    db.execute('UPDATE display_state SET active_request_id = ? WHERE sign_id = ?', (request_id, sign_id))
    return mark_complete(db, accepted, read_frame(db, sign_id))
