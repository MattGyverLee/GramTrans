"""Issue #886: restore_residue_history Description set_String read-back."""
from __future__ import annotations

import pytest

from gramtrans.Lib.residue import ImportResidueTag, residue_lines, restore_residue_history

_PRIOR_LINE = "[GT-Tag]: GT|GT-20260101-000000|Src|2026-01-01T00:00:00"
WS = "ws-handle"


class _SilentSetterMultiString:
    def __init__(self, initial_text: str = "") -> None:
        self._text = initial_text

    def get_String(self, ws):  # noqa: N802
        return self

    @property
    def Text(self) -> str:
        return self._text

    def set_String(self, ws, value: str) -> None:  # noqa: N802
        pass  # silent no-op


class _WorkingMultiString(_SilentSetterMultiString):
    def set_String(self, ws, value: str) -> None:  # noqa: N802
        self._text = value


class _Obj:
    def __init__(self, ms) -> None:
        self.Description = ms


def test_restore_history_silent_set_string_raises_write_failed() -> None:
    obj = _Obj(_SilentSetterMultiString("new body"))
    with pytest.raises(RuntimeError, match="WRITE_FAILED"):
        restore_residue_history(obj, WS, [_PRIOR_LINE])


def test_restore_history_confirmed_write_appends_prior_lines() -> None:
    obj = _Obj(_WorkingMultiString("new body"))
    restore_residue_history(obj, WS, [_PRIOR_LINE])
    assert obj.Description.Text == f"new body\n\n{_PRIOR_LINE}"
    assert residue_lines(obj.Description.Text) == [_PRIOR_LINE]