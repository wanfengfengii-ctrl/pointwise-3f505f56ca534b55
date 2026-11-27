from contextlib import closing
from http.server import ThreadingHTTPServer

from display.acceptance import accept_request, read_acceptance
from display.frame import read_frame, screen
from display.history import writes_for_frame, writes_for_request
from display.refresh import StepDelivery, step
from protocol import BusinessError, JsonHandler, connect, fields, integer, label, strings, transaction


def read_request_evidence(db, request_id):
    accepted = read_acceptance(db, request_id)
    if accepted is None:
        return {'acceptance': None, 'frame': None, 'writes': ()}
    return {'acceptance': accepted, 'frame': read_frame(db, accepted.sign_id),
            'writes': writes_for_request(db, request_id)}


def read_handover_evidence(db, sign_ids):
    evidence = {}
    for sign_id in sign_ids:
        frame = read_frame(db, sign_id)
        evidence[sign_id] = {
            'frame': frame,
            'acceptance': read_acceptance(db, frame.active_request_id),
            'slot_writes': writes_for_frame(db, sign_id),
        }
    return evidence


class DisplayHandler(JsonHandler):
    def route(self, method, path, data):
        with closing(connect(self.server.db_path)) as db:
            with transaction(db, write=method == 'POST' and path in ('/accept', '/step')):
                return self._route(db, method, path, data)

    def _route(self, db, method, path, data):
        match method, path:
            case 'GET', '/screen':
                screen_id, sign_id = fields(data, 'screen_id', 'sign_id')
                return screen(db, label(screen_id), label(sign_id))
            case 'GET', '/evidence':
                request_id, = fields(data, 'request_id')
                return read_request_evidence(db, label(request_id))
            case 'POST', '/accept':
                request, order, sign, revision, target = fields(
                    data, 'request_id', 'order_no', 'sign_id', 'revision_id', 'target'
                )
                target = strings(target)
                if not target or any(not line for line in target):
                    raise BusinessError('invalid_target', 400)
                return accept_request(db, label(request), integer(order), label(sign), integer(revision), target)
            case 'POST', '/step':
                return step(db, StepDelivery.from_payload(data))
            case 'POST', '/handover':
                sign_ids, = fields(data, 'sign_ids')
                return read_handover_evidence(db, [label(sign_id) for sign_id in strings(sign_ids)])
            case _:
                raise BusinessError('unknown_route', 404)


def serve_display(db_path, port=0):
    server = ThreadingHTTPServer(('127.0.0.1', port), DisplayHandler)
    server.db_path = db_path
    return server
