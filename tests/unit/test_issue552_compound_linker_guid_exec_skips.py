"""Issue #552: unreadable compound LinkerOA GUID reaches exec_skips when dropped is None."""
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from gramtrans.Lib import categories
from gramtrans.Lib.models import (
    DroppedItemRecord,
    GrammarCategory,
    SkipReason,
)


class _FakeLinkerNoGuid:
    """Source linker present but ICmObject cannot read Guid."""


def _run_wire_unreadable_linker_guid(*, dropped, ctx, rule_guid, class_name="MoEndoCompound"):
    src_rule = SimpleNamespace(
        LeftMsaOA=None,
        RightMsaOA=None,
        OverridingMsaOA=None,
        HeadLast=False,
        LinkerOA=_FakeLinkerNoGuid(),
    )
    new_rule = SimpleNamespace()
    target = SimpleNamespace(Cache=SimpleNamespace())
    lcm = MagicMock()

    def _icm_raises(_obj):
        raise AttributeError("Guid unavailable on linker proxy")

    lcm.ICmObject = _icm_raises

    with patch.dict("sys.modules", {"SIL": lcm, "SIL.LCModel": lcm}):
        categories._wire_compound_msas(
            src_rule, new_rule, class_name, target, target.Cache,
            object(), object(), lcm.ICmObject,
            dropped=dropped, ctx=ctx, rule_guid=rule_guid,
        )


def test_unreadable_linker_guid_reaches_exec_skips_when_dropped_none():
    ctx = SimpleNamespace(_exec_skips=[])
    _run_wire_unreadable_linker_guid(
        dropped=None, ctx=ctx, rule_guid="compound-linker-guid-1",
    )
    assert len(ctx._exec_skips) == 1
    skip = ctx._exec_skips[0]
    assert skip.category == GrammarCategory.ADHOC_COMPOUND_RULES
    assert skip.source_guid == "compound-linker-guid-1"
    assert skip.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert "LinkerOA" in skip.detail
    assert "Guid unavailable" in skip.detail


def test_unreadable_linker_guid_still_uses_dropped_list():
    dropped: list = []
    _run_wire_unreadable_linker_guid(
        dropped=dropped,
        ctx=None,
        rule_guid="compound-linker-guid-2",
        class_name="MoExoCompound",
    )
    assert len(dropped) == 1
    rec = dropped[0]
    assert isinstance(rec, DroppedItemRecord)
    assert rec.field_name == "LinkerOA"
    assert rec.owner_guid == "compound-linker-guid-2"