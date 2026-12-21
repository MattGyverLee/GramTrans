"""Issue #460 -- Preview entry-reference planning reaches exec_skips when the
closure-local dropped list is unwired but ``context._exec_skips`` is."""
from __future__ import annotations

import test_owned_object_walk as w

from gramtrans.Lib import owned
from gramtrans.Lib.models import SkipReason


def _cyclic_sense_tree():
    """Sub-sense whose SensesOS points back to itself (same GUID on stack)."""
    loop = w._FakeSourceSense("cycle", gloss="loop")
    loop.SensesOS = [loop]
    top = w._FakeSourceSense("top", gloss="top", sub_senses=(loop,))
    return top


def test_plan_entry_reference_passes_none_dropped_when_exec_skips_wired():
    ctx = w._FakeContext(w._FakeProject(), w._FakeProject())
    object.__setattr__(ctx, "_exec_skips", [])
    owned.plan_owned_object_decisions(_cyclic_sense_tree(), ctx, {}, None)
    assert len(ctx._exec_skips) == 1
    sk = ctx._exec_skips[0]
    assert sk.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert "cyclic owned-object reference" in sk.detail
    assert sk.source_guid == "cycle"


def test_plan_owned_cyclic_still_appends_local_dropped():
    dropped: list = []
    ctx = w._FakeContext(w._FakeProject(), w._FakeProject())
    owned.plan_owned_object_decisions(_cyclic_sense_tree(), ctx, {}, dropped)
    assert len(dropped) == 1
    assert dropped[0].reason == "cyclic owned-object reference"
    assert dropped[0].item_guid == "cycle"