from dataclasses import asdict

from layout.preview import preview
from proof.provenance import ExhibitSource, capture_origins
from proof.revisions import FrozenLine, store_revision
from protocol import BusinessError


def freeze(db, draft):
    result = preview(db, draft.sign_id, draft.profile_id, draft.body)
    if not result.valid:
        raise BusinessError('invalid_proof', 422, asdict(result))
    origins = capture_origins(draft.body, result.lines)
    lines = tuple(FrozenLine(line.slot, line.text, origin)
                  for line, origin in zip(result.lines, origins, strict=True))
    return store_revision(db, draft.sign_id, draft.profile_id,
                          ExhibitSource(draft.source_id, draft.source_note), lines)
