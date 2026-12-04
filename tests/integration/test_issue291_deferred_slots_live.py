"""Issue #291 live gate — AFFIXES without AFFIX_TEMPLATES still get slot links.

When endpoints (affix MSA + slot) exist in the destination, Deferred Links
apply SlotsRC once after the leaf walk without depending on the
AFFIX_TEMPLATES tail / `_ensure_171_subpass` dual fire.

WRITE PATH: only when live FLEx projects are available. Skips otherwise.
"""
from __future__ import annotations

import os

import pytest

pytestmark = [pytest.mark.integration, pytest.mark.requires_live_project]

_LIVE = os.environ.get("FLEXLIBS_REQUIRE_LIVE") == "1"


@pytest.mark.skipif(not _LIVE, reason="needs FLEXLIBS_REQUIRE_LIVE=1 + FLEx")
def test_affixes_without_templates_still_get_slot_links_via_deferred_links():
    """Host-free structural twin is in test_deferred_links_171.py.

    Live: transfer AFFIXES (+ needed SLOTS via closure) without selecting
    AFFIX_TEMPLATES and assert at least one transferred MoInflAffMsa has
    non-empty SlotsRC when the source MSA had slots and those slots arrived.
    """
    from harness import full_run  # type: ignore
    from gramtrans.Lib.models import GrammarCategory as GC, Selection

    selection = Selection(
        categories={GC.AFFIXES: True, GC.SLOTS: True},
        include_closure=True,
    )
    # Projects/paths follow the throwaway Target restore convention used by
    # other 038 live gates; this module only runs under FLEXLIBS_REQUIRE_LIVE.
    report = full_run.run_full_transfer(
        "Mbugwe LizzieHC practice", "Target",
        r"C:\ProgramData\SIL\FieldWorks\Projects\Target",
        ws_mapping_mode="full",
        selection_transform=lambda _full: selection,
    )
    links = list(getattr(report, "affix_slot_links", ()) or ())
    linked = [r for r in links
              if getattr(getattr(r, "outcome", None), "name", "") == "LINKED"]
    assert linked, (
        "AFFIXES+SLOTS without AFFIX_TEMPLATES produced no LINKED slot "
        "records; deferred_links.apply did not wire SlotsRC"
    )
    deferred = list(getattr(report, "deferred_links", ()) or ())
    assert any(getattr(getattr(d, "kind", None), "value", "") == "msa_slots"
               for d in deferred)
