"""Issue #780 — SlotsRC snapshot read failure must not be silent in RunReport."""
from __future__ import annotations

import sys
from pathlib import Path

_SRC = Path(__file__).resolve().parents[2] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from gramtrans.Lib import transfer  # noqa: E402
from gramtrans.Lib.models import AffixSlotLinkOutcome, SkipReason  # noqa: E402


class _Obj:
    def __init__(self, guid):
        self.guid = guid


class _UnreadableColl:
    def __iter__(self):
        raise RuntimeError("SlotsRC unreadable on snapshot")


class _ReadableColl:
    def __init__(self, items=()):
        self.items = list(items)

    def Add(self, item):  # noqa: N802
        self.items.append(item)

    def Clear(self):  # noqa: N802
        self.items.clear()

    def __iter__(self):
        return iter(list(self.items))


class _SrcIA:
    def __init__(self, slots):
        self.SlotsRC = _ReadableColl(slots)


class _TgtIA:
    def __init__(self):
        self.SlotsRC = _UnreadableColl()


class _Sink:
    def Warning(self, m):  # noqa: N802
        pass

    def Info(self, m):  # noqa: N802
        pass


def test_snapshot_read_failure_reports_skip_dropped_and_link():
    s1, s2 = _Obj("s1"), _Obj("s2")
    src_ia = _SrcIA([_Obj("s1"), _Obj("s2")])
    new_ia = _TgtIA()
    dropped, links = [], []
    skips = transfer._overwrite_msa_slots(
        src_ia, new_ia, {"s1": s1, "s2": s2},
        src_msa_guid="msa-src", entry_guid="entry-1",
        report_sink=_Sink(), dropped=dropped, affix_slot_links=links)
    assert len(skips) == 2
    assert {s.source_guid for s in skips} == {"s1", "s2"}
    assert all(s.reason is SkipReason.DEPENDENCY_UNRESOLVED for s in skips)
    assert {d.item_guid for d in dropped} == {"s1", "s2"}
    assert len(links) == 1
    rec = links[0]
    assert rec.outcome is AffixSlotLinkOutcome.WRITE_FAILED
    assert rec.unwritten_slot_guids == ("s1", "s2")
    assert "unreadable" in rec.detail.lower() or "Snapshot" in rec.detail