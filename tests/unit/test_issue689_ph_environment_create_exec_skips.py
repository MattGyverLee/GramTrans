"""Issue #689: environment shell _create_with_guid failure reaches exec_skips."""
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import patch

from gramtrans.Lib import categories
from gramtrans.Lib.models import (
    ActionOutcome,
    GrammarCategory,
    PlannedAction,
    RunContext,
    SkipReason,
    WSMapping,
)


def test_create_with_guid_failure_sinks_to_exec_skips(monkeypatch):
    exec_skips: list = []
    ctx = RunContext(
        source_handle=SimpleNamespace(
            Environments=SimpleNamespace(GetAll=lambda: [object()]),
        ),
        source_project_name="Src",
        source_project_path="/s",
        target_handle=SimpleNamespace(
            Cache=SimpleNamespace(
                LangProject=SimpleNamespace(
                    PhonologicalDataOA=SimpleNamespace(EnvironmentsOS=[]),
                ),
            ),
        ),
        target_project_name="Tgt",
        target_project_path="/t",
        run_id="GT-689",
        started_at="2026-12-24T11:50:00",
    )
    object.__setattr__(ctx, "_exec_skips", exec_skips)

    env_guid = "env-create-fail-689"
    create_msg = (
        "Factory IPhEnvironmentFactory Create(Guid) failed for GUID "
        f"{env_guid}: duplicate guid"
    )

    monkeypatch.setattr(categories, "_guid_str_from", lambda _r: env_guid)

    def _raise_create(*_a, **_k):
        raise RuntimeError(create_msg)

    monkeypatch.setattr(categories, "_create_with_guid", _raise_create)

    lcm_mock = type("LCM", (), {"IPhEnvironmentFactory": object()})()
    lcm_mock.SIL = lcm_mock  # patch.dict shape

    action = PlannedAction(
        category=GrammarCategory.PH_ENVIRONMENT,
        source_guid=env_guid,
        intended_target_guid=env_guid,
        summary="environment",
    )

    with patch.dict("sys.modules", {"SIL": lcm_mock, "SIL.LCModel": lcm_mock}):
        outcome = categories.ph_environment_execute_action(
            action, ctx, WSMapping(entries=()), "tag",
        )

    assert isinstance(outcome, ActionOutcome)
    assert outcome.recorded is True
    assert len(exec_skips) == 1
    skip = exec_skips[0]
    assert skip.category == GrammarCategory.PH_ENVIRONMENT
    assert skip.source_guid == env_guid
    assert skip.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert create_msg in skip.detail