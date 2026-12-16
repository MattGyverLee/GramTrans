"""UI gating logic tests (T058).

Tests the pure-Python state-machine helpers inside the Qt dialog classes
without rendering any widgets.  Strategy: install MagicMock stubs for
PyQt6 in sys.modules *before* importing the UI modules, then bypass
__init__ via __new__() and wire internal state manually.

Four groups of tests land:
  1. target_picker  — selected_candidate() returns None with no selection
  2. target_picker  — selected_candidate() returns the right candidate after
                      simulated selection
  3. ws_mapping_dialog — selected_mapping() skips unmapped rows
  4. affix_tree_picker — picker_state() collapses tree checks to PickerState

Tests for ws_mapping_dialog are straightforward because its
logic never touches Qt check-state integer comparisons.  The affix_tree_picker
test requires careful sentinel setup so that the == comparisons inside
picker_state() resolve correctly.
"""
from __future__ import annotations

import importlib.util
import os
from unittest.mock import MagicMock, patch

import pytest

# Issue #315: MagicMock PyQt6 stubs in sys.modules poison later collection
# (pytest.importorskip succeeds on the stub, then wizard bases hit metaclass
# conflict). Only run with real PyQt6; skip cleanly when it is absent.
try:
    _pyqt6_spec = importlib.util.find_spec("PyQt6")
except (ValueError, AttributeError):
    _pyqt6_spec = None
if _pyqt6_spec is None:
    pytest.skip(
        "PyQt6 not installed (or stubbed); Qt widget gating tests need the "
        "real package",
        allow_module_level=True,
    )

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6 import QtCore as _installed_qtcore  # noqa: E402

_REAL_CHECKED = _installed_qtcore.Qt.CheckState.Checked
_installed_user_role = int(_installed_qtcore.Qt.ItemDataRole.UserRole)

# ---------------------------------------------------------------------------
# Now safe to import the UI modules and the model types they depend on.
# ---------------------------------------------------------------------------
from gramtrans.Lib.models import GrammarCategory, WSKind, WSMapping, WSMappingEntry
from gramtrans.Lib.selection import PickerState
from gramtrans.Lib.api import TargetCandidate
from gramtrans.Lib.ui import target_picker as _tp_mod
from gramtrans.Lib.ui import ws_mapping_dialog as _wsd_mod
from gramtrans.Lib.ui import affix_tree_picker as _atp_mod

TargetPickerDialog = _tp_mod.TargetPickerDialog
WSMappingDialog = _wsd_mod.WSMappingDialog
AffixTreePicker = _atp_mod.AffixTreePicker

# The GUID/KIND role constants baked into affix_tree_picker at import time.
# Use _installed_user_role so they match the module's baked-in values regardless
# of whether real or stub PyQt6 was loaded.
_GUID_ROLE = _installed_user_role + 1   # 257 with either stub or real Qt
_KIND_ROLE = _installed_user_role + 2   # 258


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_candidate(name: str, path: str = "/tmp/test") -> TargetCandidate:
    return TargetCandidate(project_name=name, project_path=path)


def _bypass(cls):
    """Return a bare instance of *cls* without calling __init__."""
    return cls.__new__(cls)


# ---------------------------------------------------------------------------
# 1. target_picker — no selection → None
# ---------------------------------------------------------------------------

class TestTargetPickerNoSelection:
    def test_returns_none_when_nothing_selected(self):
        """selected_candidate() must return None when _selected_index is None."""
        dlg = _bypass(TargetPickerDialog)
        dlg._candidates = [_make_candidate("Alpha"), _make_candidate("Beta"), _make_candidate("Gamma")]
        dlg._selected_index = None

        result = dlg.selected_candidate()

        assert result is None


# ---------------------------------------------------------------------------
# 2. target_picker — index set → correct candidate returned
# ---------------------------------------------------------------------------

class TestTargetPickerWithSelection:
    def test_returns_correct_candidate_when_index_set(self):
        """selected_candidate() must return candidates[_selected_index]."""
        candidates = [_make_candidate("Alpha"), _make_candidate("Beta"), _make_candidate("Gamma")]
        dlg = _bypass(TargetPickerDialog)
        dlg._candidates = candidates
        dlg._selected_index = 1

        result = dlg.selected_candidate()

        assert result is candidates[1]
        assert result.project_name == "Beta"


# ---------------------------------------------------------------------------
# 3. ws_mapping_dialog — selected_mapping() skips unmapped rows
# ---------------------------------------------------------------------------

class TestWSMappingDialogSelectedMapping:
    def _make_row_mock(self, combo_text: str, checked: bool) -> tuple:
        """Return (combo_mock, check_mock) pair simulating one table row."""
        combo = MagicMock()
        combo.currentText.return_value = combo_text
        check = MagicMock()
        check.isChecked.return_value = checked
        return combo, check

    def test_skips_unmapped_rows_and_includes_mapped(self):
        """Only rows where _row_target_id() returns a non-empty, non-placeholder
        string should appear in selected_mapping().entries."""
        dlg = _bypass(WSMappingDialog)

        # Two required pairs: row 0 mapped, row 1 unmapped (still "(choose…)").
        dlg._required = [
            ("en", WSKind.ANALYSIS),
            ("seh", WSKind.VERNACULAR),
        ]

        combo_mapped, check_mapped = self._make_row_mock("en-gb", False)
        combo_unmapped, check_unmapped = self._make_row_mock("(choose…)", False)

        table = MagicMock()
        table.rowCount.return_value = 2

        def cell_widget(row, col):
            if col == 2:
                return combo_mapped if row == 0 else combo_unmapped
            if col == 3:
                return check_mapped if row == 0 else check_unmapped
            return MagicMock()

        table.cellWidget.side_effect = cell_widget
        dlg._table = table

        mapping = dlg.selected_mapping()

        assert isinstance(mapping, WSMapping)
        assert len(mapping.entries) == 1
        entry = mapping.entries[0]
        assert entry.source_ws_id == "en"
        assert entry.target_ws_id == "en-gb"
        assert entry.source_ws_kind == WSKind.ANALYSIS
        assert entry.create_in_target is False

    def test_create_flag_propagated(self):
        """create_in_target must be True when the checkbox is checked."""
        dlg = _bypass(WSMappingDialog)
        dlg._required = [("seh", WSKind.VERNACULAR)]

        combo, check = self._make_row_mock("seh-new", True)
        table = MagicMock()
        table.rowCount.return_value = 1
        table.cellWidget.side_effect = lambda row, col: combo if col == 2 else check
        dlg._table = table

        mapping = dlg.selected_mapping()

        assert mapping.entries[0].create_in_target is True
        assert mapping.entries[0].target_ws_id == "seh-new"


# ---------------------------------------------------------------------------
# 4. affix_tree_picker — picker_state() collapses checked tree items
# ---------------------------------------------------------------------------

def _make_affix_item(guid: str, checked: bool) -> MagicMock:
    item = MagicMock()
    item.childCount.return_value = 0

    def data(col, role):
        if role == _GUID_ROLE:
            return guid
        if role == _KIND_ROLE:
            return "affix"
        return None

    item.data.side_effect = data
    # Use _REAL_CHECKED (read from whichever Qt is installed) so that the
    # product code's ``== QtCore.Qt.CheckState.Checked`` comparison resolves
    # correctly whether we have the stub (integer 2) or real PyQt6 (Enum).
    item.checkState.return_value = _REAL_CHECKED if checked else 0
    return item


def _make_slot_item(guid: str, affix_items: list, checked: bool) -> MagicMock:
    item = MagicMock()
    item.childCount.return_value = len(affix_items)
    item.child.side_effect = lambda k: affix_items[k]

    def data(col, role):
        if role == _GUID_ROLE:
            return guid
        if role == _KIND_ROLE:
            return "slot"
        return None

    item.data.side_effect = data
    item.checkState.return_value = _REAL_CHECKED if checked else 0
    return item


def _make_template_item(guid: str, slot_items: list, checked: bool) -> MagicMock:
    item = MagicMock()
    item.childCount.return_value = len(slot_items)
    item.child.side_effect = lambda j: slot_items[j]

    def data(col, role):
        if role == _GUID_ROLE:
            return guid
        if role == _KIND_ROLE:
            return "template"
        return None

    item.data.side_effect = data
    item.checkState.return_value = _REAL_CHECKED if checked else 0
    return item


class TestAffixTreePickerState:
    def test_fully_checked_template_records_template_slot_and_affixes(self):
        """A fully-checked template → template GUID in checked_templates,
        slot GUID in checked_slots, both leaf affixes in checked_affixes."""
        affix_a = _make_affix_item("affix-A", checked=True)
        affix_b = _make_affix_item("affix-B", checked=True)
        slot1 = _make_slot_item("slot-1", [affix_a, affix_b], checked=True)
        tpl1 = _make_template_item("tpl-1", [slot1], checked=True)

        root = MagicMock()
        root.childCount.return_value = 1
        root.child.side_effect = lambda i: tpl1

        dlg = _bypass(AffixTreePicker)
        tree = MagicMock()
        tree.invisibleRootItem.return_value = root
        dlg._tree = tree

        state = dlg.picker_state()

        assert isinstance(state, PickerState)
        assert state.checked_templates == frozenset({"tpl-1"})
        assert state.checked_slots == frozenset({"slot-1"})
        assert state.checked_affixes == frozenset({"affix-A", "affix-B"})

    def test_partial_check_omits_template_includes_affix(self):
        """Partial check: only one affix checked, template and slot unchecked."""
        affix_a = _make_affix_item("affix-A", checked=True)
        affix_b = _make_affix_item("affix-B", checked=False)
        slot1 = _make_slot_item("slot-1", [affix_a, affix_b], checked=False)
        tpl1 = _make_template_item("tpl-1", [slot1], checked=False)

        root = MagicMock()
        root.childCount.return_value = 1
        root.child.side_effect = lambda i: tpl1

        dlg = _bypass(AffixTreePicker)
        tree = MagicMock()
        tree.invisibleRootItem.return_value = root
        dlg._tree = tree

        state = dlg.picker_state()

        assert state.checked_templates == frozenset()
        assert state.checked_slots == frozenset()
        assert state.checked_affixes == frozenset({"affix-A"})

    def test_empty_tree_returns_empty_picker_state(self):
        """No checked items → all frozensets empty."""
        root = MagicMock()
        root.childCount.return_value = 0

        dlg = _bypass(AffixTreePicker)
        tree = MagicMock()
        tree.invisibleRootItem.return_value = root
        dlg._tree = tree

        state = dlg.picker_state()

        assert state == PickerState()
