"""Issue #802: structural UPDATE path must report missing stratum RAs."""
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from gramtrans.Lib.models import DroppedItemRecord


class _Stratum:
    def __init__(self, guid: str) -> None:
        self.guid = guid


class _SrcRule:
    ClassName = "PhRegularRule"
    Disabled = False

    def __init__(self, initial=None, final=None) -> None:
        self.InitialStratumRA = initial
        self.FinalStratumRA = final
        self.StrucDescOS = []
        self.RightHandSidesOS = []
        self.Direction = 0


def _minimal_target(*, strata=()):
    target = MagicMock()
    target.Strata.GetAll.return_value = list(strata)
    target.Phonemes.GetAll.return_value = []
    target.NaturalClasses.GetAll.return_value = []
    target.PhonFeatures.GetAll.return_value = []
    cache = target.Cache
    phon_data = cache.LangProject.PhonologicalDataOA
    phon_data.FeatConstraintsOS = []
    phon_data.PhonemeSetsOS = []
    phon_data.ContextsOS = MagicMock()
    return target


def _run_update_stratum_miss(*, dropped, rule_guid: str,
                             initial_guid: str, final_guid: str | None = None):
    from gramtrans.Lib import categories

    initial = _Stratum(initial_guid)
    final = _Stratum(final_guid) if final_guid else None
    src_rule = _SrcRule(initial=initial, final=final)
    new_rule = _SrcRule()
    target = _minimal_target()

    class _PhonRules:
        def GetSyncableProperties(self, _obj):
            return {}

        def ApplySyncableProperties(self, *_a, **_k):
            return None

    source = type("S", (), {"PhonRules": _PhonRules()})()

    import sys
    import types

    fake_lcm = types.ModuleType("SIL.LCModel")
    fake_lcm.ICmObject = lambda x: type(
        "O", (), {"ClassName": "PhRegularRule", "Guid": getattr(x, "guid", "g")},
    )()
    fake_lcm.IPhRegularRule = lambda x: x
    for name in (
        "IPhSegRuleRHSFactory", "IPhSimpleContextSegFactory", "IPhSimpleContextNCFactory",
        "IPhSimpleContextBdryFactory", "IPhSequenceContextFactory", "IPhIterationContextFactory",
        "IPhSimpleContextSeg", "IPhSimpleContextNC", "IPhSimpleContextBdry",
        "IPhSequenceContext", "IPhIterationContext", "IPhFeatureConstraintFactory",
    ):
        setattr(fake_lcm, name, lambda *a, **k: a[0] if a else None)
    sil = types.ModuleType("SIL")
    sil.LCModel = fake_lcm

    with patch.dict("sys.modules", {"SIL": sil, "SIL.LCModel": fake_lcm}):
        with patch("gramtrans.Lib.residue.apply_carrier_b", lambda *_a, **_k: None):
            categories._phon_rule_apply_body(
                src_rule, new_rule, "PhRegularRule", source, target,
                ws_mapping=None, tag="tag", src_guid=rule_guid,
                context=None, dropped=dropped,
            )


def test_update_path_missing_stratum_uses_dropped_list():
    dropped: list = []
    _run_update_stratum_miss(
        dropped=dropped,
        rule_guid="rule-update-1",
        initial_guid="stratum-missing-a",
        final_guid="stratum-missing-b",
    )
    assert len(dropped) == 2
    assert all(isinstance(r, DroppedItemRecord) for r in dropped)
    fields = {r.field_name for r in dropped}
    assert fields == {"InitialStratumRA", "FinalStratumRA"}
    assert all(r.owner_kind == "PhRegularRule" for r in dropped)
    assert all("structural UPDATE path" in r.reason for r in dropped)


def test_update_path_single_missing_stratum_one_record():
    dropped: list = []
    _run_update_stratum_miss(
        dropped=dropped,
        rule_guid="rule-update-2",
        initial_guid="stratum-missing-only",
    )
    assert len(dropped) == 1
    assert dropped[0].field_name == "InitialStratumRA"
    assert dropped[0].item_name.startswith("stratum=")