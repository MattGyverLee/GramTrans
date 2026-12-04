"""Issue #291: MSA slots + InflFeats behind the deferred_links seam.

Covers plan/apply, Preview extra lines, and AFFIXES-without-AFFIX_TEMPLATES
still wiring slots when endpoints exist (the selection-independence that
used to live only in `_ensure_171_subpass`).
"""
from __future__ import annotations

import types

from gramtrans.Lib import categories, deferred_links as dl, preview, transfer
from gramtrans.Lib.models import (
    AffixSlotLinkOutcome,
    GrammarCategory,
    RunContext,
    RunMode,
    RunPlan,
    Selection,
    WSMapping,
)


# ---------------------------------------------------------------------------
# Fakes (mirror test_033 / test_categories_affix_templates)
# ---------------------------------------------------------------------------

class _Obj:
    def __init__(self, guid):
        self.guid = guid


class _AddList:
    def __init__(self, prewired=None):
        self._items = list(prewired or [])
        self.add_log = []

    def Add(self, item):  # noqa: N802
        self._items.append(item)
        self.add_log.append(item)

    def __iter__(self):
        return iter(self._items)

    @property
    def Count(self):
        return len(self._items)


class _TgtMSA:
    def __init__(self, guid, prewired=None):
        self.guid = guid
        self.SlotsRC = _AddList(prewired)
        self.InflFeatsOA = None


class _FakeTarget:
    def __init__(self, registry):
        self._registry = dict(registry)

    def get_object_by_guid(self, guid):
        return self._registry.get(guid)


class _Spec:
    def __init__(self, guid, feature, value):
        self.guid = guid
        self.FeatureRA = _Obj(feature) if feature else None
        self.ValueRA = _Obj(value) if value else None


class _Struc:
    def __init__(self, guid, specs, type_guid=None):
        self.guid = guid
        self.FeatureSpecsOC = list(specs)
        self.TypeRA = _Obj(type_guid) if type_guid else None


class _SrcMSA:
    def __init__(self, guid, slots=None, struc=None):
        self.guid = guid
        self.SlotsRC = list(slots or [])
        self.InflFeatsOA = struc


class _SrcEntry:
    def __init__(self, guid, msas):
        self.guid = guid
        self.MorphoSyntaxAnalysesOC = list(msas)


class _SrcHandle:
    def __init__(self, entries):
        self.LangProject = types.SimpleNamespace(
            LexDbOA=types.SimpleNamespace(Entries=list(entries)))


def _ctx(plan=None):
    ctx = RunContext(
        source_handle=object(), source_project_name="Src",
        source_project_path="/src", target_handle=object(),
        target_project_name="Tgt", target_project_path="/tgt",
        run_id="GT-20261204-291000", started_at="2026-12-04T00:00:00",
    )
    if plan is not None:
        object.__setattr__(ctx, "_run_plan", plan)
    object.__setattr__(ctx, "_exec_skips", [])
    object.__setattr__(ctx, "_affix_slot_links", [])
    return ctx


# ---------------------------------------------------------------------------
# SCHEDULE + links_from_bindings / plan
# ---------------------------------------------------------------------------

def test_schedule_live_kinds_are_slots_then_infl_feats():
    """#291 kinds stay ordered; #294 prepends INFL_FEATURE_LINKS."""
    assert dl.SCHEDULE.index(dl.DeferredLinkKind.INFL_FEATURE_LINKS) < (
        dl.SCHEDULE.index(dl.DeferredLinkKind.MSA_SLOTS))
    assert dl.SCHEDULE.index(dl.DeferredLinkKind.MSA_SLOTS) + 1 == (
        dl.SCHEDULE.index(dl.DeferredLinkKind.MSA_INFL_FEATS))
    assert dl.DeferredLinkKind.OWNER_FEAT_STRUCS in dl.SCHEDULE
    assert dl.DeferredLinkKind.MATCHED_NC_SEGMENTS in dl.SCHEDULE


def test_links_from_bindings_emits_both_kinds_in_schedule_order():
    links = dl.links_from_bindings(
        msa_slot_bindings={"msa-1": ["slot-a", "slot-b"]},
        msa_infl_feat_bindings={"msa-2": {
            "struc_guid": "s1", "type_guid": "",
            "specs": [{"spec_guid": "sp", "feature": "f1", "value": "v1"}],
        }},
        owner_entry={"msa-1": "entry-1", "msa-2": "entry-2"},
    )
    assert [link.kind for link in links] == [
        dl.DeferredLinkKind.MSA_SLOTS,
        dl.DeferredLinkKind.MSA_INFL_FEATS,
    ]
    assert links[0].owner_guid == "msa-1"
    assert links[0].endpoint_guids == ("slot-a", "slot-b")
    assert links[0].payload.get("entry_guid") == "entry-1"
    assert links[1].owner_guid == "msa-2"
    assert "f1" in links[1].endpoint_guids
    assert links[1].payload["struc_guid"] == "s1"


def test_plan_gathers_slots_and_infl_feats_from_source():
    src = _SrcHandle([
        _SrcEntry("entry-1", [
            _SrcMSA("msa-1", slots=[_Obj("slot-1")],
                    struc=_Struc("struc-1",
                                 [_Spec("sp-1", "feat-1", "val-1")])),
        ]),
    ])
    links = dl.plan(src, target=object())
    kinds = [link.kind for link in links]
    assert dl.DeferredLinkKind.MSA_SLOTS in kinds
    assert dl.DeferredLinkKind.MSA_INFL_FEATS in kinds
    slot = next(link for link in links
                if link.kind is dl.DeferredLinkKind.MSA_SLOTS)
    assert slot.owner_guid == "msa-1"
    assert slot.endpoint_guids == ("slot-1",)


# ---------------------------------------------------------------------------
# apply — slots + InflFeats; AFFIXES without templates
# ---------------------------------------------------------------------------

def test_apply_wires_slots_without_affix_templates_selection():
    """Acceptance: AFFIXES without AFFIX_TEMPLATES still gets slot links."""
    msa = _TgtMSA("msa-1")
    slot = _Obj("slot-1")
    target = _FakeTarget({"msa-1": msa, "slot-1": slot, "entry-1": _Obj("entry-1")})
    links = dl.links_from_bindings(
        {"msa-1": ["slot-1"]}, {}, {"msa-1": "entry-1"})
    plan = types.SimpleNamespace(
        msa_slot_bindings={},  # deferred_links is authoritative
        msa_infl_feat_bindings={},
        identity_remap={},
        msa_owner_entry={"msa-1": "entry-1"},
        deferred_links=links,
    )
    ctx = _ctx(plan)
    result = dl.apply(links, target, context=ctx)

    assert msa.SlotsRC.add_log == [slot]
    assert result.applied_count >= 1
    assert [r.outcome for r in ctx._affix_slot_links] == [
        AffixSlotLinkOutcome.LINKED]
    # Residual 17.1 hook must NOT re-wire slots (dual fire gone).
    categories._run_171_subpass(ctx, target, tag=None)
    assert msa.SlotsRC.add_log == [slot]


def test_apply_wires_infl_feats_and_continues_after_slot_failure():
    msa_ok = _TgtMSA("msa-ok")
    msa_feat = _TgtMSA("msa-feat")
    target = _FakeTarget({
        "msa-ok": msa_ok, "slot-1": _Obj("slot-1"),
        "msa-feat": msa_feat, "feat-1": _Obj("feat-1"), "val-1": _Obj("val-1"),
        "entry-ok": _Obj("entry-ok"), "entry-feat": _Obj("entry-feat"),
    })
    links = (
        dl.DeferredLink(
            kind=dl.DeferredLinkKind.MSA_SLOTS,
            owner_guid="msa-missing",
            endpoint_guids=("slot-gone",),
            payload={"entry_guid": "entry-present-but-msa-gone"},
        ),
        dl.DeferredLink(
            kind=dl.DeferredLinkKind.MSA_SLOTS,
            owner_guid="msa-ok",
            endpoint_guids=("slot-1",),
            payload={"entry_guid": "entry-ok"},
        ),
        dl.DeferredLink(
            kind=dl.DeferredLinkKind.MSA_INFL_FEATS,
            owner_guid="msa-feat",
            endpoint_guids=("feat-1", "val-1"),
            attr="InflFeatsOA",
            payload={
                "struc_guid": "struc-1", "type_guid": "",
                "entry_guid": "entry-feat",
                "specs": [{"spec_guid": "sp-1", "feature": "feat-1",
                           "value": "val-1"}],
            },
        ),
    )
    # entry present so MSA_MISSING is a real failure, not NOT_IN_RUN
    target._registry["entry-present-but-msa-gone"] = _Obj(
        "entry-present-but-msa-gone")
    plan = types.SimpleNamespace(
        identity_remap={},
        msa_owner_entry={
            "msa-missing": "entry-present-but-msa-gone",
            "msa-ok": "entry-ok",
            "msa-feat": "entry-feat",
        },
    )
    ctx = _ctx(plan)
    result = dl.apply(links, target, context=ctx)

    assert msa_ok.SlotsRC.add_log == [target.get_object_by_guid("slot-1")]
    assert msa_feat.InflFeatsOA is not None
    assert result.failures  # at least the missing-MSA slot failure
    # InflFeats still ran after the slot failure (continue schedule).
    pairs = {
        (cv.FeatureRA.guid, cv.ValueRA.guid)
        for cv in msa_feat.InflFeatsOA.FeatureSpecsOC
    }
    assert pairs == {("feat-1", "val-1")}


def test_preview_lines_section_lists_deferred_links():
    links = dl.links_from_bindings({"msa-1": ["slot-1"]}, {
        "msa-1": {"struc_guid": "s", "type_guid": "", "specs": [
            {"spec_guid": "sp", "feature": "f", "value": "v"}]},
    })
    lines = dl.preview_lines(links)
    assert any("msa_slots" in line for line in lines)
    assert any("msa_infl_feats" in line for line in lines)


def test_render_preview_extra_lines_includes_deferred_section():
    links = dl.links_from_bindings({"msa-1": ["slot-1"]}, {})
    plan = RunPlan(
        context=_ctx(),
        selection=Selection(categories={GrammarCategory.AFFIXES: True}),
        ws_mapping=WSMapping(entries=()),
        deferred_links=links,
    )
    lines = preview.render_preview_extra_lines(plan)
    assert any(line.startswith("[deferred] msa_slots") for line in lines)


def test_transfer_apply_deferred_links_helper_runs_once(monkeypatch):
    calls = []

    def _fake_apply(links, target, context=None):
        calls.append((tuple(links), target, context))
        return dl.DeferredLinkResult(applied_count=1)

    monkeypatch.setattr(dl, "apply", _fake_apply)
    link = dl.DeferredLink(
        kind=dl.DeferredLinkKind.MSA_SLOTS,
        owner_guid="msa-1", endpoint_guids=("slot-1",))
    plan = types.SimpleNamespace(deferred_links=(link,))
    ctx = _ctx(plan)
    result = transfer._apply_deferred_links(ctx, plan, target="TGT")
    assert result.applied_count == 1
    assert len(calls) == 1


def test_ensure_171_no_longer_wires_slots(monkeypatch):
    """Dual fire gone: residual 171 hook does not call _wire_msa_slots."""
    wire_calls = []
    monkeypatch.setattr(
        categories, "_wire_msa_slots",
        lambda *a, **k: wire_calls.append(1) or [])
    monkeypatch.setattr(
        categories, "_wire_msa_infl_feats",
        lambda *a, **k: wire_calls.append("infl") or [])
    monkeypatch.setattr(
        categories, "_wire_prod_restrictions", lambda *a, **k: [])
    ctx = _ctx(types.SimpleNamespace(
        msa_slot_bindings={"msa-1": ["slot-1"]},
        msa_infl_feat_bindings={},
        identity_remap={},
        msa_owner_entry={},
    ))
    categories._run_171_subpass(ctx, _FakeTarget({}), tag=None)
    assert wire_calls == []
