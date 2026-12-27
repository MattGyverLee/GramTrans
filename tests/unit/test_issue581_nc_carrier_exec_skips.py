"""Issue #581: natural_classes_execute_action Carrier B reaches exec_skips."""
from __future__ import annotations

from unittest.mock import MagicMock

from gramtrans.Lib import categories
from gramtrans.Lib.models import (
    DroppedItemRecord,
    GrammarCategory,
    SkipReason,
)

from test_categories_phonology import (
    WSM,
    _FakeNCSegments,
    _build_nc_execute_context,
    _ctx,
    _fake_sys_guid,
    _restore_lcm,
    _restore_sys_guid,
    _stub_lcm_nc_imports,
)


def _run_carrier_failure(monkeypatch, *, dropped, ctx_overrides, nc_guid: str,
                         carrier_side_effect):
    monkeypatch.setattr(categories, "_guid_str_from",
                        lambda obj: getattr(obj, "guid", ""))
    src_nc = _FakeNCSegments(nc_guid, [])
    source, target, tgt_nc = _build_nc_execute_context(src_nc, [], [])

    action = MagicMock()
    action.source_guid = nc_guid
    ctx = _ctx(source, target)
    object.__setattr__(ctx, "_dropped", dropped)
    for key, val in ctx_overrides.items():
        object.__setattr__(ctx, key, val)

    monkeypatch.setattr(
        "gramtrans.Lib.residue.apply_carrier_b",
        MagicMock(side_effect=carrier_side_effect),
    )

    orig_sys = _fake_sys_guid(None)
    orig_lcm, _ = _stub_lcm_nc_imports(None)
    try:
        result = categories.natural_classes_execute_action(
            action, ctx, WSM, "test-tag",
        )
    finally:
        _restore_sys_guid(orig_sys)
        _restore_lcm(orig_lcm)
    assert result is tgt_nc


def test_nc_carrier_b_failure_reaches_exec_skips_when_dropped_none(monkeypatch):
    nc_guid = "nc-carrier-581a"
    exec_skips: list = []
    _run_carrier_failure(
        monkeypatch,
        dropped=None,
        ctx_overrides={"_exec_skips": exec_skips},
        nc_guid=nc_guid,
        carrier_side_effect=RuntimeError("stamp failed"),
    )
    assert len(exec_skips) == 1
    skip = exec_skips[0]
    assert skip.category == GrammarCategory.NATURAL_CLASSES
    assert skip.source_guid == nc_guid
    assert skip.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert "ImportResidue" in skip.detail
    assert "Carrier B" in skip.detail


def test_nc_carrier_b_failure_still_uses_dropped_list(monkeypatch):
    nc_guid = "nc-carrier-581b"
    dropped: list = []
    _run_carrier_failure(
        monkeypatch,
        dropped=dropped,
        ctx_overrides={},
        nc_guid=nc_guid,
        carrier_side_effect=ValueError("no description write"),
    )
    assert len(dropped) == 1
    rec = dropped[0]
    assert isinstance(rec, DroppedItemRecord)
    assert rec.field_name == "ImportResidue"
    assert rec.owner_kind == "PhNCSegments"
    assert "Carrier B" in rec.reason