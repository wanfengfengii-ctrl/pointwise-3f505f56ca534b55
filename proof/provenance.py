from dataclasses import dataclass


@dataclass(frozen=True)
class ExhibitSource:
    source_id: str
    source_note: str


@dataclass(frozen=True)
class LineOrigin:
    entry: int
    start: int
    end: int
    original: str


def capture_origins(body, lines):
    return tuple(LineOrigin(line.entry, line.start, line.end,
                            body[line.entry][line.start:line.end]) for line in lines)
