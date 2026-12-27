"""Issue #792: throwaway dropped=[] must not hide stratum RA wire losses."""

from types import SimpleNamespace

from gramtrans.Lib import categories
from gramtrans.Lib.models import GrammarCategory, SkipReason


class _RaRaises:
    def __init__(self, attr: str) -> None:
        self._attr = attr

    def __setattr__(self, name, value):
        if name == "_attr":
            object.__setattr__(self, name, value)
            return
        if name == self._attr:
            raise TypeError("RA assignment rejected")
        object.__setattr__(self, name, value)


class _Stratum:
    def __init__(self, guid: str) -> None:
        self.guid = guid
        self.Guid = guid


def test_stratum_wire_drop_throwaway_list_routes_to_exec_skips():
    strat = _Stratum("stratum-aaaaaaaa-bbbb-cccc-dddddddddddd")
    rule = _RaRaises("InitialStratumRA")
    exec_skips = []
    ctx = SimpleNamespace(_exec_skips=exec_skips)
    ok = categories._try_wire_phon_rule_stratum_ra(
        rule,
        "InitialStratumRA",
        strat,
        rule_guid="rule-guid-1111-2222-3333-444444444444",
        dropped=[],
        context=ctx,
    )
    assert ok is False
    assert exec_skips
    assert len(exec_skips) == 1
    skip = exec_skips[0]
    assert skip.category == GrammarCategory.PHONOLOGICAL_RULES
    assert skip.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert "InitialStratumRA" in skip.detail


def test_stratum_wire_reporter_exec_skips_when_dropped_unwired():
    strat = _Stratum("stratum-1")
    rule = _RaRaises("FinalStratumRA")
    exec_skips = []
    ctx = SimpleNamespace(_exec_skips=exec_skips)
    ok = categories._try_wire_phon_rule_stratum_ra(
        rule,
        "FinalStratumRA",
        strat,
        rule_guid="rule-2",
        dropped=None,
        context=ctx,
    )
    assert ok is False
    assert len(exec_skips) == 1