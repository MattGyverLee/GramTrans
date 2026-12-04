"""Issue #293 live gate — LexEntryRef create/wire via deferred_links.

WRITE PATH: only when live FLEx projects are available. Skips otherwise.
Host-free structural coverage lives in ``test_deferred_links_293.py``.
"""
from __future__ import annotations

import os

import pytest

pytestmark = [pytest.mark.integration, pytest.mark.requires_live_project]

_LIVE = os.environ.get("FLEXLIBS_REQUIRE_LIVE") == "1"


@pytest.mark.skipif(not _LIVE, reason="needs FLEXLIBS_REQUIRE_LIVE=1 + FLEx")
def test_deferred_links_include_entryref_create_and_wire_kinds():
    """Live: a lexicon Move reports ENTRYREF_CREATE / ENTRYREF_WIRE deferred
    link plan rows when the source has complex forms / variants.
    """
    from harness import full_run  # type: ignore
    from gramtrans.Lib.models import GrammarCategory as GC, Selection

    selection = Selection(
        categories={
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
    assert kinds & {"entryref_create", "entryref_wire"}, (
        "expected ENTRYREF_CREATE and/or ENTRYREF_WIRE on "
        f"deferred_links; got {sorted(kinds)}"
    )
