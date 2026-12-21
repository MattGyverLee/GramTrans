"""Issue #544: unresolved compound LinkerOA reaches exec_skips when dropped is None."""
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from gramtrans.Lib import categories
from gramtrans.Lib.models import (
    DroppedItemRecord,
    GrammarCategory,
    SkipReason,
)


class _FakeLinker:
    def __init__(self, guid: str) -> None:
        self.Guid = guid
        self.guid = guid.lower()


def _run_wire_linker(*, dropped, ctx, rule_guid, class_name="MoEndoCompound"):
    src_rule = SimpleNamespace(
        LeftMsaOA=None,
        RightMsaOA=None,
        OverridingMsaOA=None,
        HeadLast=False,
        LinkerOA=_FakeLinker("linker-aa-01"),
    )
    new_rule = SimpleNamespace()
    target = SimpleNamespace(Cache=SimpleNamespace())
    lcm = MagicMock()
    lcm.ICmObject = lambda x: x

    class _DotNetGuid:
        @staticmethod
        def Parse(s):
            return s

    system_mod = SimpleNamespace(
        Guid=SimpleNamespace(Parse=_DotNetGuid.Parse),
    )

    def _empty_allomorphs(_project):
        return iter(())

    with patch.dict(
        "sys.modules",
        {"SIL": lcm, "SIL.LCModel": lcm, "System": system_mod},
    ), patch.object(categories, "_iter_all_allomorphs", _empty_allomorphs):
        categories._wire_compound_msas(
            src_rule, new_rule, class_name, target, target.Cache,
            object(), object(), lcm.ICmObject,
            dropped=dropped, ctx=ctx, rule_guid=rule_guid,
        )


def test_unresolved_linker_reaches_exec_skips_when_dropped_none():
    ctx = SimpleNamespace(_exec_skips=[])
    _run_wire_linker(dropped=None, ctx=ctx, rule_guid="compound-link-1")
    assert len(ctx._exec_skips) == 1
    skip = ctx._exec_skips[0]
    assert skip.category == GrammarCategory.ADHOC_COMPOUND_RULES
    assert skip.source_guid == "compound-link-1"
    assert skip.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert "LinkerOA" in skip.detail
    assert "linker-aa-01" in skip.detail


def test_unresolved_linker_still_uses_dropped_list():
    dropped: list = []
    _run_wire_linker(
        dropped=dropped, ctx=None, rule_guid="compound-link-2",
        class_name="MoExoCompound",
    )
    assert len(dropped) == 1
    rec = dropped[0]
    assert isinstance(rec, DroppedItemRecord)
    assert rec.field_name == "LinkerOA"
    assert rec.owner_guid == "compound-link-2"
    assert rec.item_guid == "linker-aa-01"