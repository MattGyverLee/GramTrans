"""Issue #293: LexEntryRef create/wire behind deferred_links.

Covers SCHEDULE growth after #292 kinds, plan/apply, Preview lines, dual-fire
removal of residual `_ensure_entryref_passes` / STEMS-tail `_run_tail_once`,
and partial-failure continuation.
"""
from __future__ import annotations

import inspect
import types

from gramtrans.Lib import categories, deferred_links as dl, preview, transfer
from gramtrans.Lib.models import (
    GrammarCategory,
    RunContext,
    RunPlan,
    Selection,
    WSMapping,
)

from _fakes_entryref import FakeLexeme, ctx_create_and_wire, ref_record
from test_issue114_entryref_value_fields import (  # noqa: F401 -- fixture + fakes
    _Entry, _MultiString, _Ref, _Target, _stub_lcm,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _ctx(plan=None):
    ctx = RunContext(
        source_handle=object(),
        source_project_name="Src",
        source_project_path="/src", target_handle=object(),
        target_project_name="Tgt", target_project_path="/tgt",
        run_id="GT-20261204-293000", started_at="2026-12-04T00:00:00",
    )
    if plan is not None:
        object.__setattr__(ctx, "_run_plan", plan)
    object.__setattr__(ctx, "_exec_skips", [])
    object.__setattr__(ctx, "_dropped", [])
    object.__setattr__(ctx, "_ws_map", None)
    return ctx


def _entryref_links(create_bindings, wire_bindings=None):
    return dl.links_from_bindings(
        entryref_create_bindings=create_bindings,
        lexentry_ref_bindings=wire_bindings or {},
    )


# ---------------------------------------------------------------------------
# SCHEDULE + links_from_bindings
# ---------------------------------------------------------------------------

def test_schedule_appends_entryref_create_then_wire_after_292():
    # #294 prepends INFL_FEATURE_LINKS and appends the remaining ladder;
    # entryref create/wire stay ordered after matched NC.
    assert dl.DeferredLinkKind.ENTRYREF_CREATE in dl.SCHEDULE
    assert dl.DeferredLinkKind.ENTRYREF_WIRE in dl.SCHEDULE
    assert dl.SCHEDULE.index(dl.DeferredLinkKind.MATCHED_NC_SEGMENTS) < (
        dl.SCHEDULE.index(dl.DeferredLinkKind.ENTRYREF_CREATE))
    assert dl.SCHEDULE.index(dl.DeferredLinkKind.ENTRYREF_CREATE) < (
        dl.SCHEDULE.index(dl.DeferredLinkKind.ENTRYREF_WIRE))
    assert dl.SCHEDULE.index(dl.DeferredLinkKind.ENTRYREF_WIRE) < (
        dl.SCHEDULE.index(dl.DeferredLinkKind.COMPLEX_FEATURE_TYPE_RA))


def test_links_from_bindings_emits_entryref_create_and_wire():
    create = {
        "entry-1": [ref_record(
            "ref-1", ref_type=1,
            components=["stem-a", "stem-b"],
            primaries=["stem-a"],
        )],
    }
    wire = {
        "entry-1": {
            "ComponentLexemesRS": ["stem-a", "stem-b"],
            "PrimaryLexemesRS": ["stem-a"],
        },
    }
    links = _entryref_links(create, wire)
    kinds = [link.kind for link in links]
    assert dl.DeferredLinkKind.ENTRYREF_CREATE in kinds
    assert dl.DeferredLinkKind.ENTRYREF_WIRE in kinds
    create_link = next(
        link for link in links
        if link.kind is dl.DeferredLinkKind.ENTRYREF_CREATE)
    assert create_link.owner_guid == "entry-1"
    assert create_link.endpoint_guids == ("ref-1",)
    assert create_link.payload["records"][0]["ref_guid"] == "ref-1"
    wire_link = next(
        link for link in links
        if link.kind is dl.DeferredLinkKind.ENTRYREF_WIRE)
    assert wire_link.owner_guid == "entry-1"
    assert "stem-a" in wire_link.endpoint_guids
    assert "stem-b" in wire_link.endpoint_guids


# ---------------------------------------------------------------------------
# apply
# ---------------------------------------------------------------------------

def test_apply_creates_then_wires_entryref(_stub_lcm):
    """C1 creates the container; C2 wires ComponentLexemesRS — once via apply."""
    stem = FakeLexeme("stem-a")
    target = _Target({"entry-1": _Entry("entry-1"), "stem-a": stem})
    create = {
        "entry-1": [ref_record(
            "ref-1", ref_type=1, components=["stem-a"], primaries=["stem-a"],
            hide_minor_entry=1, summary={"en": "gloss"},
        )],
    }
    wire = {
        "entry-1": {
            "ComponentLexemesRS": ["stem-a"],
            "PrimaryLexemesRS": ["stem-a"],
        },
    }
    links = _entryref_links(create, wire)
    plan = types.SimpleNamespace(
        entryref_create_bindings=create,
        lexentry_ref_bindings=wire,
        identity_remap={},
        in_plan_entries={},
        deferred_links=links,
        msa_owner_entry={},
    )
    ctx = _ctx(plan)
    result = dl.apply(links, target, context=ctx)
    assert result.applied_count >= 1
    entry = target.get_object_by_guid("entry-1")
    assert len(entry.EntryRefsOS) == 1
    ref = list(entry.EntryRefsOS)[0]
    assert ref.guid == "ref-1"
    assert ref.HideMinorEntry == 1
    assert [x.guid for x in ref.ComponentLexemesRS] == ["stem-a"]


def test_apply_entryref_wire_continues_after_create_failure(monkeypatch):
    """Partial failure: create raise must not abort the wire kind."""
    calls = []

    def _boom(*_a, **_k):
        calls.append("create")
        raise RuntimeError("create boom")

    def _ok(*_a, **_k):
        calls.append("wire")
        return []

    monkeypatch.setattr(categories, "_run_entryref_create_pass", _boom)
    monkeypatch.setattr(categories, "_run_post_pass_a", _ok)

    links = (
        dl.DeferredLink(
            kind=dl.DeferredLinkKind.ENTRYREF_CREATE,
            owner_guid="entry-1",
            endpoint_guids=("ref-1",),
            attr="EntryRefsOS",
            payload={"records": [ref_record("ref-1")]},
        ),
        dl.DeferredLink(
            kind=dl.DeferredLinkKind.ENTRYREF_WIRE,
            owner_guid="entry-1",
            endpoint_guids=("stem-a",),
            attr="ComponentLexemesRS",
            payload={
                "wire": {"ComponentLexemesRS": ["stem-a"],
                         "PrimaryLexemesRS": []},
                "records": [ref_record("ref-1", components=["stem-a"])],
            },
        ),
    )
    ctx = _ctx(types.SimpleNamespace(
        identity_remap={}, entryref_create_bindings={},
        lexentry_ref_bindings={}, in_plan_entries={},
    ))
    result = dl.apply(links, target=object(), context=ctx)
    assert calls == ["create", "wire"]
    assert any(f.kind is dl.DeferredLinkKind.ENTRYREF_CREATE
               for f in result.failures)
    assert result.applied_count >= 1  # wire counted


def test_preview_lines_include_entryref_kinds():
    links = _entryref_links(
        {"entry-1": [ref_record("ref-1", components=["stem-a"])]},
        {"entry-1": {"ComponentLexemesRS": ["stem-a"],
                     "PrimaryLexemesRS": []}},
    )
    lines = dl.preview_lines(links)
    assert any("entryref_create" in line for line in lines)
    assert any("entryref_wire" in line for line in lines)


def test_render_preview_extra_lines_includes_entryref():
    links = _entryref_links(
        {"entry-1": [ref_record("ref-1")]},
        {"entry-1": {"ComponentLexemesRS": ["stem-a"],
                     "PrimaryLexemesRS": []}},
    )
    plan = RunPlan(
        context=_ctx(),
        selection=Selection(categories={GrammarCategory.STEMS: True}),
        ws_mapping=WSMapping(entries=()),
        deferred_links=links,
    )
    lines = preview.render_preview_extra_lines(plan)
    assert any(line.startswith("[deferred] entryref_create") for line in lines)
    assert any(line.startswith("[deferred] entryref_wire") for line in lines)


def test_ensure_stub_is_noop_and_execute_uses_deferred_links():
    """Dual fire gone: residual ensure stub does nothing; execute calls apply."""
    body = inspect.getsource(transfer.execute)
    assert "_apply_deferred_links(" in body
    assert "_ensure_entryref_passes(exec_ctx" not in body

    stems_body = inspect.getsource(categories.stems_execute_action)
    # Docstring may mention the retired tail; the body must not call it.
    assert "_run_tail_once(" not in stems_body
    assert "_run_entryref_create_pass(" not in stems_body
    assert "_run_post_pass_a(" not in stems_body

    class _Ctx:
        pass

    ctx = _Ctx()
    transfer._ensure_entryref_passes(ctx, object(), None, [])
    assert not hasattr(ctx, "_did_entryref_create_pass")
    assert not hasattr(ctx, "_did_post_pass_a")


def test_zero_action_rerun_via_deferred_links_merges_values(_stub_lcm):
    """0-action re-run still merges HideMinorEntry / Summary via deferred apply."""
    existing = _Ref("ref-1", hide=0, summary=_MultiString({10: "old"}))
    target = _Target({"entry-1": _Entry("entry-1", refs=[existing])})
    create = {
        "entry-1": [ref_record(
            "ref-1", hide_minor_entry=1, summary={"en": "edited"})],
    }
    links = _entryref_links(create, {})
    plan = types.SimpleNamespace(
        entryref_create_bindings=create,
        lexentry_ref_bindings={},
        identity_remap={},
        in_plan_entries={},
        deferred_links=links,
        msa_owner_entry={},
        actions=[],
    )
    ctx = _ctx(plan)
    dl.apply(links, target, context=ctx)
    assert existing.HideMinorEntry == 1
    assert existing.Summary.get_String(10).Text == "edited"
    assert target.factory.created == []
