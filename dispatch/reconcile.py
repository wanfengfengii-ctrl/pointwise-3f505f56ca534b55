from dispatch.delivery import DeliveryUnavailable
from dispatch.receipts import IssueReceipt, pending, read_receipt, save_receipt
from dispatch.requests import read_request, register_request
from layout.catalog import get_sign
from proof.retrieval import get_revision_for_sign
from protocol import BusinessError, transaction


def _require_request(db, request_id):
    request = read_request(db, request_id)
    if request is None:
        raise BusinessError('unknown_request', 404)
    return request


def _receipt(db, request):
    return read_receipt(db, request.request_id) or pending(request)


def _observe(db, request, evidence):
    accepted = evidence['acceptance']
    if accepted is None:
        return _receipt(db, request)
    target_identity = (accepted['request_id'], accepted['sign_id'],
                       accepted['revision_id'], accepted['order_no'])
    if target_identity != (request.request_id, request.sign_id, request.revision_id, request.order_no):
        raise BusinessError('evidence_mismatch', 502)
    completion = accepted['completion']
    if accepted['status'] == 'completed' and (
        completion is None or completion['request_id'] != request.request_id
        or completion['revision_id'] != request.revision_id
        or completion['sign_id'] != request.sign_id
    ):
        raise BusinessError('evidence_mismatch', 502)
    receipt = IssueReceipt(request.request_id, request.sign_id, request.revision_id,
                           accepted['status'], tuple(evidence['writes']), completion,
                           accepted['superseded_by'])
    return save_receipt(db, receipt)


def issue(db, client, request_id, sign_id, revision_id):
    with transaction(db, write=True):
        if read_request(db, request_id) is None:
            get_sign(db, sign_id)
            get_revision_for_sign(db, sign_id, revision_id)
        request = register_request(db, request_id, sign_id, revision_id)
        cached = _receipt(db, request)
        if cached.status != 'pending':
            return cached
        revision = get_revision_for_sign(db, sign_id, revision_id)
    try:
        client.accept_target(request, revision)
    except DeliveryUnavailable:
        return _receipt(db, request)
    with transaction(db, write=True):
        return lookup(db, client, request_id)


def lookup(db, client, request_id):
    request = _require_request(db, request_id)
    cached = _receipt(db, request)
    if cached.status != 'pending':
        return cached
    try:
        evidence = client.read_request_evidence(request_id)
    except DeliveryUnavailable:
        return cached
    return _observe(db, request, evidence)


def prepare_step(db, client, request_id):
    request = _require_request(db, request_id)
    cached = _receipt(db, request)
    if cached.status != 'pending':
        return {'status': cached.status, 'delivery': None}
    try:
        evidence = client.read_request_evidence(request_id)
    except DeliveryUnavailable:
        return {'status': 'pending', 'delivery': None}
    receipt = _observe(db, request, evidence)
    frame = evidence['frame']
    if receipt.status != 'pending' or frame is None or frame['active_request_id'] != request_id:
        return {'status': receipt.status, 'delivery': None}
    revision = get_revision_for_sign(db, request.sign_id, request.revision_id)
    wanted = {line.slot: line.text for line in revision.lines}
    visible = {line['slot']: line['text'] for line in frame['slots']}
    for slot in sorted(wanted.keys() | visible.keys()):
        if wanted.get(slot) != visible.get(slot):
            return {'status': 'pending', 'delivery': {
                'command_id': f'{request_id}:{slot}', 'request_id': request_id,
                'sign_id': request.sign_id, 'revision_id': request.revision_id,
                'slot': slot, 'text': wanted.get(slot),
            }}
    return {'status': 'pending', 'delivery': None}
