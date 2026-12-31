"""Issue #965: same-class different referent must stay not-stale when ClassName is unreadable."""
from __future__ import annotations

import sys
import types

from gramtrans.Lib import categories as c


class _Pos:
    def __init__(self, guid, cls="PartOfSpeech"):
        self.guid = guid
        self.ClassName = cls


class _HiddenClassName:
    """Live LCM shape: static wrapper hides ``ClassName`` on the uncast object."""


def test_same_class_different_guid_not_stale_when_tgt_class_name_unreadable(monkeypatch):
    src = _Pos("p1")
    tgt_ref = _HiddenClassName()
    tgt_ref.guid = "p2"
    other = _Pos("p2")

    class _FakeICmObject:
        def __init__(self, obj):
            self._obj = obj

        @property
        def ClassName(self):
            if self._obj is tgt_ref:
                return "PartOfSpeech"
            return getattr(self._obj, "ClassName", None)

    sil = types.ModuleType("SIL.LCModel")
    sil.ICmObject = _FakeICmObject
    monkeypatch.setitem(sys.modules, "SIL.LCModel", sil)

    outcome, referent = c.classify_ref_repoint(
        src, tgt_ref, {"p1": src, "p2": other})
    assert outcome == c.REPOINT_SKIP_NOT_STALE
    assert referent is None