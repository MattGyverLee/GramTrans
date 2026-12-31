"""Issue #977: KL-010-1 untraversed guard when static ClassName is hidden."""

from __future__ import annotations

from _fakes_phonology import FakePhoneme, FakePhonSource, FakeRule

from gramtrans.Lib.models import GrammarCategory as GC
from gramtrans.Lib.selection import (
    build_phonology_inventory,
    phonology_uses_untraversed_rules,
)


class _LiveShapedMetathesis(FakeRule):
    """Mimics a live LCM rule: ICmObject would expose ClassName, static wrapper would not."""

    def __init__(self, guid: str, name: str = "metathesis"):
        super().__init__(guid, name, class_name="PhMetathesisRule")
        # pythonnet static wrappers often hide ClassName on the proxy itself.
        del self.ClassName
        self.class_name = "PhMetathesisRule"


def test_untraversed_guard_sees_metathesis_without_static_classname():
    p1 = FakePhoneme("ph1", "p")
    meta = _LiveShapedMetathesis("rm")
    inv = build_phonology_inventory(FakePhonSource(phonemes=[p1], rules=[meta]))
    assert "rm" in inv.untraversed_rule_guids
    assert phonology_uses_untraversed_rules(inv, {"rm"}) is True


def test_regular_rule_still_not_untraversed_when_classname_hidden():
    p1 = FakePhoneme("ph1", "p")

    class _LiveShapedRegular(FakeRule):
        def __init__(self, guid: str):
            super().__init__(guid, "reg", class_name="PhRegularRule")
            del self.ClassName
            self.class_name = "PhRegularRule"

    reg = _LiveShapedRegular("rr")
    inv = build_phonology_inventory(FakePhonSource(phonemes=[p1], rules=[reg]))
    assert "rr" not in inv.untraversed_rule_guids
    assert phonology_uses_untraversed_rules(inv, {"rr"}) is False