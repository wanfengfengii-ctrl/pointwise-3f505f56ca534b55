from dataclasses import dataclass

from protocol import BusinessError


@dataclass(frozen=True)
class IssueRequest:
    order_no: int
    request_id: str
    sign_id: str
    revision_id: int


def create_requests(db):
    db.execute('''CREATE TABLE IF NOT EXISTS issue_requests (
        order_no INTEGER PRIMARY KEY AUTOINCREMENT,
        request_id TEXT NOT NULL UNIQUE,
        sign_id TEXT NOT NULL REFERENCES signs(sign_id),
        revision_id INTEGER NOT NULL REFERENCES revisions(revision_id)
    )''')
    db.execute('CREATE INDEX IF NOT EXISTS requests_by_sign ON issue_requests(sign_id, order_no)')


def read_request(db, request_id):
    row = db.execute('SELECT * FROM issue_requests WHERE request_id = ?', (request_id,)).fetchone()
    return None if row is None else IssueRequest(**dict(row))


def register_request(db, request_id, sign_id, revision_id):
    existing = read_request(db, request_id)
    if existing is not None:
        if (existing.sign_id, existing.revision_id) != (sign_id, revision_id):
            raise BusinessError('request_conflict', 409)
        return existing
    cursor = db.execute('''INSERT INTO issue_requests(request_id, sign_id, revision_id)
        VALUES (?, ?, ?)''', (request_id, sign_id, revision_id))
    return IssueRequest(cursor.lastrowid, request_id, sign_id, revision_id)


def requests_for_sign(db, sign_id):
    rows = db.execute('SELECT * FROM issue_requests WHERE sign_id = ? ORDER BY order_no', (sign_id,))
    return tuple(IssueRequest(**dict(row)) for row in rows)
