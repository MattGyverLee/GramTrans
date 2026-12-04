"""Issue #292 live gate — owner feat-strucs + matched NC via deferred_links.

WRITE PATH: only when live FLEx projects are available. Skips otherwise.
Host-free structural coverage lives in ``test_deferred_links_292.py``.
"""
from __future__ import annotations

import os

import pytest

pytestmark = [pytest.mark.integration, pytest.mark.requires_live_project]

_LIVE = os.environ.get("FLEXLIBS_REQUIRE_LIVE") == "1"


@pytest.mark.skipif(not _LIVE, reason="needs FLEXLIBS_REQUIRE_LIVE=1 + FLEx")
def test_deferred_links_include_owner_feat_and_matched_nc_kinds():
    """Live: a full-ish Move reports OWNER_FEAT_STRUCS / MATCHED_NC_SEGMENTS
    deferred-link plan rows when the source has those structures / matched
    starter NCs.
    """
    from harness import full_run  # type: ignore
    from gramtrans.Lib.models import GrammarCategory as GC, Selection

    selection = Selection(
        categories={
            GC.STEMS: True,
            GC.AFFIXES: True,
            GC.NATURAL_CLASSES: True,
            GC.PHONEMES: True,
            GC.INFLECTION_FEATURES: True,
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
    # At least one of the #292 kinds should appear on a lexicon that carries
    # stem MsFeatures / key-matched Vowels (Mbugwe does for both).
    assert kinds & {"owner_feat_strucs", "matched_nc_segments"}, (
        "expected OWNER_FEAT_STRUCS and/or MATCHED_NC_SEGMENTS on "
        f"deferred_links; got {sorted(kinds)}"
    )
