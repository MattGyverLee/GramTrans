"""Issue #902: text container SetIsTranslated / SetAbbreviation failures reach dropped/exec_skips."""

from types import SimpleNamespace

from gramtrans.Lib import texts
from gramtrans.Lib.models import GrammarCategory, SkipReason, TextTransferPlan


class _TextOps:
    def __init__(self, *, fail_abbrev=None, fail_translated=False):
        self._fail_abbrev = fail_abbrev
        self._fail_translated = fail_translated
        self.translated_calls = 0
        self.abbrev_calls = 0

    def SetAbbreviation(self, text, value):
        self.abbrev_calls += 1
        if self._fail_abbrev is not None and value == self._fail_abbrev:
            raise RuntimeError("SetAbbreviation boom")

    def SetIsTranslated(self, text, value):
        self.translated_calls += 1
        if self._fail_translated:
            raise RuntimeError("SetIsTranslated boom")


def _plan(**kwargs):
    defaults = dict(
        source_guid="text-guid",
        title="Demo Text",
        abbreviation="abbr-boom",
        is_translated=True,
        paragraphs=[],
    )
    defaults.update(kwargs)
    return TextTransferPlan(**defaults)


def test_set_is_translated_failure_without_dropped_uses_exec_skips():
    plan = _plan(abbreviation="")
    text_ops = _TextOps(fail_translated=True)
    exec_skips = []
    ctx = SimpleNamespace(_exec_skips=exec_skips)

    texts._apply_text_container_field(
        lambda: text_ops.SetIsTranslated(object(), plan.is_translated),
        field_name="IsTranslated",
        plan=plan,
        dropped=None,
        ctx=ctx,
    )

    assert text_ops.translated_calls == 1
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.TEXTS
    assert sk.source_guid == "text-guid"
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "IsTranslated" in sk.detail


def test_set_abbreviation_failure_records_drop_when_collector_present():
    plan = _plan()
    text_ops = _TextOps(fail_abbrev="abbr-boom")
    dropped = []

    texts._set_if(
        text_ops, "SetAbbreviation", object(), plan.abbreviation,
        dropped=dropped,
        ctx=None,
        owner_guid=plan.source_guid,
        owner_label=plan.title,
        field_name="Abbreviation",
    )

    assert text_ops.abbrev_calls == 1
    assert len(dropped) == 1
    assert dropped[0].owner_kind == "Text"
    assert dropped[0].field_name == "Abbreviation"
    assert dropped[0].item_name == "abbr-boom"
    assert "Abbreviation set failed" in dropped[0].reason