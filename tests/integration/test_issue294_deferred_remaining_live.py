"""Issue #294 live gate — remaining Deferred Link ladder.

WRITE PATH: only when live FLEx projects are available. Skips otherwise.
Host-free structural coverage lives in ``test_deferred_links_294.py``.
"""
from __future__ import annotations

import os

import pytest

pytestmark = [pytest.mark.integration, pytest.mark.requires_live_project]

_LIVE = os.environ.get("FLEXLIBS_REQUIRE_LIVE") == "1"


@pytest.mark.skipif(not _LIVE, reason="needs FLEXLIBS_REQUIRE_LIVE=1 + FLEx")
def test_deferred_links_schedule_covers_remaining_kinds_on_live_plan():
    """Live: a grammar Move plan carries the #294 Deferred Link kinds when
    the source has complex features / struct types / rules in scope.
    """
    from harness import full_run  # type: ignore
    from gramtrans.Lib.models import GrammarCategory as GC, Selection

    selection = Selection(
        categories={
            GC.GRAM_CATEGORIES: True,
            GC.INFLECTION_FEATURES: True,
            GC.FEATURE_STRUCT_TYPES: True,
            GC.PHONOLOGICAL_RULES: True,
            GC.STEMS: True,
            GC.AFFIXES: True,
        },
        include_closure=True,
    )
    report = full_run.run_full_transfer(
        "Mbugwe LizzieHC practice", "Target",
        r"C:\ProgramData\SIL\FieldWorks\Projects\Target",
        ws_mapping_mode="full",
        selection_transform=lambda _full: selection,
    )
    deferred = list(getattr(report, "deferred_links", ()) or ())
    kinds = {
        getattr(getattr(d, "kind", None), "value", "")
        for d in deferred
    }
    # Late-rule sentinel is always planned; infl-feat sentinel/links when
    # categories are selected. TypeRA / FeaturesRS depend on source content.
    assert "late_rule_refs" in kinds, (
        f"expected LATE_RULE_REFS on deferred_links; got {sorted(kinds)}"
    )
    assert "infl_feature_links" in kinds, (
        f"expected INFL_FEATURE_LINKS on deferred_links; got {sorted(kinds)}"
    )
