"""Issue #794: deferred stratum drain must report missing rule/stratum GUIDs."""
from __future__ import annotations

import sys
import types
from pathlib import Path

import pytest

_SRC = Path(__file__).resolve().parents[2] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from gramtrans.Lib.models import GrammarCategory, Skip, SkipReason  # noqa: E402


@pytest.fixture(autouse=True)
def _fake_lcm(monkeypatch):
    fake_lcm = types.ModuleType("SIL.LCModel")
    fake_lcm.ICmObject = lambda x: x
    fake_lcm.IPhRegularRule = lambda x: x
    sil = types.ModuleType("SIL")
    sil.LCModel = fake_lcm
    monkeypatch.setitem(sys.modules, "SIL", sil)
    monkeypatch.setitem(sys.modules, "SIL.LCModel", fake_lcm)


class _Rule:
    def __init__(self, guid: str) -> None:
        self.guid = guid


class _PhonRulesOS:
    def __iter__(self):
        return iter([])


class _Target:
    class _Strata:
        @staticmethod
        def GetAll():
            return []

    Strata = _Strata()

    class _Cache:
        class _LangProject:
            class _PhonData:
                PhonRulesOS = _PhonRulesOS()

            PhonologicalDataOA = _PhonData()

        LangProject = _LangProject()

    Cache = _Cache()


def test_drain_missing_rule_emits_skip_when_only_exec_skips_wired():
    from gramtrans.Lib import categories

    exec_skips: list = []
    ctx = type("Ctx", (), {
        "_phon_rule_stratum_wiring": [("rule-missing", "stratum-a", None)],
        "_exec_skips": exec_skips,
    })()
    categories._drain_phon_rule_stratum_wiring(ctx, _Target(), tag=None)
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert isinstance(sk, Skip)
    assert sk.category == GrammarCategory.PHONOLOGICAL_RULES
    assert sk.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert "PhonRulesOS" in sk.detail
    assert "InitialStratumRA" in sk.detail


def test_drain_missing_stratum_emits_skip_when_only_exec_skips_wired():
    from gramtrans.Lib import categories

    rule = _Rule("rule-1")

    class _PhonRulesOS:
        def __iter__(self):
            return iter([rule])

    class _TargetWithRule(_Target):
        class _Cache(_Target._Cache):
            class _LangProject(_Target._Cache._LangProject):
                class _PhonData:
                    PhonRulesOS = _PhonRulesOS()

                PhonologicalDataOA = _PhonData()

            LangProject = _LangProject()

        Cache = _Cache()

    exec_skips: list = []
    ctx = type("Ctx", (), {
        "_phon_rule_stratum_wiring": [("rule-1", "stratum-missing", None)],
        "_exec_skips": exec_skips,
    })()
    categories._drain_phon_rule_stratum_wiring(ctx, _TargetWithRule(), tag=None)
    assert len(exec_skips) == 1
    assert "STRATA step" in exec_skips[0].detail
    assert "InitialStratumRA" in exec_skips[0].detail