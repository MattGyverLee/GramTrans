"""Issue #871: categories FeatureSpecsOC.Add read-back after silent no-op."""
from __future__ import annotations

from types import SimpleNamespace

from gramtrans.Lib import categories


class _SilentAddList(list):
    """`.Add` no-op: simulates LCM/pythonnet silent collection failure."""

    def Add(self, _item):
        return None


class _Obj:
    def __init__(self, guid: str):
        self.guid = guid
        self.Guid = guid


def test_add_closed_value_fails_on_silent_add_no_op():
    struc = categories._DuckFeatStruc("fs-871")
    struc.FeatureSpecsOC = _SilentAddList()
    feat = _Obj("feat-871")
    val = _Obj("val-871")
    target = SimpleNamespace()

    ok = categories._add_closed_value(
        target, struc, "cv-871", feat, val)

    assert ok is False
    assert len(struc.FeatureSpecsOC) == 0


def test_add_complex_value_returns_none_on_silent_add_no_op():
    struc = categories._DuckFeatStruc("fs-871-cx")
    struc.FeatureSpecsOC = _SilentAddList()
    feat = _Obj("feat-cx")
    target = SimpleNamespace()

    nested = categories._add_complex_value(
        target, struc, "cx-871", feat, "nested-871", None)

    assert nested is None
    assert len(struc.FeatureSpecsOC) == 0