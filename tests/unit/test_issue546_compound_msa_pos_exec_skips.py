"""Issue #546: unresolved compound owned-MSA POS reaches exec_skips when dropped is None."""
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from gramtrans.Lib import categories
from gramtrans.Lib.models import (
    DroppedItemRecord,
    GrammarCategory,
    SkipReason,
)


class _FakePos:
    def __init__(self, guid: str) -> None:
        self.Guid = guid
        self.guid = guid.lower()


class _FakeOwnedMsa:
    def __init__(self, msa_guid: str, pos_guid: str | None) -> None:
        self.Guid = msa_guid
        self.guid = msa_guid.lower()
        self.PartOfSpeechRA = _FakePos(pos_guid) if pos_guid else None


def _run_wire_left_msa(*, dropped, ctx, rule_guid):
    src_rule = SimpleNamespace(
        LeftMsaOA=_FakeOwnedMsa("msa-left-01", "pos-missing-99"),
        RightMsaOA=None,
        OverridingMsaOA=None,
        LinkerOA=None,
        HeadLast=False,
    )
    new_rule = SimpleNamespace(LeftMsaOA=None)
    created_msa = SimpleNamespace(PartOfSpeechRA=None)

    class _FakeFactory:
        def Create(self, _guid):
            return created_msa

    cache = SimpleNamespace(
        ServiceLocator=SimpleNamespace(
            GetService=lambda _iface: _FakeFactory(),
        ),
    )
    target = SimpleNamespace(Cache=cache)
    lcm = MagicMock()
    lcm.ICmObject = lambda x: x

    class _DotNetGuid:
        @staticmethod
        def Parse(s):
            return s

    system_mod = SimpleNamespace(
        Guid=SimpleNamespace(Parse=_DotNetGuid.Parse),
    )

    with patch.dict(
        "sys.modules",
        {"SIL": lcm, "SIL.LCModel": lcm, "System": system_mod},
    ), patch.object(categories, "_iter_all_pos", lambda _t: iter(())):
        categories._wire_compound_msas(
            src_rule, new_rule, "MoEndoCompound", target, cache,
            object(), object(), lcm.ICmObject,
            dropped=dropped, ctx=ctx, rule_guid=rule_guid,
        )
    return created_msa


def test_unresolved_owned_msa_pos_reaches_exec_skips_when_dropped_none():
    ctx = SimpleNamespace(_exec_skips=[])
    msa = _run_wire_left_msa(dropped=None, ctx=ctx, rule_guid="compound-pos-1")
    assert msa.PartOfSpeechRA is None
    assert len(ctx._exec_skips) == 1
    skip = ctx._exec_skips[0]
    assert skip.category == GrammarCategory.ADHOC_COMPOUND_RULES
    assert skip.source_guid == "compound-pos-1"
    assert skip.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert "LeftMsaOA.PartOfSpeechRA" in skip.detail
    assert "pos-missing-99" in skip.detail


def test_unresolved_owned_msa_pos_still_uses_dropped_list():
    dropped: list = []
    _run_wire_left_msa(dropped=dropped, ctx=None, rule_guid="compound-pos-2")
    assert len(dropped) == 1
    rec = dropped[0]
    assert isinstance(rec, DroppedItemRecord)
    assert rec.field_name == "LeftMsaOA.PartOfSpeechRA"
    assert rec.owner_guid == "compound-pos-2"
    assert rec.item_guid == "pos-missing-99"