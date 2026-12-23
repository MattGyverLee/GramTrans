"""Issue #655 — missing source semantic domain reaches exec_skips."""
from __future__ import annotations

from gramtrans.Lib import categories
from gramtrans.Lib.models import (
    ActionOutcome,
    GrammarCategory,
    PlannedAction,
    RunContext,
    SkipReason,
    WSMapping,
)


class _Item:
    def __init__(self, guid: str):
        self.guid = guid


class _List:
    def __init__(self, items=()):
        self._items = list(items)


class _LangProject:
    def __init__(self, domains=()):
        self.SemanticDomainListOA = _List(domains)


class _Cache:
    def __init__(self, domains=()):
        self.LangProject = _LangProject(domains)


class _Proj:
    def __init__(self, domains=()):
        self.Cache = _Cache(domains)


def test_semantic_domains_missing_source_object_sinks_to_exec_skips(monkeypatch):
    monkeypatch.setattr(categories, "_guid_str_from",
                        lambda o: str(getattr(o, "guid", "")).lower())

    src = _Proj([_Item("sd-other")])
    tgt = _Proj([])
    exec_skips = []
    ctx = RunContext(
        source_handle=src, source_project_name="S", source_project_path="/s",
        target_handle=tgt, target_project_name="T", target_project_path="/t",
        run_id="GT-20261223-185100", started_at="2026-12-23T18:51:00",
    )
    object.__setattr__(ctx, "_exec_skips", exec_skips)
    missing_guid = "sd-missing"
    action = PlannedAction(
        category=GrammarCategory.SEMANTIC_DOMAINS,
        source_guid=missing_guid,
        intended_target_guid=missing_guid,
        summary="x",
    )

    result = categories.semantic_domains_execute_action(action, ctx, WSMapping(), None)

    assert isinstance(result, ActionOutcome)
    assert result.status == "skipped"
    assert result.recorded is True
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.SEMANTIC_DOMAINS
    assert sk.source_guid == missing_guid
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED