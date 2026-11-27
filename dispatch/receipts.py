import json
from dataclasses import dataclass

from dispatch.requests import IssueRequest


@dataclass(frozen=True)
class IssueReceipt:
    request_id: str
    sign_id: str
    revision_id: int
    status: str
    writes: tuple[dict, ...] = ()
    completion: dict | None = None
    superseded_by: str | None = None


def create_receipts(db):
    db.execute('''CREATE TABLE IF NOT EXISTS issue_receipts (
        request_id TEXT PRIMARY KEY REFERENCES issue_requests(request_id),
        status TEXT NOT NULL CHECK(status IN ('pending', 'completed', 'superseded')),
        body TEXT NOT NULL
    )''')


def pending(request: IssueRequest):
    return IssueReceipt(request.request_id, request.sign_id, request.revision_id, 'pending')


def save_receipt(db, receipt):
    db.execute('''INSERT INTO issue_receipts(request_id, status, body) VALUES (?, ?, ?)
        ON CONFLICT(request_id) DO UPDATE SET status = excluded.status, body = excluded.body
        WHERE issue_receipts.status = 'pending' ''',
        (receipt.request_id, receipt.status, json.dumps({
            'writes': receipt.writes, 'completion': receipt.completion,
            'superseded_by': receipt.superseded_by,
        })))
    return read_receipt(db, receipt.request_id)


def read_receipt(db, request_id):
    row = db.execute('''SELECT req.sign_id, req.revision_id, res.status, res.body
        FROM issue_receipts AS res JOIN issue_requests AS req USING(request_id)
        WHERE request_id = ?''', (request_id,)).fetchone()
    if row is None:
        return None
    body = json.loads(row['body'])
    return IssueReceipt(request_id, row['sign_id'], row['revision_id'], row['status'],
                        tuple(body['writes']), body['completion'], body['superseded_by'])
