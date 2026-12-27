"""Issue #831: late set_ref_if_null must read-back before counting a write."""

from __future__ import annotations

from types import SimpleNamespace

from gramtrans.Lib import categories
from gramtrans.Lib.models import GrammarCategory, SkipReason


class _Obj:
    def __init__(self, guid):
        self.guid = guid
        self.Name = None


class _NoOpStratumRef:
    def __init__(self):
        self._stratum = None

    @property
    def StratumRA(self):
        return self._stratum

    @StratumRA.setter
    def StratumRA(self, value):  # noqa: ARG002 -- silent LCM no-op
        return None


def test_silent_stratum_setattr_reports_drop_not_write():
    st = _Obj("st1")
    src = SimpleNamespace(StratumRA=st)
    tgt = _NoOpStratumRef()
    dropped = []
    n = categories._set_ref_if_null(
        src, tgt, "StratumRA", {"st1": st},
        dropped=dropped,
        category=GrammarCategory.AFFIX_TEMPLATES,
        owner_kind="MoInflAffixTemplate",
        owner_guid="tpl-1",
    )
    assert n == 0
    assert tgt.StratumRA is None
    assert len(dropped) == 1
    assert dropped[0].field_name == "StratumRA"
    assert dropped[0].item_guid == "st1"
    assert "WRITE_FAILED" in dropped[0].reason
    assert "read-back" in dropped[0].reason


def test_silent_stratum_setattr_sinks_to_exec_skips_when_dropped_unwired():
    st = _Obj("st1")
    src = SimpleNamespace(StratumRA=st)
    tgt = _NoOpStratumRef()
    exec_skips = []
    ctx = SimpleNamespace(_exec_skips=exec_skips)
    n = categories._set_ref_if_null(
        src, tgt, "StratumRA", {"st1": st},
        dropped=None,
        context=ctx,
        category=GrammarCategory.ADHOC_COMPOUND_RULES,
        owner_kind="MoEndoCompound",
        owner_guid="rule-1",
    )
    assert n == 0
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.ADHOC_COMPOUND_RULES
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert sk.source_guid == "rule-1"
    assert "StratumRA" in sk.detail
    assert "WRITE_FAILED" in sk.detail