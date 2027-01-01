"""Issue #305 Layer 1: stored-but-inactive source alternatives transfer
when the operator MAPs/CREATEs the writing system, and are filtered --
not per-object drop-flooded -- when SKIPped/unmapped. Host-free fakes."""
from types import SimpleNamespace as NS

import pytest

from gramtrans.Lib import categories, conflict, merge_preview, references
from gramtrans.Lib.models import GrammarCategory
from gramtrans.Lib.scalar_fields import copy_supplemental_fields
from gramtrans.Lib.sync_props import (
    filter_props_to_carried_ws, inactive_not_carried, read_syncable_props,
    ws_defs,
)
from gramtrans.Lib.ws_mapping import _SKIPPED_WS_TARGET_ID


def _ws(tag, handle):
    return NS(Id=tag, Handle=handle)


def _project(active, stored=()):
    active = list(active)
    stored = list(stored)
    return NS(WritingSystems=NS(
        GetAll=lambda: list(active),
        GetAllInStore=lambda: list(active) + list(stored)))


class _Ops:
    """flexicon-shaped ops: inactive alts only with the flag."""

    def __init__(self, project):
        self.project = project
        self.calls = []

    def GetSyncableProperties(self, item, include_stored_inactive=False):
        self.calls.append(include_stored_inactive)
        name = {"en": "Sky"}
        if include_stored_inactive:
            name["fr"] = "Ciel"
            name["es"] = "Cielo"
        return {"Name": name, "Count": 3}


SRC = _project([_ws("en", 1), _ws("etu", 2)],
               [_ws("fr", 3), _ws("es", 4)])


def test_read_includes_inactive_and_filters_to_carried():
    ops = _Ops(SRC)
    props = read_syncable_props(ops, object(), {"fr": "fr"})
    assert ops.calls == [True]
    # fr mapped -> carried; es inactive+unmapped -> filtered; en active kept.
    assert props == {"Name": {"en": "Sky", "fr": "Ciel"}, "Count": 3}


def test_read_skip_sentinel_filters_inactive():
    props = read_syncable_props(
        _Ops(SRC), object(), {"fr": _SKIPPED_WS_TARGET_ID, "es": "es"})
    assert props["Name"] == {"en": "Sky", "es": "Cielo"}


def test_read_without_ws_map_keeps_everything_for_preview():
    props = read_syncable_props(_Ops(SRC), object())
    assert props["Name"] == {"en": "Sky", "fr": "Ciel", "es": "Cielo"}


def test_read_active_unmapped_alternative_is_never_filtered():
    props = filter_props_to_carried_ws(
        {"Name": {"etu": "x", "fr": "y"}}, {"en", "etu"}, {})
    assert props == {"Name": {"etu": "x"}}


def test_read_falls_back_for_fake_without_the_keyword():
    class OldOps:
        def GetSyncableProperties(self, item):
            return {"Name": {"en": "Sky"}}

    assert read_syncable_props(OldOps(), object(), {}) == {
        "Name": {"en": "Sky"}}


def test_read_does_not_swallow_internal_type_error():
    class BrokenOps:
        def GetSyncableProperties(self, item, include_stored_inactive=False):
            raise TypeError("LCM cast exploded")

    with pytest.raises(TypeError, match="LCM cast"):
        read_syncable_props(BrokenOps(), object(), {})


def test_ws_defs_store_fallback_and_active_default():
    assert [w.Id for w in ws_defs(SRC.WritingSystems)] == ["en", "etu"]
    assert [w.Id for w in ws_defs(
        SRC.WritingSystems, include_stored_inactive=True)] == [
            "en", "etu", "fr", "es"]
    old = NS(GetAll=lambda: [_ws("en", 1)])
    assert [w.Id for w in ws_defs(old, include_stored_inactive=True)] == ["en"]


def test_inactive_not_carried_matrix():
    active = {"en"}
    assert inactive_not_carried("fr", active, {})
    assert inactive_not_carried("fr", active, {"fr": _SKIPPED_WS_TARGET_ID})
    assert not inactive_not_carried("fr", active, {"fr": "es"})
    assert not inactive_not_carried("en", active, {})
    assert not inactive_not_carried("fr", None, {})
    assert not inactive_not_carried("fr", active, None)


# ---- direct-read path: semantic-domain multistrings ----------------------

class _Ts:
    def __init__(self, text):
        self.Text = text


class _MS:
    def __init__(self, data=None):
        self.d = dict(data or {})

    def get_String(self, h):
        return _Ts(self.d.get(h, ""))

    def set_String(self, h, v):
        self.d[h] = v.Text if hasattr(v, "Text") else v


def _copy_domain(ws_map, target_active):
    src = NS(Name=_MS({1: "Sky", 3: "Ciel"}),
             Description=_MS({3: "desc-fr"}),
             Abbreviation=_MS())
    new = NS(Name=_MS(), Description=_MS(), Abbreviation=_MS())
    ctx = NS(_dropped=[])
    categories._copy_multistrings_ws_mapped(
        src, new, ("Name", "Abbreviation", "Description"),
        source=SRC, target=_project(target_active), ws_map=ws_map,
        context=ctx, category=GrammarCategory.SEMANTIC_DOMAINS,
        owner_guid="g1", owner_kind="ICmSemanticDomainFactory",
        dropped=ctx._dropped)
    return new, ctx._dropped


def test_semantic_domain_inactive_alt_transfers_when_mapped():
    new, drops = _copy_domain({"fr": "fr"}, [_ws("en", 10), _ws("fr", 30)])
    assert new.Name.d == {10: "Sky", 30: "Ciel"}
    assert new.Description.d == {30: "desc-fr"}
    assert drops == []


def test_semantic_domain_inactive_alt_remapped():
    new, drops = _copy_domain({"fr": "es"}, [_ws("en", 10), _ws("es", 40)])
    assert new.Name.d == {10: "Sky", 40: "Ciel"}
    assert drops == []


@pytest.mark.parametrize("ws_map", [{}, {"fr": _SKIPPED_WS_TARGET_ID}])
def test_semantic_domain_inactive_skip_no_write_no_drop_flood(ws_map):
    new, drops = _copy_domain(ws_map, [_ws("en", 10)])
    assert new.Name.d == {10: "Sky"}
    assert new.Description.d == {}
    assert drops == []  # ws_usage_losses reports it once per WS


# ---- scalar supplemental fields ------------------------------------------

def test_scalar_field_inactive_alt_transfers_when_mapped():
    src = NS(AnthroNote=_MS({1: "a-en", 3: "a-fr"}), UsageNote=_MS())
    new = NS(AnthroNote=_MS(), UsageNote=_MS())
    drops = []
    copy_supplemental_fields(
        "LexSense", src, new, source=SRC,
        target=_project([_ws("en", 10), _ws("fr", 30)]),
        ws_map={"fr": "fr"}, dropped=drops)
    assert new.AnthroNote.d == {10: "a-en", 30: "a-fr"}
    assert drops == []


def test_scalar_field_inactive_skip_no_drop_flood():
    src = NS(AnthroNote=_MS({3: "a-fr"}), UsageNote=_MS())
    new = NS(AnthroNote=_MS(), UsageNote=_MS())
    drops = []
    copy_supplemental_fields(
        "LexSense", src, new, source=SRC,
        target=_project([_ws("en", 10)]),
        ws_map={"fr": _SKIPPED_WS_TARGET_ID}, dropped=drops)
    assert new.AnthroNote.d == {}
    assert drops == []


# ---- reference resolver + preview gathering ------------------------------

def test_reference_handle_resolver_includes_stored_inactive():
    assert references._project_handle_to_id(
        SRC, include_stored_inactive=True) == {
            1: "en", 2: "etu", 3: "fr", 4: "es"}
    assert references._project_handle_to_id(SRC) == {1: "en", 2: "etu"}


def test_preview_ws_defs_include_stored_inactive():
    assert merge_preview._ws_defs(SRC) == [
        ("en", 1), ("etu", 2), ("fr", 3), ("es", 4)]


# ---- UPDATE semantic: mapped writes, SKIP does not flood -----------------

class _TargetOps:
    """Target with fr ensured active; Apply drops absent mapped targets."""

    def __init__(self):
        self.store = {}
        self.project = _project([_ws("en", 10), _ws("fr", 30)])

    def ApplySyncableProperties(self, item, props, ws_map=None):
        for key, value in props.items():
            if isinstance(value, dict):
                kept = {}
                for ws_id, text in value.items():
                    tgt = (ws_map or {}).get(ws_id, ws_id)
                    if tgt in ("en", "fr"):
                        kept[tgt] = text
                self.store[key] = kept
            else:
                self.store[key] = value

    def GetSyncableProperties(self, item):
        return dict(self.store)


def test_update_semantic_carries_mapped_inactive_alt():
    src_props = read_syncable_props(_Ops(SRC), object(), {"fr": "fr"})
    tgt_ops = _TargetOps()
    drops = []
    written = conflict.apply_update_semantic(
        src_props, {}, tgt_ops, object(), ws_map={"fr": "fr"},
        dropped=drops)
    assert written == 2  # Name + Count, read-back confirmed
    assert tgt_ops.store["Name"] == {"en": "Sky", "fr": "Ciel"}
    assert drops == []


def test_update_semantic_skip_inactive_alt_no_dropped_flood():
    ws_map = {"fr": _SKIPPED_WS_TARGET_ID, "es": _SKIPPED_WS_TARGET_ID}
    src_props = read_syncable_props(_Ops(SRC), object(), ws_map)
    tgt_ops = _TargetOps()
    drops = []
    conflict.apply_update_semantic(
        src_props, {}, tgt_ops, object(), ws_map=ws_map, dropped=drops)
    assert tgt_ops.store["Name"] == {"en": "Sky"}
    assert drops == []


# ---- nested multistrings (#305 remainder) --------------------------------

def test_nested_multistring_filtered_like_top_level():
    props = {
        "Name": {"en": "Sky", "fr": "Ciel", "es": "Cielo"},
        "Examples": [
            {"Example": {"en": "ex", "fr": "ex-fr", "es": "ex-es"},
             "Translations": [{"Translation": {"en": "t", "fr": "t-fr"}}]},
        ],
        "Features": [{"FeatureGuid": "g1", "ValueGuid": "g2"}],
    }
    out = filter_props_to_carried_ws(
        props, {"en"}, {"fr": _SKIPPED_WS_TARGET_ID},
        known_ids={"en", "fr", "es"})
    # fr SKIPped and es unmapped-inactive dropped at every level.
    assert out["Name"] == {"en": "Sky"}
    assert out["Examples"][0]["Example"] == {"en": "ex"}
    assert out["Examples"][0]["Translations"][0]["Translation"] == {"en": "t"}
    # Structural spec dict is not a multistring: untouched.
    assert out["Features"] == [{"FeatureGuid": "g1", "ValueGuid": "g2"}]
    # Input not mutated.
    assert props["Examples"][0]["Example"]["fr"] == "ex-fr"


def test_nested_multistring_mapped_inactive_carried():
    props = {"Examples": [{"Translation": {"fr": "t-fr", "es": "t-es"}}]}
    out = filter_props_to_carried_ws(
        props, {"en"}, {"fr": "fr"}, known_ids={"en", "fr", "es"})
    assert out == {"Examples": [{"Translation": {"fr": "t-fr"}}]}


def test_nested_unknown_tag_dict_left_untouched():
    # No known tag -> cannot prove it is a multistring; never guess away.
    props = {"Examples": [{"Custom": {"zz": "x", "yy": "y"}}]}
    out = filter_props_to_carried_ws(
        props, {"en"}, {}, known_ids={"en", "fr"})
    assert out == props


def test_read_nested_inactive_filtered_via_store_ids():
    class NestedOps(_Ops):
        def GetSyncableProperties(self, item, include_stored_inactive=False):
            return {"Examples": [
                {"Translation": {"en": "t", "fr": "t-fr", "es": "t-es"}}]}

    props = read_syncable_props(
        NestedOps(SRC), object(), {"fr": _SKIPPED_WS_TARGET_ID})
    assert props == {"Examples": [{"Translation": {"en": "t"}}]}


def test_update_semantic_nested_skip_no_dropped_flood():
    ws_map = {"fr": _SKIPPED_WS_TARGET_ID, "es": _SKIPPED_WS_TARGET_ID}
    src_props = filter_props_to_carried_ws(
        {"Name": {"en": "Sky", "fr": "Ciel"},
         "Examples": [{"Translation": {"en": "t", "fr": "t-fr"}}]},
        {"en"}, ws_map, known_ids={"en", "fr", "es"})
    tgt_ops = _TargetOps()
    drops = []
    conflict.apply_update_semantic(
        src_props, {}, tgt_ops, object(), ws_map=ws_map, dropped=drops)
    assert drops == []


# ---- plan-compare: SKIPped inactive must not over-plan UPDATE -------------

class _PlanMS:
    def __init__(self, data):
        self._d = dict(data)

    def get_String(self, handle):
        return NS(Text=self._d.get(handle))


def _plan_pair(ws_map, tgt_name):
    guid = "11111111-2222-3333-4444-555555555555"
    src = NS(guid=guid, Guid=guid,
             Name=_PlanMS({1: "Sky", 3: "Ciel"}),
             Abbreviation=_PlanMS({}), Description=_PlanMS({}))
    tgt = NS(guid=guid, Guid=guid, Name=_PlanMS(tgt_name),
             Abbreviation=_PlanMS({}), Description=_PlanMS({}))
    ctx = NS(source_handle=SRC, target_handle=NS(), _ws_map=ws_map)
    return categories._plan_gold_reserved_edit(
        src, GrammarCategory.SEMANTIC_DOMAINS, ctx, lambda target: [tgt])


def test_plan_skip_inactive_gap_does_not_plan_update():
    from gramtrans.Lib.models import Skip
    result = _plan_pair({"fr": _SKIPPED_WS_TARGET_ID}, {1: "Sky"})
    assert isinstance(result, Skip)


def test_plan_unmapped_inactive_gap_does_not_plan_update():
    from gramtrans.Lib.models import Skip
    result = _plan_pair({}, {1: "Sky"})
    assert isinstance(result, Skip)


def test_plan_mapped_inactive_gap_still_plans_update():
    from gramtrans.Lib.models import PlannedOverwrite
    result = _plan_pair({"fr": "fr"}, {1: "Sky"})
    assert isinstance(result, PlannedOverwrite)


def test_plan_active_divergence_still_plans_update():
    from gramtrans.Lib.models import PlannedOverwrite
    result = _plan_pair({"fr": _SKIPPED_WS_TARGET_ID},
                        {1: "Different", 3: "Ciel"})
    assert isinstance(result, PlannedOverwrite)


def test_plan_without_ws_map_keeps_widened_comparison():
    # No mapping in scope: never guess an alternative away.
    from gramtrans.Lib.models import PlannedOverwrite
    result = _plan_pair(None, {1: "Sky"})
    assert isinstance(result, PlannedOverwrite)
