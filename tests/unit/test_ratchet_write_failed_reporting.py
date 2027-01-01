"""Class-wide ratchet: WRITE_FAILED must reach a report sink.

R6 (#877/#888) made silent write no-ops *detectable*; the slice
family then moved to the reporting seam (issue #889): a detected
``WRITE_FAILED`` dying in ``_safe``'s debug log, or in a log-only
``if not ok:`` branch, never reaches ``dropped``/``exec_skips`` --
the Move report claims success while the write is lost.

This fence enumerates, from source (AST, per-row parametrize -- no
census count), every failure-handling site for a verified write:

* ``_safe(...)`` wrapping a WRITE_FAILED-raising call
  (``apply_residue``, ``*_or_raise``, ``restore_residue_history``);
* ``if not ok:`` / ``if not _ok:`` branches (the verified_write
  result contract) whose body only logs;
* broad ``except`` handlers around a WRITE_FAILED-raising call
  whose body only logs/passes.

Each row must route to a sink (dropped / exec_skips / record_failure
/ problems / outcome / failure-out list), return a reason/None to a
reporting caller, raise, or be allowlisted below with a reason
(already-reported cleanup, carrier fallback). Allowlist entries are
stale-checked: an entry whose site gains a sink fails.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest

_SRC = Path(__file__).resolve().parents[2] / "src" / "gramtrans"

_RAISERS = {
    "apply_residue", "_apply_residue", "restore_residue_history",
    "verified_setattr_or_raise", "verified_set_string_or_raise",
}
_SINK = re.compile(
    r"exec_skip|_append_dropped|dropped\.append|record_failure|"
    r"_record_\w+\(|problems\.append|_failure_out|wiring_failures|"
    r"outcome\s*=|_drop\w*\(|\bdrop\(|skips\.append|_skip\(|"
    r"report_sink|extra_skips|_report_\w+\(")
_LOG = re.compile(r"_log\.|log\.|logging|print\(|_log_scalar_write_failed")

# (relpath, function) -> reason the failure is already reported
# elsewhere or a fallback covers it. Stale-checked below.
_ALLOWLIST = {
    ("Lib/owned.py", "_clear_msenv_struct"):
        "cleanup after caller already reported the loss",
    ("Lib/categories.py", "_discard_partial_process_rule"):
        "discard cleanup; the skip it serves is already reported",
    ("Lib/categories.py", "_apply_reference_fields"):
        "_call_apply_reference already records the drop before ok=False",
}


def _call_name(node):
    f = node.func
    return f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", "")


def _rows():
    rows = []
    for path in sorted(_SRC.rglob("*.py")):
        rel = path.relative_to(_SRC).as_posix()
        if rel == "Lib/verified_write.py":
            continue
        tree = ast.parse(path.read_text(encoding="utf-8", errors="replace"))
        parents = {}
        for node in ast.walk(tree):
            for child in ast.iter_child_nodes(node):
                parents[child] = node

        def enclosing_fn(node):
            cur = node
            while cur in parents:
                cur = parents[cur]
                if isinstance(cur, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    return cur.name
            return "<module>"

        for node in ast.walk(tree):
            # _safe(<raiser>) -- failure swallowed at debug level.
            if isinstance(node, ast.Call) and _call_name(node) == "_safe":
                inner = [n for n in ast.walk(node)
                         if isinstance(n, ast.Call)
                         and _call_name(n) in _RAISERS]
                for call in inner:
                    rows.append((rel, enclosing_fn(node), "safe",
                                 call.lineno, "log-only"))
            # if not ok: <log-only>
            if isinstance(node, ast.If) and re.fullmatch(
                    r"not (_?ok|landed|added|wired)",
                    ast.unparse(node.test).strip()):
                body = "\n".join(ast.unparse(s) for s in node.body)
                if _SINK.search(body) or "raise" in body or "return" in body:
                    continue
                if _LOG.search(body) or body.strip() in ("pass", "continue"):
                    rows.append((rel, enclosing_fn(node), "not-ok",
                                 node.lineno, "log-only"))
            # broad except around a raiser, log/pass only
            if isinstance(node, ast.Try):
                if not any(isinstance(n, ast.Call)
                           and _call_name(n) in _RAISERS
                           for s in node.body for n in ast.walk(s)):
                    continue
                for handler in node.handlers:
                    t = ast.unparse(handler.type) if handler.type else ""
                    if "Exception" not in t and "RuntimeError" not in t:
                        continue
                    body = "\n".join(ast.unparse(s) for s in handler.body)
                    if (_SINK.search(body) or "raise" in body
                            or "return" in body):
                        continue
                    rows.append((rel, enclosing_fn(node), "except",
                                 handler.lineno, "log-only"))
    return rows


_ROWS = _rows()


@pytest.mark.parametrize(
    "rel,fname,kind,lineno,verdict",
    _ROWS,
    ids=[f"{r[0]}:{r[3]}:{r[2]}" for r in _ROWS] or ["none"])
def test_write_failed_reaches_a_sink(rel, fname, kind, lineno, verdict):
    assert (rel, fname) in _ALLOWLIST, (
        f"{rel}:{lineno} in {fname} ({kind}): WRITE_FAILED handling "
        f"is {verdict} -- route it to dropped/exec_skips via "
        f"_append_dropped_once_or_exec_skip (or return a reason to a "
        f"reporting caller), or allowlist with a reason")


def test_allowlist_has_no_stale_entries():
    live = {(rel, fname) for rel, fname, *_ in _ROWS}
    stale = set(_ALLOWLIST) - live
    assert not stale, f"stale allowlist entries (site gained a sink?): {stale}"


# --- Generalized seam (#892-#910): every _safe swallow ---------------------
# #891 enumerated only verified-write raisers, so plain flexicon
# Set*/GetAll/apply calls wrapped in _safe escaped. Principle: a
# swallowed failure must reach dropped/exec_skips -- via on_error, via
# a None-check that reports, or be a named probe/fallback below.
# A new bare _safe site fails until classified here.
_SAFE_ALLOWLIST = {
    ("Lib/texts.py", "apply_texts", "Info"):
        "summary info line only; counts returned to caller",
    ("Lib/texts.py", "_create_text_tag", "Create"):
        "None falls through to raw create, whose None drops",
    ("Lib/texts.py", "_create_text_tag", "_raw_create_text_tag"):
        "None checked -> drop record",
    ("Lib/texts.py", "_create_paragraph", "_raw_create_paragraph"):
        "blank path: None checked by caller -> drop record",
    ("Lib/texts.py", "_apply_paragraphs",
     "_rebuild_segments_with_source_guids"):
        "content lands with auto segments; GUID loss logged by design",
    ("Lib/texts.py", "_apply_paragraphs", "_log_segment_guid_loss"):
        "the warning itself",
    ("Lib/texts.py", "_apply_paragraphs", "AppendSentence"):
        "None checked -> drop record",
    ("Lib/texts.py", "_set_if", "fn"):
        "only when caller supplied no dropped/ctx sink at all",
    ("Lib/wordforms.py", "_find_or_create_wordform", "Create"):
        "None checked -> drop record",
    ("Lib/wordforms.py", "_apply_glosses", "Create"):
        "None checked -> drop record",
    ("Lib/wordforms.py", "apply_analyses", "Create"):
        "None checked -> drop record",
    ("Lib/wordforms.py", "apply_morph_bundles", "Create"):
        "None checked -> drop record",
}


def _safe_rows():
    rows = []
    for path in sorted(_SRC.rglob("*.py")):
        rel = path.relative_to(_SRC).as_posix()
        tree = ast.parse(path.read_text(encoding="utf-8", errors="replace"))
        parents = {}
        for node in ast.walk(tree):
            for child in ast.iter_child_nodes(node):
                parents[child] = node
        for node in ast.walk(tree):
            if not (isinstance(node, ast.Call)
                    and _call_name(node) == "_safe"):
                continue
            if any(k.arg == "on_error" for k in node.keywords):
                continue  # failure routed to a sink by construction
            cur, fname = node, "<module>"
            while cur in parents:
                cur = parents[cur]
                if isinstance(cur, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    fname = cur.name
                    break
            inner = [_call_name(n) for n in ast.walk(node)
                     if isinstance(n, ast.Call) and n is not node
                     and _call_name(n) not in ("list", "len", "getattr")]
            rows.append((rel, fname, inner[-1] if inner else "?",
                         node.lineno))
    return rows


_SAFE_ROWS = _safe_rows()


@pytest.mark.parametrize(
    "rel,fname,inner,lineno", _SAFE_ROWS,
    ids=[f"{r[0]}:{r[3]}:{r[2]}" for r in _SAFE_ROWS] or ["none"])
def test_safe_swallow_is_classified(rel, fname, inner, lineno):
    assert (rel, fname, inner) in _SAFE_ALLOWLIST, (
        f"{rel}:{lineno} in {fname}: bare _safe({inner}...) swallows "
        f"failures -- pass on_error= reporting to dropped/exec_skips, "
        f"check the None result and report, or allowlist with a "
        f"probe/fallback reason")


def test_safe_allowlist_has_no_stale_entries():
    live = {(rel, fname, inner) for rel, fname, inner, _ in _SAFE_ROWS}
    stale = set(_SAFE_ALLOWLIST) - live
    assert not stale, f"stale _safe allowlist entries: {stale}"

# --- Generalized seam (#915/#917): non-_safe broad handlers --------------
# #914 fenced every _safe call; the residual was plain broad-except
# handlers around ops calls (Get*/Set*/Create/plan_*/apply_*/...) whose
# failure reached no sink -- human-evaluation gate reads, enumerate
# return-empty, Warning-only transfer branches, surface-absent twins.
# This fence enumerates every such handler per-row from source: it must
# route to a sink (dropped/exec_skips/_report_*/on_error/errors list),
# raise, or be allowlisted below. Allowlist = 2026-12-29 audit
# classification (probe/fallback/reason-return/cosmetic, plus named
# design residuals: GUID-identity-loss log-only posture, offline-vs-
# live ambiguity, selection/ws_mapping inventory surfaces, api
# abort-vs-warn). Stale-checked: fixing a site must remove its entry.
_BROAD_ALLOWLIST = {
    ('Lib/api.py', '_diagnose_backend', 'GetField'),
    ('Lib/api.py', '_diagnose_backend', 'GetLastWriteTimeUtc'),
    ('Lib/api.py', '_src_display_name', 'GetDisplayName'),
    ('Lib/categories.py', '_add_closed_value', 'Create'),
    ('Lib/categories.py', '_add_closed_value', 'verified_setattr_or_raise'),
    ('Lib/categories.py', '_add_complex_value', 'Create'),
    ('Lib/categories.py', '_add_complex_value', 'verified_setattr'),
    ('Lib/categories.py', '_add_complex_value', 'verified_setattr_or_raise'),
    ('Lib/categories.py', '_apply_msenv_struct', 'ApplySyncableProperties'),
    ('Lib/categories.py', '_create_entryref_container', 'GetFactory'),
    ('Lib/categories.py', '_create_msa_with_guid', 'Create'),
    ('Lib/categories.py', '_create_msa_with_guid', 'verified_setattr_or_raise'),
    ('Lib/categories.py', '_create_process_graph', 'verified_setattr_or_raise'),
    ('Lib/categories.py', '_create_shared_process_context', 'verified_setattr_or_raise'),
    ('Lib/categories.py', '_discard_partial_process_rule', 'Delete'),
    ('Lib/categories.py', '_discard_partial_process_rule', 'verified_setattr_or_raise'),
    ('Lib/categories.py', '_get_inflection_class_factory', 'GetFactory'),
    ('Lib/categories.py', '_get_lcm_factory', 'GetFactory'),
    ('Lib/categories.py', '_get_or_create_feat_struc', 'Create'),
    ('Lib/categories.py', '_get_or_create_feat_struc', 'verified_setattr_or_raise'),
    ('Lib/categories.py', '_get_pos_factory', 'GetFactory'),
    ('Lib/categories.py', '_harvest_destination_class', 'GetDstClsId'),
    ('Lib/categories.py', '_harvest_field_shape', 'GetDstClsId'),
    ('Lib/categories.py', '_harvest_field_shape', 'GetFieldListRoot'),
    ('Lib/categories.py', '_lcm_factory', 'GetService'),
    ('Lib/categories.py', '_phon_rule_apply_body', 'Add'),
    ('Lib/categories.py', '_process_referent_by_natural_key', '_plan_match_decision'),
    ('Lib/categories.py', '_repair_adhoc_prohib_chain', 'Insert'),
    ('Lib/categories.py', '_repair_one_allomorph', 'Add'),
    ('Lib/categories.py', '_repair_rule_input_poses', 'Add'),
    ('Lib/categories.py', '_resolve_target_by_guid', 'GetObject'),
    ('Lib/categories.py', '_resolve_target_pos_by_natural_key', '_iter_pos'),
    ('Lib/categories.py', '_run_entryref_create_pass', '_create_entryref_container'),
    ('Lib/categories.py', '_run_infl_feature_link_pass', 'Add'),
    ('Lib/categories.py', '_source_pos_by_guid', '_iter_pos'),
    ('Lib/categories.py', '_try_add_exception_features_oc_member', 'Add'),
    ('Lib/categories.py', 'classify_custom_field', 'FindField'),
    ('Lib/categories.py', 'classify_custom_field', 'GetFieldType'),
    ('Lib/categories.py', 'custom_fields_plan_action', 'FindField'),
    ('Lib/categories.py', 'feature_struct_types_plan_action', '_target_has_guid'),
    ('Lib/categories.py', 'inflection_features_execute_action', 'GetType'),
    ('Lib/categories.py', 'phon_feat_types_plan_action', '_target_has_guid'),
    ('Lib/categories.py', 'resolve_or_create_inflection_class', 'Create'),
    ('Lib/categories.py', 'resolve_or_create_target_pos', 'Create'),
    ('Lib/categories.py', 'stash_feature_links_for_creatable_pos', '_owner_is_pos'),
    ('Lib/census.py', '_owning_field_label', 'GetFieldName'),
    ('Lib/census.py', 'direct_subclass_names', 'GetClassId'),
    ('Lib/census.py', 'direct_subclass_names', 'GetDirectSubclasses'),
    ('Lib/census.py', 'guid_sets_for', 'enumerate_objects'),
    ('Lib/config_views.py', '_target_custom_field_names', 'GetAllFields'),
    ('Lib/custom_values.py', '__init__', 'FindField'),
    ('Lib/custom_values.py', '_field_type', 'GetFieldType'),
    ('Lib/custom_values.py', '_ws_id', 'GetStrFromWs'),
    ('Lib/merge_preview.py', '_append_custom_fields', '_read_custom_fields'),
    ('Lib/merge_preview.py', '_cf_list_label', 'GetObject'),
    ('Lib/merge_preview.py', '_default_vern_handle_for', 'GetDefaultVernacularWSHandle'),
    ('Lib/merge_preview.py', '_find_gap_object', 'GetAll'),
    ('Lib/merge_preview.py', '_find_text_by_guid', 'GetAll'),
    ('Lib/merge_preview.py', '_ms_to_dict', '_safe_ws_id'),
    # object_for: Preview caller renders a REPORT row when it returns None (#22)
    ('Lib/merge_preview.py', 'object_for', '_find_gap_object'),
    ('Lib/merge_preview.py', '_read_custom_field', '_enumerate_custom_fields'),
    ('Lib/merge_preview.py', '_read_custom_fields', 'GetValue'),
    ('Lib/merge_preview.py', '_read_text', 'GetName'),
    ('Lib/merge_preview.py', '_read_writing_system', 'GetVernacular'),
    ('Lib/merge_preview.py', '_text_baseline_excerpt', 'GetAll'),
    ('Lib/merge_preview.py', '_text_baseline_excerpt', 'GetBaselineText'),
    ('Lib/merge_preview.py', '_text_baseline_excerpt', 'GetParagraphs'),
    ('Lib/merge_preview.py', '_text_baseline_excerpt', 'GetText'),
    ('Lib/merge_preview.py', '_ws_defs', '_safe_ws_id'),
    ('Lib/merge_preview.py', 'ws_role_map', '_safe_call'),
    ('Lib/merge_preview.py', 'ws_role_map', '_safe_ws_id'),
    ('Lib/owned.py', '_clear_msenv_struct', 'verified_setattr_or_raise'),
    ('Lib/owned.py', '_create_owned_via_factory', 'Create'),
    ('Lib/owned.py', '_msenv_feature_factories', '_get_owned_factory'),
    ('Lib/pictures.py', '_add_picture_via_seam', 'AddPicture'),
    ('Lib/preview.py', '_target_pos_infl_feat_guids', '_target_pos_for_source_guid'),
    ('Lib/preview.py', 'render_feature_category_links', '_find_pos_by_guid'),
    ('Lib/progress.py', '_count_custom_fields', 'GetAllFields'),
    ('Lib/references.py', '_default_analysis_ws_id', 'GetDefaultAnalysisWSHandle'),
    ('Lib/references.py', '_multistring_dict', 'GetStringFromIndex'),
    ('Lib/references.py', '_resolve_target_ws_by_id', 'GetAll'),
    ('Lib/references.py', '_target_list_by_owner_flid', 'GetObject'),
    ('Lib/texts.py', '_default_vern_id', 'GetAll'),
    ('Lib/texts.py', '_default_vern_id', 'GetDefaultVernacularWS'),
    ('Lib/texts.py', '_segment_factory', 'GetFactory'),
    ('Lib/texts.py', '_text_fingerprint', 'GetAll'),
    ('Lib/transfer.py', '_complete_reference_form_structs', '_copy_reference_form_feat_struc'),
    ('Lib/transfer.py', '_create_collection_child', 'Create'),
    ('Lib/transfer.py', '_enrich_one_collection', '_create_collection_child'),
    ('Lib/transfer.py', '_execute_gold_reserved_merge', 'GetAll'),
    ('Lib/transfer.py', '_execute_gold_reserved_merge', 'verified_set_string_or_raise'),
    ('Lib/transfer.py', '_fill_created_pos_collections', 'GetAll'),
    ('Lib/transfer.py', '_iter_gram_categories', 'GetAll'),
    ('Lib/transfer.py', '_iter_phon_features', 'GetAll'),
    ('Lib/transfer.py', '_scan', 'GetAll'),
    ('Lib/transfer.py', '_to_update_target_space', 'GetAll'),
    ('Lib/transfer.py', '_wire_enriched_template_slots', '_index'),
    ('Lib/ui/progress_indicator.py', 'begin', '_apply_top'),
    ('Lib/ui/progress_indicator.py', 'end', '_apply_top'),
    ('Lib/ui/progress_indicator.py', 'tick', '_apply_top'),
    ('Lib/ui/selection_wizard.py', '_has_gram_deps', 'collect_selection'),
    ('Lib/ui/wizard_page_base.py', '_get_affix_picks', 'collect_selection'),
    ('Lib/ui/wizard_page_projects.py', '_on_pick_source', '_source_binder'),
    ('Lib/ui/wizard_page_texts.py', 'initializePage', '_source_counts_of'),
    ('Lib/ui/wizard_pages_blocks.py', '_populate_from_source', '_source_counts_of'),
    ('Lib/ui/wizard_pages_blocks.py', 'initializePage', '_source_counts_of'),
    ('Lib/ui/wizard_pages_pickers.py', 'initializePage', '_source_counts_of'),
    ('Lib/ui/wizard_pages_skeleton.py', 'initializePage', '_source_counts_of'),
    ('Lib/wordforms.py', '_iter_segment_wordforms', 'GetAnalyses'),
    ('Lib/wordforms.py', 'plan_alignment', 'GetAnalyses'),
    ('Lib/wordforms.py', 'plan_glosses', 'GetAll'),
    ('Lib/wordforms.py', 'plan_morph_bundles', 'GetAll'),
    ('Lib/ws_mapping.py', '_source_custom_field_labels', 'GetAllFields'),
    ('Lib/ws_mapping.py', 'active_ws_ids', 'GetAll'),
    ('Lib/ws_mapping.py', 'source_ws_usage', '_source_custom_field_labels'),
    ('gramtrans.py', '_headless_phase0', '_safe_project_path'),
    ('standalone/gate.py', 'confirm', 'MoveConfirmationDialog'),
}

_OPS_CALL = re.compile(
    r"^(Get|Set|Create|Add|Insert|Delete|Remove|Apply|Move|Find|plan_|"
    r"apply_|execute|_execute|enumerate|collect_|capture_|_capture|_read|"
    r"_collect|_enumerate|_plan|_apply|_wire|_create|_find|_get|_set|"
    r"_index|_rebuild|_complete|_enrich|_populate|_attach|_check|_derive|"
    r"_thesaurus|_multistring|_human|_gloss|_live|_analyses|_target|"
    r"_default|_source|_decide|_normalize|_owner|_iter|_bundle|_wordform|"
    r"_segment|_text|_paragraph|_copy|_discard|_clear|_restore|verified_|"
    r"_safe)")
_BROAD_SINK = re.compile(
    r"exec_skip|_append_dropped|dropped|record_failure|_record_\w+\(|"
    r"problems\.append|_failure_out|outcome|_drop\w*\(|skips\.append|"
    r"_skip\(|extra_skips|_report_\w+\(|Skip\(|notes_out|meta_out|"
    r"errors\.append|failures\.append|on_error")


def _broad_rows():
    rows = []
    for path in sorted(_SRC.rglob("*.py")):
        rel = path.relative_to(_SRC).as_posix()
        if rel == "Lib/verified_write.py":
            continue
        tree = ast.parse(path.read_text(encoding="utf-8", errors="replace"))
        parents = {}
        for node in ast.walk(tree):
            for child in ast.iter_child_nodes(node):
                parents[child] = node
        for node in ast.walk(tree):
            if not isinstance(node, ast.Try):
                continue
            calls = [_call_name(c) for s in node.body
                     for c in ast.walk(s) if isinstance(c, ast.Call)]
            ops = [c for c in calls if _OPS_CALL.match(c)]
            if not ops:
                continue
            cur, fname = node, "<module>"
            while cur in parents:
                cur = parents[cur]
                if isinstance(cur, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    fname = cur.name
                    break
            for handler in node.handlers:
                t = ast.unparse(handler.type) if handler.type else "bare"
                if "Exception" not in t and t != "bare":
                    continue
                body = "\n".join(ast.unparse(s) for s in handler.body)
                if _BROAD_SINK.search(body) or "raise" in body:
                    continue
                rows.append((rel, fname, ops[-1], handler.lineno))
    return rows


_BROAD_ROWS = _broad_rows()


@pytest.mark.parametrize(
    "rel,fname,inner,lineno", _BROAD_ROWS,
    ids=[f"{r[0]}:{r[3]}:{r[2]}" for r in _BROAD_ROWS] or ["none"])
def test_broad_handler_reaches_a_sink(rel, fname, inner, lineno):
    assert (rel, fname, inner) in _BROAD_ALLOWLIST, (
        f"{rel}:{lineno} in {fname}: broad handler around {inner} "
        f"swallows the failure -- route it to dropped/exec_skips "
        f"(or on_error/errors), raise, or allowlist with an audit "
        f"reason (probe/fallback/design residual)")


def test_broad_allowlist_has_no_stale_entries():
    live = {(rel, fname, inner) for rel, fname, inner, _ in _BROAD_ROWS}
    stale = _BROAD_ALLOWLIST - live
    assert not stale, f"stale broad-handler allowlist entries: {stale}"

# --- Generalized seam (#922-#933): cast/attribute reads + on_error=None ---
# #914 fenced _safe, #921 broad handlers around ops-named calls. These
# slices escaped because (1) SIL interface casts I[A-Z]...(obj).Attr and
# cast helpers (_cast_lcm/_lcm_cast/_unwrap_lcm) and *GetAll suffixes do
# not match _OPS_CALL, (2) _safe(on_error=<param defaulting None>) was
# skipped as "routed by construction" while callers passed None, and
# (3) two allowlisted probes were misclassified (_text_fingerprint,
# _find_or_create_wordform Find -- both now report). Principle: a read
# failure on a known-type object must reach dropped/exec_skips, not
# silently read as absent/empty. Cast-as-type-probe and raw-fallback
# ladders are allowlisted with reasons; GUID-identity-loss and preview
# display reads are named DESIGN residuals awaiting a ruling.
_CAST_CALL = re.compile(
    r"^(I[A-Z]|_cast_lcm$|_lcm_cast$|_cast_to_concrete$|_unwrap_lcm$)")
_CAST_SINK = re.compile(
    r"exec_skip|_append_dropped|dropped|record_failure|_report_\w+\(|"
    r"errors|failures\.append|on_error|problems\.append|meta_out|"
    r"notes_out|_failure_out|outcome|_drop\w*\(|skips|_note_\w+|"
    r"_log\.warning|raise")
_CAST_ALLOWLIST = {
    ('Lib/categories.py', '_add_closed_value', '_cast_lcm'): 'probe/fallback ladder: raw-object or downstream-reported path (2026-12-29 audit)',
    ('Lib/categories.py', '_add_complex_value', '_cast_lcm'): 'probe/fallback ladder: raw-object or downstream-reported path (2026-12-29 audit)',
    ('Lib/categories.py', '_as_lex_ref_type', 'ILexRefType'): 'cast helper: failure returns raw object, downstream verified/reported',
    ('Lib/categories.py', '_as_pos', 'IPartOfSpeech'): 'cast helper: failure returns raw object, downstream verified/reported',
    ('Lib/categories.py', '_as_rule_feat', 'IPhPhonRuleFeat'): 'cast helper: failure returns raw object, downstream verified/reported',
    ('Lib/categories.py', '_as_st_txt_para', 'IStTxtPara'): 'cast helper: failure returns raw object, downstream verified/reported',
    ('Lib/categories.py', '_cell', 'IPhIterationContext'): 'probe/fallback ladder: raw-object or downstream-reported path (2026-12-29 audit)',
    ('Lib/categories.py', '_cell', 'IPhSequenceContext'): 'probe/fallback ladder: raw-object or downstream-reported path (2026-12-29 audit)',
    ('Lib/categories.py', '_class_name_of', 'ICmObject'): 'class-name probe with raw-attribute fallback ladder',
    ('Lib/matcher.py', '_class_name', 'ICmObject'): 'class-name probe with raw-attribute fallback ladder; live-unreadable refuses natural-key eligibility (#963)',
    ('Lib/merge_preview.py', '_class_name', 'ICmObject'): 'class-name probe with raw-attribute fallback ladder; preview render only',
    ('Lib/references.py', '_anc_class_name', 'ICmObject'): 'class-name probe with raw-attribute fallback ladder; None keeps apply_residue loud path',
    ('Lib/transfer.py', '_resolved_class_name', 'ICmObject'): 'class-name probe with raw-attribute fallback ladder; live-unreadable refuses planned destination (#961)',
    ('Lib/wordforms.py', '_typed', 'ICmObject'): 'class-name recovery probe; still-unreadable live object refused with warning (#953)',
    ('Lib/categories.py', '_create_entryref_container', 'ILexEntryRefFactory'): 'probe/fallback ladder: raw-object or downstream-reported path (2026-12-29 audit)',
    ('Lib/categories.py', '_create_process_graph', '_cast_lcm'): 'probe/fallback ladder: raw-object or downstream-reported path (2026-12-29 audit)',
    ('Lib/categories.py', '_create_shared_process_context', '_cast_lcm'): 'probe/fallback ladder: raw-object or downstream-reported path (2026-12-29 audit)',
    ('Lib/categories.py', '_delete_pooled_context', 'ICmObject'): 'probe/fallback ladder: raw-object or downstream-reported path (2026-12-29 audit)',
    ('Lib/categories.py', '_delete_pooled_context', 'IPhSequenceContext'): 'probe/fallback ladder: raw-object or downstream-reported path (2026-12-29 audit)',
    ('Lib/categories.py', '_detach_phon_rule_owned_tree', 'IPhRegularRule'): 'probe/fallback ladder: raw-object or downstream-reported path (2026-12-29 audit)',
    ('Lib/categories.py', '_discard_partial_process_rule', '_cast_lcm'): 'probe/fallback ladder: raw-object or downstream-reported path (2026-12-29 audit)',
    ('Lib/categories.py', '_guid_str_from', 'ICmObject'): 'DESIGN residual: GUID-identity/preview posture, ruling owed',
    ('Lib/categories.py', '_harvest_destination_class', 'IFwMetaDataCacheManaged'): 'probe/fallback ladder: raw-object or downstream-reported path (2026-12-29 audit)',
    ('Lib/categories.py', '_harvest_field_shape', 'IFwMetaDataCacheManaged'): 'probe/fallback ladder: raw-object or downstream-reported path (2026-12-29 audit)',
    ('Lib/categories.py', '_owner_is_inflection_class', 'IMoInflClass'): 'cast-as-type-probe: failure means not that type',
    ('Lib/categories.py', '_owner_is_pos', 'IPartOfSpeech'): 'cast-as-type-probe: failure means not that type',
    ('Lib/categories.py', '_owner_of', 'ICmObject'): 'probe/fallback ladder: raw-object or downstream-reported path (2026-12-29 audit)',
    ('Lib/categories.py', '_process_referent_by_natural_key', '_unwrap_lcm'): 'probe/fallback ladder: raw-object or downstream-reported path (2026-12-29 audit)',
    ('Lib/categories.py', '_restore_detached_leftovers', 'IPhRegularRule'): 'probe/fallback ladder: raw-object or downstream-reported path (2026-12-29 audit)',
    ('Lib/categories.py', '_rule_subclass_info', 'ICmObject'): 'probe/fallback ladder: raw-object or downstream-reported path (2026-12-29 audit)',
    ('Lib/categories.py', '_run_infl_feature_link_pass', 'IPartOfSpeech'): 'probe/fallback ladder: raw-object or downstream-reported path (2026-12-29 audit)',
    ('Lib/categories.py', '_source_possibility_parent_guid', 'ICmObject'): 'probe/fallback ladder: raw-object or downstream-reported path (2026-12-29 audit)',
    ('Lib/categories.py', '_stash_feature_category_links', 'IPartOfSpeech'): 'probe/fallback ladder: raw-object or downstream-reported path (2026-12-29 audit)',
    ('Lib/categories.py', '_tss_read_text', 'ITsString'): 'probe/fallback ladder: raw-object or downstream-reported path (2026-12-29 audit)',
    ('Lib/categories.py', '_walk_phon_rule_tree', 'IPhRegularRule'): 'probe/fallback ladder: raw-object or downstream-reported path (2026-12-29 audit)',
    ('Lib/categories.py', 'adhoc_compound_rules_dependencies', 'ICmObject'): 'probe/fallback ladder: raw-object or downstream-reported path (2026-12-29 audit)',
    ('Lib/categories.py', 'exception_features_execute_action', 'IFsSymFeatVal'): 'probe/fallback ladder: raw-object or downstream-reported path (2026-12-29 audit)',
    ('Lib/categories.py', 'gram_categories_execute_action', 'IPartOfSpeech'): 'probe/fallback ladder: raw-object or downstream-reported path (2026-12-29 audit)',
    ('Lib/categories.py', 'resolve_or_create_target_pos', 'ICmPossibilityList'): 'probe/fallback ladder: raw-object or downstream-reported path (2026-12-29 audit)',
    ('Lib/categories.py', 'stem_names_execute_action', 'ICmObject'): 'probe/fallback ladder: raw-object or downstream-reported path (2026-12-29 audit)',
    ('Lib/census.py', '_census_class_name', 'ICmObject'): 'class-name probe with raw-attribute fallback ladder; None -> CensusError / OWNING_LIST_UNRESOLVED upstream (#1000)',
    ('Lib/census.py', '_owning_field_label', 'ICmObject'): 'preview/selection/census display read; no transfer corruption',
    ('Lib/census.py', 'metadata_cache', 'IFwMetaDataCacheManaged'): 'preview/selection/census display read; no transfer corruption',
    ('Lib/census.py', 'owning_list_label', 'ICmObject'): 'preview/selection/census display read; no transfer corruption',
    ('Lib/custom_values.py', '_is_st_text', 'IStText'): 'cast-as-type-probe: failure means not that type',
    ('Lib/merge_preview.py', '_cf_list_label', 'ICmMajorObject'): 'preview/selection/census display read; no transfer corruption',
    ('Lib/merge_preview.py', '_closed_value_label', '_lcm_cast'): 'preview/selection/census display read; no transfer corruption',
    ('Lib/merge_preview.py', '_complex_value_label', '_lcm_cast'): 'preview/selection/census display read; no transfer corruption',
    ('Lib/merge_preview.py', '_enrich_phon_feature', '_lcm_cast'): 'preview/selection/census display read; no transfer corruption',
    ('Lib/merge_preview.py', '_find_inflection_feature_or_value', 'FeatureGetAll'): 'DESIGN residual: GUID-identity/preview posture, ruling owed',
    ('Lib/merge_preview.py', '_find_target_inflection_feature_by_guid', 'FeatureGetAll'): 'DESIGN residual: GUID-identity/preview posture, ruling owed',
    ('Lib/merge_preview.py', '_ms_to_dict', 'ITsString'): 'DESIGN residual: GUID-identity/preview posture, ruling owed',
    ('Lib/merge_preview.py', '_natural_class_members', '_lcm_cast'): 'preview/selection/census display read; no transfer corruption',
    ('Lib/conflict.py', '_obj_guid', 'ICmObject'): 'DESIGN residual: GUID-identity/preview posture, ruling owed (moved from merge_preview by #289 shared lookup)',
    ('Lib/conflict.py', 'apply_overwrite_deletions', '_cast_lcm'): 'probe/fallback ladder: cast failure leaves collection None, blanking failure recorded on dropped sink below (#22)',
    ('Lib/merge_preview.py', '_phon_feature_system', 'ILangProject'): 'DESIGN residual: GUID-identity/preview posture, ruling owed',
    ('Lib/merge_preview.py', '_read_inflection_feature', '_lcm_cast'): 'preview/selection/census display read; no transfer corruption',
    ('Lib/merge_preview.py', '_render_feature_struct', '_lcm_cast'): 'preview/selection/census display read; no transfer corruption',
    ('Lib/merge_preview.py', '_render_phon_ctx', '_lcm_cast'): 'preview/selection/census display read; no transfer corruption',
    ('Lib/owned.py', '_cast_ifs_closed_feature', 'IFsClosedFeature'): 'cast helper: failure returns raw object, downstream verified/reported',
    ('Lib/owned.py', '_cast_ifs_closed_value', 'IFsClosedValue'): 'cast helper: failure returns raw object, downstream verified/reported',
    ('Lib/owned.py', '_cast_ifs_complex_value', 'IFsComplexValue'): 'cast helper: failure returns raw object, downstream verified/reported',
    ('Lib/owned.py', '_cast_ifs_feat_struc', 'IFsFeatStruc'): 'cast helper: failure returns raw object, downstream verified/reported',
    ('Lib/owned.py', '_cast_moaffix_allomorph', 'IMoAffixAllomorph'): 'cast helper: failure returns raw object, downstream verified/reported',
    ('Lib/owned.py', '_cast_moaffix_form', 'IMoAffixForm'): 'cast helper: failure returns raw object, downstream verified/reported',
    ('Lib/owned.py', '_owner_class_name', 'ICmObject'): 'class-name probe with raw-attribute fallback ladder',
    ('Lib/owned.py', '_owner_of', 'ICmObject'): 'probe/fallback ladder: raw-object or downstream-reported path (2026-12-29 audit)',
    ('Lib/pictures.py', '_cast_file', 'ICmFile'): 'cast helper: failure returns raw object, downstream verified/reported',
    ('Lib/pictures.py', '_cast_picture', 'ICmPicture'): 'cast helper: failure returns raw object, downstream verified/reported',
    ('Lib/preview.py', '_dep_ref_kind', 'ICmObject'): 'preview/selection/census display read; no transfer corruption',
    ('Lib/preview.py', '_target_pos_infl_feat_guids', 'IPartOfSpeech'): 'DESIGN residual: GUID-identity/preview posture, ruling owed',
    ('Lib/references.py', '_cast_possibility_list', 'ICmPossibilityList'): 'cast helper: failure returns raw object, downstream verified/reported',
    ('Lib/references.py', 'discover_owning_possibility_list', 'ICmObject'): 'probe/fallback ladder: raw-object or downstream-reported path (2026-12-29 audit)',
    ('Lib/scalar_fields.py', '_typed', '_cast_lcm'): 'cast helper: failure returns raw object, downstream verified/reported',
    ('Lib/selection.py', '_entry_types_guid', 'ICmObject'): 'preview/selection/census display read; no transfer corruption',
    ('Lib/selection.py', '_phon_guid', 'ICmObject'): 'DESIGN residual: GUID-identity/preview posture, ruling owed',
    ('Lib/selection.py', '_rule_class_name', 'ICmObject'): 'preview/selection/census display read; no transfer corruption',
    ('Lib/selection.py', 'compute_orphan_nc_guids', 'ICmObject'): 'DESIGN residual: GUID-identity/preview posture, ruling owed',
    ('Lib/texts.py', '_guid_str', 'ICmObject'): 'DESIGN residual: GUID-identity/preview posture, ruling owed',
    ('Lib/texts.py', '_segment_begin_offset', 'ISegment'): 'DESIGN residual: GUID-identity/preview posture, ruling owed',
    ('Lib/texts.py', '_tag_ra', 'ITextTag'): 'probe/fallback ladder: raw-object or downstream-reported path (2026-12-29 audit)',
    ('Lib/transfer.py', '_as_template', 'IMoInflAffixTemplate'): 'cast helper: failure returns raw object, downstream verified/reported',
    ('Lib/transfer.py', '_iter_inflection_features', 'FeatureGetAll'): 'probe/fallback ladder: raw-object or downstream-reported path (2026-12-29 audit)',
    ('Lib/transfer.py', '_wire_enriched_template_slots', '_unwrap_lcm'): 'probe/fallback ladder: raw-object or downstream-reported path (2026-12-29 audit)',
    ('Lib/wordforms.py', '_analyses_rs', 'ISegment'): 'probe/fallback ladder: raw-object or downstream-reported path (2026-12-29 audit)',
    ('Lib/wordforms.py', '_as_part_of_speech', 'IPartOfSpeech'): 'cast helper: failure returns raw object, downstream verified/reported',
}


def _cast_rows():
    rows = []
    for path in sorted(_SRC.rglob("*.py")):
        rel = path.relative_to(_SRC).as_posix()
        if rel == "Lib/verified_write.py":
            continue
        tree = ast.parse(path.read_text(encoding="utf-8", errors="replace"))
        parents = {}
        for node in ast.walk(tree):
            for child in ast.iter_child_nodes(node):
                parents[child] = node
        for node in ast.walk(tree):
            if not isinstance(node, ast.Try):
                continue
            calls = [_call_name(c) for s in node.body
                     for c in ast.walk(s) if isinstance(c, ast.Call)]
            casts = [c for c in calls if _CAST_CALL.match(c)
                     or (c.endswith("GetAll") and not c.startswith("Get"))]
            if not casts:
                continue
            cur, fname, fn = node, "<module>", None
            while cur in parents:
                cur = parents[cur]
                if isinstance(cur, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    fname, fn = cur.name, cur
                    break
            fnbody = ast.unparse(fn) if fn else ""
            for handler in node.handlers:
                t = ast.unparse(handler.type) if handler.type else "bare"
                if "Exception" not in t and t != "bare":
                    continue
                body = "\n".join(ast.unparse(s) for s in handler.body)
                if _CAST_SINK.search(body):
                    continue
                # Deferred report: handler records *_err, function sinks it.
                if re.search(r"\w*_err\w*\s*=", body) and _CAST_SINK.search(fnbody):
                    continue
                rows.append((rel, fname, casts[-1], handler.lineno))
    return rows


_CAST_ROWS = _cast_rows()


@pytest.mark.parametrize(
    "rel,fname,inner,lineno", _CAST_ROWS,
    ids=[f"{r[0]}:{r[3]}:{r[2]}" for r in _CAST_ROWS] or ["none"])
def test_cast_read_failure_reaches_a_sink(rel, fname, inner, lineno):
    assert (rel, fname, inner) in _CAST_ALLOWLIST, (
        f"{rel}:{lineno} in {fname}: cast read {inner} failure reads as "
        f"absent/empty -- route it to dropped/exec_skips (or on_error), "
        f"raise, or allowlist as probe/fallback/design with a reason")


def test_cast_allowlist_has_no_stale_entries():
    live = {(rel, fname, inner) for rel, fname, inner, _ in _CAST_ROWS}
    stale = set(_CAST_ALLOWLIST) - live
    assert not stale, f"stale cast-read allowlist entries: {stale}"


def _safe_on_error_param_rows():
    """_safe(on_error=<param>) where the param defaults to None: the
    fence above skips any _safe with an on_error keyword, so a caller
    omitting it silently reopens the swallow. Such a parameter must be
    required (no default) or the site must sink via dropped/ctx."""
    rows = []
    for path in sorted(_SRC.rglob("*.py")):
        rel = path.relative_to(_SRC).as_posix()
        tree = ast.parse(path.read_text(encoding="utf-8", errors="replace"))
        parents = {}
        for node in ast.walk(tree):
            for child in ast.iter_child_nodes(node):
                parents[child] = node
        for node in ast.walk(tree):
            if not (isinstance(node, ast.Call)
                    and _call_name(node) == "_safe"):
                continue
            for kw in node.keywords:
                if kw.arg != "on_error" or not isinstance(kw.value, ast.Name):
                    continue
                cur, fn = node, None
                while cur in parents:
                    cur = parents[cur]
                    if isinstance(cur, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        fn = cur
                        break
                if fn is None:
                    continue
                defaults = {}
                args, defs = fn.args.args, fn.args.defaults
                for a, d in zip(args[len(args) - len(defs):], defs):
                    defaults[a.arg] = ast.unparse(d)
                for a, d in zip(fn.args.kwonlyargs, fn.args.kw_defaults):
                    if d is not None:
                        defaults[a.arg] = ast.unparse(d)
                if defaults.get(kw.value.id) == "None":
                    rows.append((rel, fn.name, kw.value.id, node.lineno))
    return rows


_SAFE_PARAM_ROWS = _safe_on_error_param_rows()


@pytest.mark.parametrize(
    "rel,fname,param,lineno", _SAFE_PARAM_ROWS,
    ids=[f"{r[0]}:{r[3]}:{r[2]}" for r in _SAFE_PARAM_ROWS] or ["none"])
def test_safe_on_error_param_cannot_default_to_none(rel, fname, param, lineno):
    raise AssertionError(
        f"{rel}:{lineno} in {fname}: _safe(on_error={param}) with "
        f"{param}=None default -- make on_error required or sink via "
        f"dropped/ctx so an omitting caller cannot silently swallow")


# --- Generalized seam (#936-#944): GUID lookup + conditional sink --------
# #935 fenced cast/ops-named reads. These slices escaped because
# (1) flexicon `Object(guid)` / getattr-lookup calls match neither
# _OPS_CALL nor _CAST_CALL, and absence itself raises FP_ParameterError,
# so a broad swallow mislabels host read failures as not-copied/absent
# (and, in the idempotency guard, would Create a duplicate GUID);
# (2) the token cast ladder was allowlisted as probe/fallback, but
# wrong-type is TypeError -- non-TypeError is a host read failure that
# silently skipped the token/analysis (entries removed above; the
# cast fence now bites on regression); (3) a handler whose sink sits
# under a data condition (`if analysis is not None: report`) passed
# the sink regex while the other branch fell through silent.
# Principle: failure != absent/not-copied/skip. GUID lookups must
# carve out FP_ParameterError (genuine absence) and sink/raise the
# rest; conditional sinks must cover every data branch or be
# allowlisted with a reason. _resolve_target_by_guid (categories,
# warning-log only, no sink threaded through ~30 callers) and
# matcher._find_by_guid/_find_by_fingerprint (preview matching, no
# sink) are named DESIGN residuals, not fenced here.
_GUID_LOOKUP_FUNCS = {
    "_target_object_by_guid", "_target_object", "_resolve_guid_in_target",
    "_idempotency_guard",
}
_GUID_SINK = re.compile(
    r"exec_skip|_append_dropped|dropped|_report_\w+\(|on_error|"
    r"report_sink|Warning|raise")


def _guid_lookup_rows():
    rows = []
    for path in sorted(_SRC.rglob("*.py")):
        rel = path.relative_to(_SRC).as_posix()
        tree = ast.parse(path.read_text(encoding="utf-8", errors="replace"))
        parents = {}
        for node in ast.walk(tree):
            for child in ast.iter_child_nodes(node):
                parents[child] = node
        for node in ast.walk(tree):
            if not isinstance(node, ast.Try):
                continue
            calls = [_call_name(c) for s in node.body
                     for c in ast.walk(s) if isinstance(c, ast.Call)]
            cur, fname = node, "<module>"
            while cur in parents:
                cur = parents[cur]
                if isinstance(cur, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    fname = cur.name
                    break
            if not ({"Object", "lookup", "getter"} & set(calls)):
                continue
            if fname not in _GUID_LOOKUP_FUNCS and "Object" not in calls:
                continue
            for handler in node.handlers:
                t = ast.unparse(handler.type) if handler.type else "bare"
                if "Exception" not in t and t != "bare":
                    continue
                body = "\n".join(ast.unparse(s) for s in handler.body)
                rows.append((rel, fname, handler.lineno, body))
    return rows


_GUID_ROWS = _guid_lookup_rows()


@pytest.mark.parametrize(
    "rel,fname,lineno,body", _GUID_ROWS,
    ids=[f"{r[0]}:{r[2]}:{r[1]}" for r in _GUID_ROWS] or ["none"])
def test_guid_lookup_distinguishes_absent_from_read_failure(
        rel, fname, lineno, body):
    assert "FP_ParameterError" in body, (
        f"{rel}:{lineno} in {fname}: GUID lookup handler does not carve "
        f"out FP_ParameterError (genuine absence) -- read failures will "
        f"mislabel as absent/not-copied")
    assert _GUID_SINK.search(body), (
        f"{rel}:{lineno} in {fname}: GUID lookup read failure reaches "
        f"no sink and does not raise")


# Conditional sink: sink call nested under a data-condition If inside a
# broad handler, with no sink/raise on the other branch. Sink-presence
# guards (`if dropped is not None: report`) are caller contract, not
# data branches, and are excluded by the test-text filter.
_COND_SINK_ALLOWLIST = {
    ('Lib/pictures.py', '_own_file_in_pictures_folder'):
        'owned=True already landed; post-ownership failure returns True, '
        'no skip/mislabel (2026-12-29 audit)',
    ('Lib/categories.py', 'natural_classes_execute_action'):
        'PhNCSegments sync failure tolerated: SegmentsRC wired explicitly '
        'below regardless; PhNCFeatures re-raises (2026-12-29 audit)',
    ('Lib/owned.py', '_get_owned_factory'):
        'fallback ladder: string-name GetService retry, raise when no '
        'retry remains (2026-12-29 audit)',
}
_SINK_GUARD = re.compile(
    r"(dropped|exec_skips|errors|on_\w+|outcome|_skip\w*|"
    r"record_failure|_failure_out|recorded) (is not None|is None)|"
    r"^(dropped|exec_skips|errors|on_\w+|outcome|recorded|record_failure)$")


def _cond_sink_rows():
    rows = []
    for path in sorted(_SRC.rglob("*.py")):
        rel = path.relative_to(_SRC).as_posix()
        if rel == "Lib/verified_write.py":
            continue
        tree = ast.parse(path.read_text(encoding="utf-8", errors="replace"))
        parents = {}
        for node in ast.walk(tree):
            for child in ast.iter_child_nodes(node):
                parents[child] = node
        for node in ast.walk(tree):
            if not isinstance(node, ast.Try):
                continue
            cur, fname = node, "<module>"
            while cur in parents:
                cur = parents[cur]
                if isinstance(cur, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    fname = cur.name
                    break
            for handler in node.handlers:
                t = ast.unparse(handler.type) if handler.type else "bare"
                if "Exception" not in t and t != "bare":
                    continue
                for stmt in handler.body:
                    if not isinstance(stmt, ast.If):
                        continue
                    if not _CAST_SINK.search(ast.unparse(stmt)):
                        continue
                    if _SINK_GUARD.search(ast.unparse(stmt.test)):
                        continue
                    other = "\n".join(ast.unparse(s) for s in stmt.orelse)
                    # Only unconditional (non-If) sibling sinks cover
                    # this branch; a sink under the opposite data
                    # condition is exactly the #944 shape.
                    rest = "\n".join(
                        ast.unparse(s) for s in handler.body
                        if s is not stmt and not isinstance(s, ast.If))
                    if _CAST_SINK.search(other + rest):
                        continue
                    rows.append((rel, fname, handler.lineno))
    return rows


_COND_ROWS = _cond_sink_rows()


@pytest.mark.parametrize(
    "rel,fname,lineno", _COND_ROWS,
    ids=[f"{r[0]}:{r[2]}:{r[1]}" for r in _COND_ROWS] or ["none"])
def test_conditional_sink_covers_every_data_branch(rel, fname, lineno):
    assert (rel, fname) in _COND_SINK_ALLOWLIST, (
        f"{rel}:{lineno} in {fname}: sink under a data condition, other "
        f"branch silent -- report on every branch or allowlist with a "
        f"reason")


def test_cond_sink_allowlist_has_no_stale_entries():
    live = {(rel, fname) for rel, fname, _ in _COND_ROWS}
    stale = set(_COND_SINK_ALLOWLIST) - live
    assert not stale, f"stale conditional-sink allowlist entries: {stale}"
