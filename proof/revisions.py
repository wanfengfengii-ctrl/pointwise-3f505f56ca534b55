from dataclasses import dataclass

from proof.provenance import ExhibitSource, LineOrigin


@dataclass(frozen=True)
class FrozenLine:
    slot: int
    text: str
    origin: LineOrigin


@dataclass(frozen=True)
class FrozenRevision:
    revision_id: int
    sign_id: str
    profile_id: str
    source: ExhibitSource
    lines: tuple[FrozenLine, ...]


def create_revisions(db):
    db.execute('''CREATE TABLE IF NOT EXISTS revisions (
        revision_id INTEGER PRIMARY KEY AUTOINCREMENT,
        sign_id TEXT NOT NULL REFERENCES signs(sign_id),
        profile_id TEXT NOT NULL REFERENCES profiles(profile_id),
        source_id TEXT NOT NULL,
        source_note TEXT NOT NULL
    )''')
    db.execute('''CREATE TABLE IF NOT EXISTS revision_lines (
        revision_id INTEGER NOT NULL REFERENCES revisions(revision_id),
        slot INTEGER NOT NULL,
        text TEXT NOT NULL,
        entry INTEGER NOT NULL,
        source_start INTEGER NOT NULL,
        source_end INTEGER NOT NULL,
        original TEXT NOT NULL,
        PRIMARY KEY(revision_id, slot)
    )''')


def store_revision(db, sign_id, profile_id, source, lines):
    revision_id = db.execute('''INSERT INTO revisions(sign_id, profile_id, source_id, source_note)
        VALUES (?, ?, ?, ?)''', (sign_id, profile_id, source.source_id, source.source_note)).lastrowid
    db.executemany('''INSERT INTO revision_lines
        (revision_id, slot, text, entry, source_start, source_end, original)
        VALUES (?, ?, ?, ?, ?, ?, ?)''',
        ((revision_id, line.slot, line.text, line.origin.entry, line.origin.start,
          line.origin.end, line.origin.original) for line in lines))
    return FrozenRevision(revision_id, sign_id, profile_id, source, tuple(lines))


def read_revision(db, revision_id):
    row = db.execute('SELECT * FROM revisions WHERE revision_id = ?', (revision_id,)).fetchone()
    if row is None:
        return None
    lines = db.execute('''SELECT * FROM revision_lines WHERE revision_id = ? ORDER BY slot''',
                       (revision_id,))
    return FrozenRevision(
        revision_id, row['sign_id'], row['profile_id'],
        ExhibitSource(row['source_id'], row['source_note']),
        tuple(FrozenLine(line['slot'], line['text'], LineOrigin(
            line['entry'], line['source_start'], line['source_end'], line['original']))
              for line in lines),
    )
