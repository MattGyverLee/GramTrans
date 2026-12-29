"""Issue #882: LiftResidue multistring write must read-back after silent no-op."""

from __future__ import annotations

from gramtrans.Lib.residue import ImportResidueTag, apply_carrier_a

TAG = ImportResidueTag(
    prefix="GT", run_id="GT-20200101-000000",
    source_project_name="proj", timestamp="2020-01-01T00:00:00")


class _SilentMultiLift:
    def set_String(self, _ws, _value):  # noqa: N802
        return None

    def get_String(self, _ws):
        return None


class _StoringMultiLift:
    def __init__(self) -> None:
        self.calls: list = []

    def set_String(self, ws, value):  # noqa: N802
        self.calls.append((ws, value))

    def get_String(self, ws):
        for ws_arg, val in reversed(self.calls):
            if ws_arg == ws:
                return val
        return None


class _ObjSilent:
    def __init__(self) -> None:
        self.LiftResidue = _SilentMultiLift()


class _ObjStoring:
    def __init__(self) -> None:
        self.LiftResidue = _StoringMultiLift()


def test_silent_set_string_no_op_returns_false():
    obj = _ObjSilent()
    assert apply_carrier_a(obj, "en", TAG) is False


def test_storing_set_string_still_returns_true():
    obj = _ObjStoring()
    assert apply_carrier_a(obj, "en", TAG) is True
    assert len(obj.LiftResidue.calls) == 1
    assert obj.LiftResidue.calls[0][1] == TAG.serialize()



def test_silent_unicode_lift_residue_setattr_returns_false():
    # Same-conversion sibling site: unicode LiftResidue setattr path
    # likewise returns False (Carrier-B fallback) when unverified.
    class _SilentUnicodeObj:
        def __init__(self):
            self._lift = ""

        @property
        def LiftResidue(self):
            return self._lift

        @LiftResidue.setter
        def LiftResidue(self, value):
            del value  # stores nothing

    assert apply_carrier_a(_SilentUnicodeObj(), "en", TAG) is False
