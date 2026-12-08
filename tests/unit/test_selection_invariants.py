"""T025: Selection invariants (data-model.md E2)."""

from __future__ import annotations

import pytest

from gramtrans.Lib.models import GrammarCategory, Selection


# Issue #288: affix/stem picks live only in ``leaf_item_picks``. A pick map for
# an off category is inert (it no longer raises), and the old dedicated
# ``affix_picks=`` / ``stem_picks=`` constructor kwargs are gone.

def test_affix_picks_kwarg_is_removed() -> None:
    with pytest.raises(TypeError):
        Selection(  # type: ignore[call-arg]
            categories={GrammarCategory.AFFIXES: True},
            affix_picks=frozenset({"some-guid"}),
        )


def test_affix_picks_for_off_category_are_inert() -> None:
    s = Selection(
        categories={GrammarCategory.AFFIXES: False},
        leaf_item_picks={GrammarCategory.AFFIXES: frozenset({"some-guid"})},
    )
    assert s.categories[GrammarCategory.AFFIXES] is False
    assert s.affix_picks == frozenset({"some-guid"})


def test_template_picks_require_templates_category_on() -> None:
    with pytest.raises(ValueError, match="template_picks non-empty requires"):
        Selection(
            categories={GrammarCategory.AFFIX_TEMPLATES: False},
            template_picks=frozenset({"some-guid"}),
        )


# 019-stems-item-picker: stem picks mirror the affix contract (T002/T003).

def test_stem_picks_kwarg_is_removed() -> None:
    with pytest.raises(TypeError):
        Selection(  # type: ignore[call-arg]
            categories={GrammarCategory.STEMS: True},
            stem_picks=frozenset({"some-guid"}),
        )


def test_stem_picks_for_off_or_absent_category_are_inert() -> None:
    off = Selection(
        categories={GrammarCategory.STEMS: False},
        leaf_item_picks={GrammarCategory.STEMS: frozenset({"some-guid"})},
    )
    assert off.leaf_picks_for(GrammarCategory.STEMS) == frozenset({"some-guid"})
    # Category absent entirely (not just False) is accepted too.
    absent = Selection(leaf_item_picks={GrammarCategory.STEMS: frozenset({"some-guid"})})
    assert absent.stem_picks == frozenset({"some-guid"})


def test_no_stem_picks_with_category_on_means_all_stems() -> None:
    # Sentinel: STEMS=True + STEMS key absent from leaf_item_picks → "all stems".
    s = Selection(categories={GrammarCategory.STEMS: True})
    assert s.leaf_picks_for(GrammarCategory.STEMS) is None
    assert s.stem_picks == frozenset()
    assert s.categories[GrammarCategory.STEMS] is True


def test_present_empty_stem_picks_means_none() -> None:
    s = Selection(
        categories={GrammarCategory.STEMS: True},
        leaf_item_picks={GrammarCategory.STEMS: frozenset()},
    )
    assert s.leaf_picks_for(GrammarCategory.STEMS) == frozenset()


def test_stem_picks_valid_when_category_on() -> None:
    s = Selection(
        categories={GrammarCategory.STEMS: True},
        leaf_item_picks={GrammarCategory.STEMS: frozenset({"g1", "g2"})},
    )
    assert s.stem_picks == frozenset({"g1", "g2"})


def test_no_picks_with_category_on_means_all_in_category() -> None:
    # Sentinel: AFFIXES=True + AFFIXES key absent → "all affixes".
    s = Selection(categories={GrammarCategory.AFFIXES: True})
    assert s.leaf_picks_for(GrammarCategory.AFFIXES) is None
    assert s.affix_picks == frozenset()
    assert s.categories[GrammarCategory.AFFIXES] is True


def test_closure_defaults_to_on() -> None:
    s = Selection(categories={GrammarCategory.AFFIXES: True})
    assert s.include_closure is True
