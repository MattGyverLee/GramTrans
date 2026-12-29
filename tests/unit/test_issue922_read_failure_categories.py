"""Issue #922 (categories/custom_values/transfer leg): a read failure
silently treated as absent/empty must reach a dropped/exec_skips/on_error
sink, never silent-empty. Control flow/defaults are preserved."""
from __future__ import annotations

import sys
import types
from types import SimpleNamespace

import pytest

from gramtrans.Lib import categories, custom_values, transfer
from gramtrans.Lib.models import GrammarCategory, Selection


class _Raising:
    """Object whose ``Cache`` chain raises, like a broken LCM handle."""

    @property
    def Cache(self):
        raise RuntimeError("cache chain refused")


def _install_fake_lcm(monkeypatch, **attrs):
    fake = types.ModuleType("SIL.LCModel")
    for name, value in attrs.items():
        setattr(fake, name, value)
    monkeypatch.setitem(sys.modules, "SIL", types.ModuleType("SIL"))
    monkeypatch.setitem(sys.modules, "SIL.LCModel", fake)
    return fake


# --- site 4: custom_values._list_guid -------------------------------------

def _filler(target_item):
    """ValueFiller wired to fakes: one source ref item, target lookup
    resolving to ``target_item``."""
    filler = object.__new__(custom_values.ValueFiller)
    src_obj = SimpleNamespace(Guid="item-guid")
    filler.source = SimpleNamespace(Cache=SimpleNamespace(
        ServiceLocator=SimpleNamespace(ObjectRepository=SimpleNamespace(
            GetObject=lambda hvo: src_obj))))
    filler.target = SimpleNamespace(Cache=SimpleNamespace(
        ServiceLocator=SimpleNamespace(ObjectRepository=SimpleNamespace(
            GetObject=lambda hvo: target_item))))
    filler.write = False
    filler.__dict__["_src"] = SimpleNamespace(
        get_ObjectProp=lambda hvo, flid: 7)
    filler.__dict__["_tgt"] = SimpleNamespace(
        get_ObjFromGuid=lambda guid: 42)
    return filler


def _ref_field():
    return SimpleNamespace(
        type=custom_values._REF_ATOMIC, blocked="", tgt_list="list-a",
        tgt_flid=99, name="Field", owner_class="LexEntry")


def _run_references(filler):
    drops = []
    landed = filler._references(
        _ref_field(), 1, 2, None,
        lambda item, reason, item_guid="": drops.append((item, reason)),
        False)
    return landed, drops


def test_list_guid_wrong_list_drops_value():
    item = SimpleNamespace(OwningList=SimpleNamespace(Guid="LIST-B"))
    landed, drops = _run_references(_filler(item))
    assert landed is False
    assert len(drops) == 1
    assert "different list" in drops[0][1]


def test_list_guid_unreadable_drops_value_not_silent_pass():
    class _BadItem:
        @property
        def OwningList(self):
            raise RuntimeError("OwningList refused")

    landed, drops = _run_references(_filler(_BadItem()))
    assert landed is False
    assert len(drops) == 1
    assert "could not verify" in drops[0][1]
    assert "OwningList refused" in drops[0][1]


def test_list_guid_on_error_and_empty_default():
    filler = _filler(SimpleNamespace(OwningList=None))
    errors = []
    assert filler._list_guid(42, on_error=errors.append) == ""
    assert len(errors) == 1


# --- sites 1/2: possibility walks ------------------------------------------

def test_walk_possibilities_source_failure_reports():
    errors = []
    assert categories._walk_possibilities_via_lexdb(
        _Raising(), "VariantEntryTypesOA", on_error=errors.append) == []
    assert len(errors) == 1
    assert "cache chain refused" in str(errors[0])


def test_walk_semantic_domain_failure_reports():
    errors = []
    assert categories._walk_semantic_domain_list(
        _Raising(), on_error=errors.append) == []
    assert len(errors) == 1


def test_variant_enumerate_failure_reaches_exec_skips_once():
    exec_skips = []
    ctx = SimpleNamespace(source_handle=_Raising(), _exec_skips=exec_skips)
    assert categories.variant_types_enumerate_source(ctx, None) == []
    # Re-enumeration against the same broken list reports exactly once.
    assert categories.variant_types_enumerate_source(ctx, None) == []
    assert len(exec_skips) == 1
    assert exec_skips[0].category is GrammarCategory.VARIANT_TYPES
    assert "VariantEntryTypesOA" in exec_skips[0].detail
    assert "cache chain refused" in exec_skips[0].detail


def test_variant_enumerate_failure_without_sink_raises():
    ctx = SimpleNamespace(source_handle=_Raising())
    with pytest.raises(RuntimeError, match="cache chain refused"):
        categories.variant_types_enumerate_source(ctx, None)


def test_semantic_enumerate_failure_reaches_exec_skips():
    exec_skips = []
    ctx = SimpleNamespace(source_handle=_Raising(), _exec_skips=exec_skips)
    assert categories.semantic_domains_enumerate_source(ctx, None) == []
    assert len(exec_skips) == 1
    assert exec_skips[0].category is GrammarCategory.SEMANTIC_DOMAINS
    assert "SemanticDomainListOA" in exec_skips[0].detail


# --- site 3: phon rule feats / item / index --------------------------------

def test_phon_rule_feats_in_cast_failure_reports(monkeypatch):
    def _bad_cast(lst):
        raise RuntimeError("ICmPossibilityList cast refused")
    _install_fake_lcm(monkeypatch, ICmPossibilityList=_bad_cast)
    phon_data = SimpleNamespace(PhonRuleFeatsOA=SimpleNamespace())
    errors = []
    assert categories._phon_rule_feats_in(
        phon_data, on_error=errors.append) == []
    assert len(errors) == 1
    assert "cast refused" in str(errors[0])


def test_phon_rule_feat_item_cast_failure_reports(monkeypatch):
    def _bad_cast(prf):
        raise RuntimeError("IPhPhonRuleFeat cast refused")
    _install_fake_lcm(monkeypatch, IPhPhonRuleFeat=_bad_cast)
    errors = []
    assert categories._phon_rule_feat_item(
        SimpleNamespace(), on_error=errors.append) is None
    assert len(errors) == 1


def test_build_rule_rc_index_reports_unreadable_list_once(monkeypatch):
    def _bad_cast(lst):
        raise RuntimeError("ICmPossibilityList cast refused")
    _install_fake_lcm(monkeypatch, ICmPossibilityList=_bad_cast)
    phon_data = SimpleNamespace(PhonRuleFeatsOA=SimpleNamespace())
    exec_skips = []
    ctx = SimpleNamespace(_exec_skips=exec_skips)
    index = categories._build_rule_rc_index(
        SimpleNamespace(), phon_data,
        on_error=categories._rule_rc_index_on_error(ctx))
    assert index["prf_by_guid"] == {}
    # Member walk + owner cast both fail; exactly one report.
    assert len(exec_skips) == 1
    assert "PhonRuleFeatsOA.PossibilitiesOS" in exec_skips[0].detail


# --- site 5: transfer morph type lookup ------------------------------------

def _morph_target(items):
    lex_db = SimpleNamespace(MorphTypesOA=SimpleNamespace(
        PossibilitiesOS=items))
    return SimpleNamespace(Cache=SimpleNamespace(
        LangProject=SimpleNamespace(LexDbOA=lex_db)))


def test_find_target_morph_type_bad_item_skipped_and_reported(monkeypatch):
    bad = SimpleNamespace(guid=None)
    good = SimpleNamespace(guid="morph-guid")

    def _icm_object(obj):
        if obj.guid is None:
            raise RuntimeError("Guid read refused")
        return SimpleNamespace(Guid=obj.guid)
    _install_fake_lcm(monkeypatch, ICmObject=_icm_object)
    errors = []
    found = transfer._find_target_morph_type_by_guid(
        _morph_target([bad, good]), "morph-guid", on_error=errors.append)
    assert found is good
    assert len(errors) == 1
    assert "Guid read refused" in str(errors[0])


def test_find_target_morph_type_chain_failure_reports(monkeypatch):
    _install_fake_lcm(
        monkeypatch, ICmObject=lambda obj: SimpleNamespace(Guid="x"))
    errors = []
    assert transfer._find_target_morph_type_by_guid(
        _Raising(), "morph-guid", on_error=errors.append) is None
    assert len(errors) == 1


# --- site 6: phoneme code representation -----------------------------------

def test_code_rep_text_failure_reports():
    class _BadCode:
        @property
        def Representation(self):
            raise RuntimeError("Representation refused")
    errors = []
    assert categories._code_rep_text(
        _BadCode(), 1, on_error=errors.append) == ""
    assert len(errors) == 1


# --- sites 7/8: feature systems --------------------------------------------

def test_target_feature_system_failure_reports():
    errors = []
    assert categories._target_feature_system(
        _Raising(), "MsFeatureSystemOA", on_error=errors.append) is None
    assert len(errors) == 1
    # Genuinely absent system: resolves to None, no report.
    absent = SimpleNamespace(Cache=SimpleNamespace(
        LangProject=SimpleNamespace(MsFeatureSystemOA=None)))
    assert categories._target_feature_system(
        absent, "MsFeatureSystemOA", on_error=errors.append) is None
    assert len(errors) == 1


def test_gather_struct_type_refs_source_failure_reports():
    exec_skips = []
    ctx = SimpleNamespace(source_handle=_Raising(),
                          target_handle=SimpleNamespace(),
                          _exec_skips=exec_skips)
    sel = Selection(categories={GrammarCategory.FEATURE_STRUCT_TYPES: True})
    assert categories.gather_struct_type_feature_refs(ctx, sel, ()) == {}
    assert len(exec_skips) == 1
    assert "MsFeatureSystemOA" in exec_skips[0].detail


def test_classify_complex_type_ra_unreadable_is_not_missing():
    outcome, feat, typ, detail = categories._classify_complex_type_ra(
        _Raising(), "feat-guid", "type-guid")
    assert outcome == categories.TYPE_RA_UNREADABLE
    assert feat is None and typ is None
    assert "unreadable" in detail
    assert "is not in the target" not in detail


# --- site 9: entry type factory --------------------------------------------

def _factory_lcm(monkeypatch):
    def _bad_cast(obj):
        raise RuntimeError("ICmObject cast refused")
    _install_fake_lcm(
        monkeypatch, ICmObject=_bad_cast,
        ILexEntryInflTypeFactory=lambda f: f,
        ILexEntryTypeFactory=lambda f: f)
    return SimpleNamespace(GetFactory=lambda iface: object())


def test_entry_type_factory_cast_failure_without_raw_name_reports(monkeypatch):
    target = _factory_lcm(monkeypatch)
    errors = []
    _factory, label = categories._entry_type_factory_for_source(
        SimpleNamespace(), target, on_error=errors.append)
    assert label == "ILexEntryTypeFactory"  # default preserved
    assert len(errors) == 1


def test_entry_type_factory_raw_class_name_answers_no_report(monkeypatch):
    target = _factory_lcm(monkeypatch)
    errors = []
    _factory, label = categories._entry_type_factory_for_source(
        SimpleNamespace(ClassName="LexEntryInflType"), target,
        on_error=errors.append)
    assert label == "ILexEntryInflTypeFactory"
    assert errors == []


# --- site 10: natural-key candidates / POS from MSA ------------------------

def test_plan_natural_key_candidate_failure_reports():
    exec_skips = []
    ctx = SimpleNamespace(source_handle=SimpleNamespace(),
                          target_handle=SimpleNamespace(),
                          _exec_skips=exec_skips)
    piece = SimpleNamespace(guid="src-guid", Guid="src-guid")

    def _bad_candidates():
        raise RuntimeError("candidate scope refused")
        yield  # pragma: no cover
    result = categories._plan_natural_key_match(
        piece, GrammarCategory.PHONEMES, ctx, "PhPhoneme",
        _bad_candidates())
    assert result is None
    assert len(exec_skips) == 1
    assert "natural-key candidate scope" in exec_skips[0].detail


def test_pos_guid_from_msa_failure_reports_via_on_error():
    class _BadMsa:
        ClassName = "MoStemMsa"

        @property
        def PartOfSpeechRA(self):
            raise RuntimeError("PartOfSpeechRA refused")

    piece = SimpleNamespace(
        ClassName="MoEndoCompound", LeftMsaOA=_BadMsa(),
        RightMsaOA=None, OverridingMsaOA=None)
    errors = []
    deps = categories.adhoc_compound_rules_dependencies(
        piece, on_error=lambda slot, exc: errors.append((slot, exc)))
    assert deps == ()
    assert len(errors) == 1
    assert errors[0][0] == "LeftMsaOA"
    assert "PartOfSpeechRA refused" in str(errors[0][1])
