"""Issue #806: stratum drain must wire MetathesisRule and report cast failures."""
from __future__ import annotations

import sys
import types
from pathlib import Path

import pytest

_SRC = Path(__file__).resolve().parents[2] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from gramtrans.Lib.models import (  # noqa: E402
    DroppedItemRecord,
    GrammarCategory,
    SkipReason,
)


@pytest.fixture(autouse=True)
def _fake_lcm(monkeypatch):
    fake_lcm = types.ModuleType("SIL.LCModel")

    class _CmObject:
        def __init__(self, obj):
            self._obj = obj

        @property
        def ClassName(self):
            return getattr(self._obj, "ClassName", "PhRegularRule")

        @property
        def Guid(self):
            return getattr(self._obj, "guid", "")

    def _ip_reg(rule):
        if getattr(rule, "ClassName", None) != "PhRegularRule":
            raise TypeError("not IPhRegularRule")
        return rule

    def _ip_meta(rule):
        if getattr(rule, "ClassName", None) != "PhMetathesisRule":
            raise TypeError("not IPhMetathesisRule")
        return rule

    fake_lcm.ICmObject = _CmObject
    fake_lcm.IPhRegularRule = _ip_reg
    fake_lcm.IPhMetathesisRule = _ip_meta
    sil = types.ModuleType("SIL")
    sil.LCModel = fake_lcm
    monkeypatch.setitem(sys.modules, "SIL", sil)
    monkeypatch.setitem(sys.modules, "SIL.LCModel", fake_lcm)


class _Stratum:
    def __init__(self, guid: str) -> None:
        self.guid = guid
        self.Guid = guid


class _RegularRule:
    ClassName = "PhRegularRule"

    def __init__(self, guid: str) -> None:
        self.guid = guid
        self.InitialStratumRA = None
        self.FinalStratumRA = None


class _MetathesisRule:
    ClassName = "PhMetathesisRule"

    def __init__(self, guid: str) -> None:
        self.guid = guid
        self.InitialStratumRA = None
        self.FinalStratumRA = None


class _UnknownRule:
    ClassName = "PhFutureRule"

    def __init__(self, guid: str) -> None:
        self.guid = guid


def _target_for_rules(rules, strata):
    class _PhonRulesOS:
        def __iter__(self):
            return iter(rules)

    class _PhonData:
        PhonRulesOS = _PhonRulesOS()

    class _LangProject:
        PhonologicalDataOA = _PhonData()

    class _Cache:
        LangProject = _LangProject()

    class _Target:
        Cache = _Cache()

        class _Strata:
            @staticmethod
            def GetAll():
                return strata

        Strata = _Strata()

    return _Target()


def test_drain_wires_metathesis_rule_stratum():
    from gramtrans.Lib import categories

    strat = _Stratum("stratum-1")
    rule = _MetathesisRule("rule-meta-1")
    target = _target_for_rules([rule], [strat])
    ctx = type("Ctx", (), {
        "_phon_rule_stratum_wiring": [("rule-meta-1", "stratum-1", None)],
        "_dropped": [],
    })()
    categories._drain_phon_rule_stratum_wiring(ctx, target, tag=None)
    assert rule.InitialStratumRA is strat
    assert ctx._dropped == []


def test_drain_cast_failure_reports_exec_skip():
    from gramtrans.Lib import categories

    strat = _Stratum("stratum-1")
    rule = _UnknownRule("rule-future-1")
    target = _target_for_rules([rule], [strat])
    exec_skips = []
    ctx = type("Ctx", (), {
        "_phon_rule_stratum_wiring": [("rule-future-1", "stratum-1", None)],
        "_exec_skips": exec_skips,
    })()
    categories._drain_phon_rule_stratum_wiring(ctx, target, tag=None)
    assert len(exec_skips) == 1
    skip = exec_skips[0]
    assert skip.category == GrammarCategory.PHONOLOGICAL_RULES
    assert skip.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert "InitialStratumRA" in skip.detail


def test_drain_cast_failure_reports_dropped():
    from gramtrans.Lib import categories

    strat = _Stratum("stratum-1")
    rule = _UnknownRule("rule-future-2")
    target = _target_for_rules([rule], [strat])
    ctx = type("Ctx", (), {
        "_phon_rule_stratum_wiring": [("rule-future-2", "stratum-1", "stratum-1")],
        "_dropped": [],
    })()
    categories._drain_phon_rule_stratum_wiring(ctx, target, tag=None)
    assert len(ctx._dropped) == 2
    assert all(isinstance(d, DroppedItemRecord) for d in ctx._dropped)
    fields = {d.field_name for d in ctx._dropped}
    assert fields == {"InitialStratumRA", "FinalStratumRA"}