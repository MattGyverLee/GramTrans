"""Issue #542: compound owned MSA wiring drops reach exec_skips when dropped is None."""
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from gramtrans.Lib import categories
from gramtrans.Lib.models import (
    DroppedItemRecord,
    GrammarCategory,
    SkipReason,
)


class _FakeOwnedMsa:
    def __init__(self, guid: str) -> None:
        self.Guid = guid
        self.guid = guid.lower()
        self.PartOfSpeechRA = None


class _BoomFactory:
    def Create(self, _guid):
        raise RuntimeError("factory Create rejected")


def _minimal_target(factory):
    cache = SimpleNamespace(
        ServiceLocator=SimpleNamespace(
            GetService=lambda _iface: factory,
        ),
    )
    return SimpleNamespace(Cache=cache)


def _run_wire(*, dropped, ctx, rule_guid, class_name="MoEndoCompound"):
    src_rule = SimpleNamespace(
        LeftMsaOA=_FakeOwnedMsa("msa-left-01"),
        RightMsaOA=None,
        HeadLast=False,
    )
    new_rule = SimpleNamespace()
    target = _minimal_target(_BoomFactory())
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
    ):
        categories._wire_compound_msas(
            src_rule, new_rule, class_name, target, target.Cache,
            object(), object(), lcm.ICmObject,
            dropped=dropped, ctx=ctx, rule_guid=rule_guid,
        )


def test_owned_msa_failure_reaches_exec_skips_when_dropped_none():
    ctx = SimpleNamespace(_exec_skips=[])
    _run_wire(dropped=None, ctx=ctx, rule_guid="compound-1")
    assert len(ctx._exec_skips) == 1
    skip = ctx._exec_skips[0]
    assert skip.category == GrammarCategory.ADHOC_COMPOUND_RULES
    assert skip.source_guid == "compound-1"
    assert skip.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert "LeftMsaOA" in skip.detail


def test_owned_msa_failure_still_uses_dropped_list():
    dropped: list = []
    _run_wire(dropped=dropped, ctx=None, rule_guid="compound-2", class_name="MoExoCompound")
    assert len(dropped) == 1
    rec = dropped[0]
    assert isinstance(rec, DroppedItemRecord)
    assert rec.field_name == "LeftMsaOA"
    assert rec.owner_guid == "compound-2"
    assert rec.item_guid == "msa-left-01"