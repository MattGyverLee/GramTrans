"""Issue #778: example translation drops reach exec_skips with throwaway dropped=[]."""
from __future__ import annotations

from gramtrans.Lib import owned
from gramtrans.Lib.models import GrammarCategory, SkipReason

from test_issue313_example_sync_rejections import KNOWN, _ExampleOps, _setup, _tr
from test_issue318_untyped_example_translations import _LegacyExampleOps
from test_owned_object_walk import _FakeExample, _NewSense


def test_untyped_translation_reaches_exec_skips_with_throwaway_dropped_list():
    ex = _FakeExample(
        "ex",
        translations=(
            _tr("untyped", None),
            _tr("typed", KNOWN),
        ),
    )
    src_sense, target, template_ctx = _setup([ex])
    ctx = template_ctx
    exec_skips: list = []
    object.__setattr__(ctx, "_exec_skips", exec_skips)
    target.Examples = _LegacyExampleOps(known=(KNOWN,))
    new_sense = _NewSense()
    throwaway: list = []
    owned.walk_owned_children(src_sense, new_sense, ctx, "tag", {}, throwaway)

    assert throwaway == []
    assert len(exec_skips) == 1
    skip = exec_skips[0]
    assert skip.category is GrammarCategory.SENSE
    assert skip.source_guid == "untyped"
    assert skip.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "TranslationsOC" in skip.detail
    assert "example translation without type not copied" in skip.detail