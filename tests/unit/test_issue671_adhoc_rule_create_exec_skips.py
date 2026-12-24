"""Issue #671: adhoc/compound rule-shell _create_with_guid failure reaches exec_skips."""
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from gramtrans.Lib import categories
from gramtrans.Lib.models import (
    ActionOutcome,
    GrammarCategory,
    PlannedAction,
    RunContext,
    SkipReason,
    WSMapping,
)


class _FakeAlloRule:
    def __init__(self, rule_guid: str) -> None:
        self.guid = rule_guid.lower()
        self.ClassName = "MoAlloAdhocProhib"


def test_create_with_guid_failure_sinks_to_exec_skips(monkeypatch):
    exec_skips: list = []
    ctx = RunContext(
        source_handle=SimpleNamespace(
            MorphRules=SimpleNamespace(
                GetSyncableProperties=lambda _r: {},
                ApplySyncableProperties=lambda *_a, **_k: None,
            ),
        ),
        source_project_name="Src",
        source_project_path="/s",
        target_handle=SimpleNamespace(
            Cache=SimpleNamespace(
                LangProject=SimpleNamespace(
                    MorphologicalDataOA=SimpleNamespace(
                        AdhocCoProhibitionsOC=[],
                        CompoundRulesOS=[],
                    ),
                ),
            ),
            MorphRules=SimpleNamespace(
                GetSyncableProperties=lambda _r: {},
                ApplySyncableProperties=lambda *_a, **_k: None,
            ),
        ),
        target_project_name="Tgt",
        target_project_path="/t",
        run_id="GT-671",
        started_at="2026-12-24T00:00:00",
    )
    object.__setattr__(ctx, "_exec_skips", exec_skips)

    rule_guid = "adhoc-create-fail-671"
    create_msg = (
        "Factory IMoAlloAdhocProhibFactory Create(Guid) failed for GUID "
        f"{rule_guid}: duplicate guid"
    )
    src_rule = _FakeAlloRule(rule_guid)

    monkeypatch.setattr(categories, "_guid_str_from", lambda obj: getattr(obj, "guid", ""))
    monkeypatch.setattr(
        categories, "_rules_enumerate_all", lambda _src: iter([src_rule]))
    monkeypatch.setattr(
        categories, "_rule_subclass_info",
        lambda _r: ("MoAlloAdhocProhib", object(), {}))

    def _raise_create(*_a, **_k):
        raise RuntimeError(create_msg)

    monkeypatch.setattr(categories, "_create_with_guid", _raise_create)

    def _must_not_sync(*_a, **_k):
        pytest.fail("MorphRules sync must not run when create failed")

    monkeypatch.setattr(
        categories, "_copy_supplemental_scalars_ctx", _must_not_sync)

    lcm_mock = MagicMock()
    lcm_mock.ICmObject = lambda o: o
    action = PlannedAction(
        category=GrammarCategory.ADHOC_COMPOUND_RULES,
        source_guid=rule_guid,
        intended_target_guid=rule_guid,
        summary="allo adhoc",
    )

    with patch.dict("sys.modules", {"SIL": lcm_mock, "SIL.LCModel": lcm_mock}):
        outcome = categories.adhoc_compound_rules_execute_action(
            action, ctx, WSMapping(entries=()), "tag",
        )

    assert isinstance(outcome, ActionOutcome)
    assert outcome.recorded is True
    assert len(exec_skips) == 1
    skip = exec_skips[0]
    assert skip.category == GrammarCategory.ADHOC_COMPOUND_RULES
    assert skip.source_guid == rule_guid
    assert skip.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert create_msg in skip.detail