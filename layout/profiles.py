from dataclasses import dataclass


@dataclass(frozen=True)
class ScreenProfile:
    profile_id: str
    width: int
    max_lines: int


def create_profiles(db):
    db.execute('''CREATE TABLE IF NOT EXISTS profiles (
        profile_id TEXT PRIMARY KEY,
        width INTEGER NOT NULL CHECK(width > 0),
        max_lines INTEGER NOT NULL CHECK(max_lines > 0)
    )''')


def seed_profiles(db, profiles):
    db.executemany(
        'INSERT OR IGNORE INTO profiles(profile_id, width, max_lines) VALUES (?, ?, ?)',
        ((profile.profile_id, profile.width, profile.max_lines) for profile in profiles),
    )


def get_profile(db, profile_id):
    row = db.execute('SELECT * FROM profiles WHERE profile_id = ?', (profile_id,)).fetchone()
    return None if row is None else ScreenProfile(**dict(row))
