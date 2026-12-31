"""T025: Selection invariants (data-model.md E2)."""

from __future__ import annotations

import pytest

from gramtrans.Lib.models import GrammarCategory, Selection


def test_affix_leaf_picks_inert_when_category_off() -> None:
    # #288 decision (c): the deleted field's guard does not carry over --
    # expand_lexicon_categories (#84) receives picks before carriers are on.
    s = Selection(
        categories={GrammarCategory.AFFIXES: False},
        leaf_item_picks={GrammarCategory.AFFIXES: frozenset({"some-guid"})},
    )
    assert s.leaf_picks_for(GrammarCategory.AFFIXES) == frozenset({"some-guid"})


def test_template_picks_require_templates_category_on() -> None:
    with pytest.raises(ValueError, match="template_picks non-empty requires"):
        Selection(
            categories={GrammarCategory.AFFIX_TEMPLATES: False},
            template_picks=frozenset({"some-guid"}),
        )


# 019-stems-item-picker / #288: STEMS leaf picks mirror the affix invariant.

def test_stem_leaf_picks_inert_when_category_off() -> None:
    s = Selection(
        categories={GrammarCategory.STEMS: False},
        leaf_item_picks={GrammarCategory.STEMS: frozenset({"some-guid"})},
    )
    assert s.leaf_picks_for(GrammarCategory.STEMS) == frozenset({"some-guid"})


def test_stem_leaf_picks_inert_when_category_absent() -> None:
    # Category absent entirely (not just False): still inert, not an error.
    s = Selection(leaf_item_picks={GrammarCategory.STEMS: frozenset({"some-guid"})})
    assert not s.is_on(GrammarCategory.STEMS)


def test_empty_stem_picks_with_category_on_means_all_stems() -> None:
    # Sentinel (#288): STEMS=True + NO leaf entry -> "all stems". A present
    # empty entry would mean none, so producers omit it when unpicked.
    s = Selection(categories={GrammarCategory.STEMS: True})
    assert s.leaf_picks_for(GrammarCategory.STEMS) is None
    assert s.categories[GrammarCategory.STEMS] is True


def test_stem_picks_valid_when_category_on() -> None:
    s = Selection(
        categories={GrammarCategory.STEMS: True},
        leaf_item_picks={GrammarCategory.STEMS: frozenset({"g1", "g2"})},
    )
    assert s.leaf_picks_for(GrammarCategory.STEMS) == frozenset({"g1", "g2"})


def test_empty_picks_with_category_on_means_all_in_category() -> None:
    # Sentinel (#288): AFFIXES=True + NO leaf entry -> "all affixes".
    s = Selection(categories={GrammarCategory.AFFIXES: True})
    assert s.leaf_picks_for(GrammarCategory.AFFIXES) is None
    assert s.categories[GrammarCategory.AFFIXES] is True


def test_closure_defaults_to_on() -> None:
    s = Selection(categories={GrammarCategory.AFFIXES: True})
    assert s.include_closure is True
