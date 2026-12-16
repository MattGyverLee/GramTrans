"""Issue #318: untyped example translations must not vanish without a drop record.

flexicon before 4.14.0 skipped any ``TranslationsOC`` row with no resolvable
``TypeRA`` (warning only). GramTrans reconciles the sync payload against what
landed on the created target example and reports each missing row.
"""
from __future__ import annotations

from test_issue313_example_sync_rejections import (
    KNOWN,
    _ExampleOps,
    _setup,
    _tr,
    _walk,
)
from test_owned_object_walk import _FakeExample

from gramtrans.Lib import owned


class _LegacyExampleOps(_ExampleOps):
    """flexicon pre-4.14: rows with no ``TypeRA`` were skipped during apply."""

    def _write_translations_to_example(self, obj, props):
        typed_only = {
            **props,
            "TranslationsOC": [
                row for row in props.get("TranslationsOC") or [] if row.get("TypeRA")
            ],
        }
        super()._write_translations_to_example(obj, typed_only)


def test_untyped_translation_skipped_by_flexicon_gets_a_drop_record():
    ex = _FakeExample(
        "ex",
        translations=(
            _tr("untyped", None),
            _tr("typed", KNOWN),
        ),
    )
    from test_owned_object_walk import _NewSense

    src, target, ctx = _setup([ex])
    target.Examples = _LegacyExampleOps(known=(KNOWN,))
    dropped: list = []
    new_sense = _NewSense()
    owned.walk_owned_children(src, new_sense, ctx, "tag", {}, dropped)

    new_ex = new_sense.ExamplesOS[0]
    assert [t.Guid for t in new_ex.TranslationsOC] == ["typed"]
    assert [(d.owner_kind, d.owner_guid, d.field_name, d.reason) for d in dropped] == [
        (
            "CmTranslation",
            "untyped",
            "TranslationsOC",
            "example translation without type not copied",
        ),
    ]


def test_modern_flexicon_keeps_untyped_without_extra_drop():
    ex = _FakeExample("ex", translations=(_tr("untyped", None), _tr("typed", KNOWN)))
    _applied, new_sense, dropped = _walk([ex])
    new_ex = new_sense.ExamplesOS[0]
    assert {t.Guid for t in new_ex.TranslationsOC} == {"untyped", "typed"}
    assert [d for d in dropped if d.owner_kind == "CmTranslation"] == []