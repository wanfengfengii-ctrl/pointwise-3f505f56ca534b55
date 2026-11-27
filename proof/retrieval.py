from proof.revisions import read_revision
from protocol import BusinessError


def get_revision(db, revision_id):
    revision = read_revision(db, revision_id)
    if revision is None:
        raise BusinessError('unknown_revision', 404)
    return revision


def get_revision_for_sign(db, sign_id, revision_id):
    revision = get_revision(db, revision_id)
    if revision.sign_id != sign_id:
        raise BusinessError('revision_scope', 409)
    return revision
