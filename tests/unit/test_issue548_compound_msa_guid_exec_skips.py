"""Issue #548: unreadable owned-MSA source GUID reaches exec_skips when dropped is None."""
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from gramtrans.Lib import categories
from gramtrans.Lib.models import (
    DroppedItemRecord,
    GrammarCategory,
    SkipReason,
)


class _OwnedMsaNoGuid:
    """Source owned MSA present but ICmObject cannot read Guid."""

    PartOfSpeechRA = None


def _run_wire_unreadable_guid(*, dropped, ctx, rule_guid):
    src_rule = SimpleNamespace(
        LeftMsaOA=_OwnedMsaNoGuid(),
        RightMsaOA=None,
        OverridingMsaOA=None,
        LinkerOA=None,
        HeadLast=False,
    )
    new_rule = SimpleNamespace()
    target = SimpleNamespace(Cache=SimpleNamespace())

    lcm = MagicMock()

    def _icm_raises(_obj):
        raise AttributeError("Guid unavailable on owned MSA proxy")

    lcm.ICmObject = _icm_raises

    with patch.dict("sys.modules", {"SIL": lcm, "SIL.LCModel": lcm}):
        categories._wire_compound_msas(
            src_rule, new_rule, "MoEndoCompound", target, target.Cache,
            object(), object(), lcm.ICmObject,
            dropped=dropped, ctx=ctx, rule_guid=rule_guid,
        )


def test_unreadable_owned_msa_guid_reaches_exec_skips_when_dropped_none():
    ctx = SimpleNamespace(_exec_skips=[])
    _run_wire_unreadable_guid(dropped=None, ctx=ctx, rule_guid="compound-guid-1")
    assert len(ctx._exec_skips) == 1
    skip = ctx._exec_skips[0]
    assert skip.category == GrammarCategory.ADHOC_COMPOUND_RULES
    assert skip.source_guid == "compound-guid-1"
    assert skip.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert "LeftMsaOA" in skip.detail
    assert "Guid unavailable" in skip.detail


def test_unreadable_owned_msa_guid_still_uses_dropped_list():
    dropped: list = []
    _run_wire_unreadable_guid(dropped=dropped, ctx=None, rule_guid="compound-guid-2")
    assert len(dropped) == 1
    rec = dropped[0]
    assert isinstance(rec, DroppedItemRecord)
    assert rec.field_name == "LeftMsaOA"
    assert rec.owner_guid == "compound-guid-2"