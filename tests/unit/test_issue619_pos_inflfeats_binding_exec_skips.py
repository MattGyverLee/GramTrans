"""Issue #619 — missing feature_category_links binding reaches extra_skips."""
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


class _FakePOS:
    def __init__(self, guid: str) -> None:
        self.guid = guid


class _FakePOSOps:
    def __init__(self, poses=()) -> None:
        self._poses = list(poses)

    def GetAll(self, recursive=True):
        return list(self._poses)


class _FakeProject:
    def __init__(self, poses=()) -> None:
        self.POS = _FakePOSOps(poses)


def test_pos_inflfeats_missing_binding_sinks_to_exec_skips(monkeypatch):
    pos = _FakePOS("pos-619")
    src = _FakeProject(poses=(pos,))
    tgt = _FakeProject(poses=(pos,))
    monkeypatch.setattr(categories, "_guid_str_from", lambda o: str(getattr(o, "guid", "")).lower())
    monkeypatch.setattr(categories, "_source_pos_by_guid", lambda _s, _g: pos)
    monkeypatch.setattr(
        categories,
        "_resolve_target_pos",
        lambda _t, _g, **kw: pos,
    )

    exec_skips = []
    ctx = RunContext(
        source_handle=src,
        source_project_name="S",
        source_project_path="/s",
        target_handle=tgt,
        target_project_name="T",
        target_project_path="/t",
        run_id="GT-20261223-005000",
        started_at="2026-12-23T00:50:00",
    )
    object.__setattr__(ctx, "_exec_skips", exec_skips)
    compound = "pos-619::feat-619"
    action = PlannedAction(
        category=GrammarCategory.POS_INFLECTABLE_FEATS,
        source_guid=compound,
        intended_target_guid=compound,
        summary="x",
    )

    result = categories.pos_inflectable_feats_execute_action(
        action, ctx, WSMapping(), None,
    )

    assert isinstance(result, ActionOutcome)
    assert result.status == "skipped"
    assert result.recorded is True
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.POS_INFLECTABLE_FEATS
    assert sk.source_guid == compound
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "feature_category_links" in sk.detail