from dataclasses import asdict, dataclass

from dispatch.delivery import DeliveryUnavailable
from dispatch.reconcile import lookup
from dispatch.requests import requests_for_sign
from proof.retrieval import get_revision_for_sign


@dataclass(frozen=True)
class ChecklistItem:
    sign_id: str
    reason: str | None
    snapshot: dict | None = None


def _ready_item(db, sign_id, observed, receipts):
    frame = observed['frame']
    accepted = observed['acceptance']
    if accepted is None or accepted['completion'] is None:
        return ChecklistItem(sign_id, 'missing_completion')
    receipt = receipts.get(frame['active_request_id'])
    if (receipt is None or receipt.status != 'completed' or receipt.completion != accepted['completion']
        or receipt.completion['sequence'] != frame['sequence']):
        return ChecklistItem(sign_id, 'missing_completion')
    revision = get_revision_for_sign(db, sign_id, receipt.revision_id)
    visible = [(line['slot'], line['text']) for line in frame['slots']]
    if visible != [(line.slot, line.text) for line in revision.lines]:
        return ChecklistItem(sign_id, 'frame_mismatch')
    writes = {write['visible_id']: write for write in observed['slot_writes']}
    slot_origins = []
    for line in frame['slots']:
        write = writes.get(line['visible_id'])
        if (write is None or write['sign_id'] != sign_id or write['slot'] != line['slot']
            or write['text'] != line['text'] or write['sequence'] > frame['sequence']):
            return ChecklistItem(sign_id, 'missing_slot_evidence')
        original = get_revision_for_sign(db, sign_id, write['revision_id'])
        if line['slot'] >= len(original.lines) or original.lines[line['slot']].text != line['text']:
            return ChecklistItem(sign_id, 'missing_slot_evidence')
        slot_origins.append({'write': write, 'source': asdict(original.source),
                             'origin': asdict(original.lines[line['slot']].origin)})
    return ChecklistItem(sign_id, None, {
        'sign_id': sign_id, 'frame': frame, 'revision': asdict(revision),
        'completion': receipt.completion, 'request_writes': receipt.writes,
        'slot_origins': slot_origins,
    })


def collect_checklist(db, client, shift):
    receipts_by_sign = {}
    missing = {}
    for sign_id in shift.sign_ids:
        requests = requests_for_sign(db, sign_id)
        receipts = {request.request_id: lookup(db, client, request.request_id) for request in requests}
        if not receipts:
            missing[sign_id] = 'unissued'
        elif any(receipt.status == 'pending' for receipt in receipts.values()):
            missing[sign_id] = 'pending_issue'
        receipts_by_sign[sign_id] = receipts
    ready_signs = [sign_id for sign_id in shift.sign_ids if sign_id not in missing]
    try:
        evidence = client.read_handover_evidence(ready_signs) if ready_signs else {}
    except DeliveryUnavailable:
        evidence = {}
        missing.update((sign_id, 'display_unavailable') for sign_id in ready_signs)
    return tuple(ChecklistItem(sign_id, missing[sign_id]) if sign_id in missing
                 else _ready_item(db, sign_id, evidence[sign_id], receipts_by_sign[sign_id])
                 for sign_id in shift.sign_ids)
