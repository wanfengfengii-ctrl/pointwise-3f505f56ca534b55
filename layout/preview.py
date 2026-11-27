from dataclasses import dataclass

from layout.catalog import get_sign
from layout.profiles import get_profile
from layout.wrap import WrappedLine, wrap_body


@dataclass(frozen=True)
class PreviewResult:
    sign_id: str
    profile_id: str
    width: int | None
    max_lines: int | None
    lines: tuple[WrappedLine, ...]
    diagnostics: tuple[str, ...]

    @property
    def valid(self):
        return not self.diagnostics


def preview(db, sign_id, profile_id, body):
    get_sign(db, sign_id)
    profile = get_profile(db, profile_id)
    if profile is None:
        return PreviewResult(sign_id, profile_id, None, None, (), ('unknown_profile',))
    lines = wrap_body(body, profile.width)
    diagnostics = ()
    if not lines:
        diagnostics = ('empty_body',)
    elif len(lines) > profile.max_lines:
        diagnostics = ('overflow',)
    return PreviewResult(sign_id, profile_id, profile.width, profile.max_lines, lines, diagnostics)
