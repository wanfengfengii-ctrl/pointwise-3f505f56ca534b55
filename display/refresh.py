from dataclasses import dataclass

from display.acceptance import mark_complete, read_acceptance
from display.frame import apply_slot, read_frame
from display.history import VisibleWrite, find_write, record_write
from protocol import BusinessError, fields, integer, label


@dataclass(frozen=True)
class StepDelivery:
    command_id: str
    request_id: str
    sign_id: str
    revision_id: int
    slot: int
    text: str | None

    @classmethod
    def from_payload(cls, payload):
        command, request, sign, revision, slot, text = fields(
            payload, 'command_id', 'request_id', 'sign_id', 'revision_id', 'slot', 'text'
        )
        if text is not None and not isinstance(text, str):
            raise BusinessError('invalid_slot_text', 400)
        return cls(label(command), label(request), label(sign), integer(revision), integer(slot, 0), text)


def step(db, delivery):
    if delivery.command_id != f'{delivery.request_id}:{delivery.slot}':
        raise BusinessError('invalid_command_id', 409)
    previous = find_write(db, delivery.command_id)
    if previous is not None:
        if (previous.request_id, previous.sign_id, previous.revision_id, previous.slot, previous.text) != (
            delivery.request_id, delivery.sign_id, delivery.revision_id, delivery.slot, delivery.text
        ):
            raise BusinessError('step_conflict', 409)
        return previous
    accepted = read_acceptance(db, delivery.request_id)
    if accepted is None:
        raise BusinessError('unaccepted_step', 409)
    if (accepted.sign_id, accepted.revision_id) != (delivery.sign_id, delivery.revision_id):
        raise BusinessError('step_conflict', 409)
    frame = read_frame(db, delivery.sign_id)
    if frame.active_request_id != delivery.request_id or accepted.status != 'pending':
        raise BusinessError('stale_step', 409)
    if delivery.slot < len(accepted.target):
        if accepted.target[delivery.slot] != delivery.text:
            raise BusinessError('invalid_slot_text', 409)
    elif delivery.text is not None or not any(line.slot == delivery.slot for line in frame.slots):
        raise BusinessError('invalid_clear', 409)
    sequence, visible_id = apply_slot(db, frame, delivery.slot, delivery.text)
    result = record_write(db, VisibleWrite(visible_id, delivery.command_id, delivery.request_id,
                                         delivery.sign_id, delivery.revision_id, delivery.slot,
                                         delivery.text, sequence))
    mark_complete(db, accepted, read_frame(db, delivery.sign_id))
    return result
