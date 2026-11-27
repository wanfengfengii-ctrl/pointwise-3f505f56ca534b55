from dataclasses import dataclass

from protocol import BusinessError


@dataclass(frozen=True)
class Sign:
    sign_id: str
    screen_id: str
    name: str


def create_catalog(db):
    db.execute('''CREATE TABLE IF NOT EXISTS signs (
        sign_id TEXT PRIMARY KEY,
        screen_id TEXT NOT NULL,
        name TEXT NOT NULL
    )''')


def seed_signs(db, signs):
    db.executemany(
        'INSERT OR IGNORE INTO signs(sign_id, screen_id, name) VALUES (?, ?, ?)',
        ((sign.sign_id, sign.screen_id, sign.name) for sign in signs),
    )


def get_sign(db, sign_id):
    row = db.execute('SELECT * FROM signs WHERE sign_id = ?', (sign_id,)).fetchone()
    if row is None:
        raise BusinessError('unknown_sign', 404)
    return Sign(**dict(row))
