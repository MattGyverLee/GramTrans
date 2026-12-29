"""Issue #884: apply_carrier_b Description set_String read-back."""
from __future__ import annotations

import pytest

from gramtrans.Lib.residue import ImportResidueTag, apply_carrier_b


TAG = ImportResidueTag.make(
    run_id="GT-20261229-005000",
    source_project_name="Ejagham Mini",
    timestamp="2026-12-29T00:50:00",
)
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


def test_carrier_b_silent_set_string_raises_write_failed() -> None:
    obj = _Obj(_SilentSetterMultiString())
    with pytest.raises(RuntimeError, match="WRITE_FAILED"):
        apply_carrier_b(obj, WS, TAG)


def test_carrier_b_confirmed_write_succeeds() -> None:
    obj = _Obj(_WorkingMultiString())
    assert apply_carrier_b(obj, WS, TAG) is True
    expected = f"\n[GT-Tag]: {TAG.serialize()}"
    assert obj.Description.Text == expected