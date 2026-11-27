from dataclasses import dataclass

from layout.catalog import get_sign
from protocol import BusinessError


@dataclass(frozen=True)
class VisibleSlot:
    slot: int
    text: str
    visible_id: str


@dataclass(frozen=True)
class ScreenFrame:
    screen_id: str
    sign_id: str
    sequence: int
    active_request_id: str | None
    slots: tuple[VisibleSlot, ...]


def create_frames(db):
    db.execute('''CREATE TABLE IF NOT EXISTS display_state (
        sign_id TEXT PRIMARY KEY REFERENCES signs(sign_id),
        sequence INTEGER NOT NULL DEFAULT 0,
        active_request_id TEXT
    )''')
    db.execute('''CREATE TABLE IF NOT EXISTS display_slots (
        sign_id TEXT NOT NULL REFERENCES display_state(sign_id),
        slot INTEGER NOT NULL CHECK(slot >= 0),
        text TEXT NOT NULL,
        visible_id TEXT NOT NULL,
        PRIMARY KEY(sign_id, slot)
    )''')


def seed_frames(db):
    db.execute('INSERT OR IGNORE INTO display_state(sign_id) SELECT sign_id FROM signs')


def read_frame(db, sign_id):
    state = db.execute('''SELECT signs.screen_id, display_state.* FROM display_state
        JOIN signs USING(sign_id) WHERE sign_id = ?''', (sign_id,)).fetchone()
    if state is None:
        raise BusinessError('unknown_sign', 404)
    rows = db.execute('''SELECT slot, text, visible_id FROM display_slots
        WHERE sign_id = ? ORDER BY slot''', (sign_id,))
    return ScreenFrame(state['screen_id'], sign_id, state['sequence'], state['active_request_id'],
                       tuple(VisibleSlot(**dict(row)) for row in rows))


def screen(db, screen_id, sign_id):
    if get_sign(db, sign_id).screen_id != screen_id:
        raise BusinessError('unknown_sign', 404)
    return read_frame(db, sign_id)


def apply_slot(db, frame, slot, text):
    sequence = frame.sequence + 1
    visible_id = f'{frame.sign_id}:{sequence}'
    db.execute('UPDATE display_state SET sequence = ? WHERE sign_id = ?', (sequence, frame.sign_id))
    if text is None:
        db.execute('DELETE FROM display_slots WHERE sign_id = ? AND slot = ?', (frame.sign_id, slot))
    else:
        db.execute('''INSERT INTO display_slots(sign_id, slot, text, visible_id) VALUES (?, ?, ?, ?)
            ON CONFLICT(sign_id, slot) DO UPDATE SET text = excluded.text, visible_id = excluded.visible_id''',
            (frame.sign_id, slot, text, visible_id))
    return sequence, visible_id


def frame_matches(frame, target):
    return tuple((slot.slot, slot.text) for slot in frame.slots) == tuple(enumerate(target))
