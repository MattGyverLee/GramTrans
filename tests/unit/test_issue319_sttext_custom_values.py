"""Issue #319: multiparagraph (OwningAtomic / StText) custom-field values copy."""
from __future__ import annotations

import itertools

from gramtrans.Lib import custom_values
from test_issue306_custom_values import Obj, Project, run, selection

_hvos = itertools.count(1000)


def _st_text(*paragraphs: str):
    return Obj(next(_hvos), ClassName="StText", paragraphs=list(paragraphs))


def test_multiparagraph_sttext_copies_ordered_paragraphs():
    st_src = _st_text("First paragraph.", "Second paragraph.")
    st_tgt = _st_text()
    src, new = Obj("e"), Obj("e")
    source = Project([(1, "LexEntry", "Long notes", 23)], items=[st_src])
    target = Project([(2, "LexEntry", "Long notes", 23)], items=[st_tgt])
    source.sda.values[src.Hvo, 1] = st_src.Hvo
    target.sda.values[new.Hvo, 2] = st_tgt.Hvo
    (count,), dropped = run(source, target, "LexEntry", src, new)
    assert dropped == []
    assert st_tgt.paragraphs == ["First paragraph.", "Second paragraph."]
    assert (count.filled, count.dropped) == (1, 0)


def test_multiparagraph_preview_counts_without_writes():
    st_src = _st_text("Only preview.")
    src = Obj("e")
    source = Project([(1, "LexEntry", "Long notes", 23)], items=[st_src])
    target = Project([(2, "LexEntry", "Long notes", 23)])
    source.sda.values[src.Hvo, 1] = st_src.Hvo
    filler = custom_values.build(
        source, target, selection(), {}, write=False)
    dropped = []
    filler.fill("LexEntry", src, None, dropped, owner_guid="g")
    assert target.sda.writes == []
    assert not dropped
    assert filler.counts()[0].planned == 1


def test_non_sttext_owning_atomic_still_reports_drop():
    other = Obj("x", ClassName="FsFeatStruc")
    src, new = Obj("e"), Obj("e")
    source = Project([(1, "LexEntry", "F", 23)], items=[other])
    target = Project([(2, "LexEntry", "F", 23)])
    source.sda.values[src.Hvo, 1] = other.Hvo
    (count,), dropped = run(source, target, "LexEntry", src, new)
    assert count.filled == 0 and count.dropped == 1
    assert "not supported" in dropped[0].reason