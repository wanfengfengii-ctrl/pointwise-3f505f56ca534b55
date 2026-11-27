from dataclasses import dataclass


@dataclass(frozen=True)
class WrappedLine:
    slot: int
    text: str
    cells: int
    entry: int
    start: int
    end: int


def wrap_body(body, width):
    if width <= 0:
        raise ValueError('width must be positive')
    lines = []
    for entry, original in enumerate(body):
        offset = 0
        for piece in original.splitlines(keepends=True):
            segment = piece.splitlines()[0]
            if segment.strip():
                for start in range(0, len(segment), width):
                    text = segment[start:start + width]
                    lines.append(WrappedLine(len(lines), text, len(text), entry,
                                             offset + start, offset + start + len(text)))
            offset += len(piece)
    return tuple(lines)
