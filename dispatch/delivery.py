from protocol import TransportError, request_json


class DeliveryUnavailable(Exception):
    pass


class DisplayClient:
    def __init__(self, base_url):
        self.base_url = base_url

    def _send(self, method, path, *, data=None, query=None):
        try:
            return request_json(self.base_url, method, path, data=data, query=query)
        except TransportError as error:
            raise DeliveryUnavailable(str(error)) from error

    def accept_target(self, request, revision):
        return self._send('POST', '/accept', data={
            'request_id': request.request_id,
            'order_no': request.order_no,
            'sign_id': request.sign_id,
            'revision_id': request.revision_id,
            'target': [line.text for line in revision.lines],
        })

    def submit_step(self, delivery):
        return self._send('POST', '/step', data=delivery)

    def read_screen(self, screen_id, sign_id):
        return self._send('GET', '/screen', query={'screen_id': screen_id, 'sign_id': sign_id})

    def read_request_evidence(self, request_id):
        return self._send('GET', '/evidence', query={'request_id': request_id})

    def read_handover_evidence(self, sign_ids):
        return self._send('POST', '/handover', data={'sign_ids': list(sign_ids)})
