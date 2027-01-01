"""Human-evaluation gate + analysis reproduction (Feature 026, US2/US3/US4).

The feature's differentiating value: reproduce the wordform analyses a **human**
approved or denied, under the never-silent, non-destructive, Preview-before-
mutate contract. Machine/parser-only and un-evaluated analyses are gated out as
ephemeral (FR-006). Closure-scoped to the selected texts (FR-001a).

Covers (per specs/026-texts-wordforms/contracts/):
- analysis-human-eval-walk.md   — human-eval gate, verdict, category resolve-or-report
- morph-bundle-identity-wiring.md — GUID identity wiring + needs-review downgrade
- segment-alignment.md          — Segment.AnalysesRS reproduction (raw-LCM fallback)
- human-agent-provisioning.md   — one provisioned/reused human agent per run

Wires morph-bundle references by source-GUID identity lookup against the per-run
target GUID index (R4) — NOT the 024 possibility resolver (a missing sense is
reported + needs-review, never fabricated).

flexicon accessors (grounded live via FLExTools MCP static surface, 2026-07-12):
`WfiAnalyses` (`GetAll`, `GetHumanEvaluation`, `GetCategory`, `GetMorphBundles`,
`GetGlosses`, `Create`, `ApproveAnalysis`, `RejectAnalysis`, `SetCategory`),
`WfiMorphBundles` (`GetAll`, `GetForm`, `GetSense`, `GetMSA`, `GetMorph`,
`GetInflType`, `GetInflectionClass`, `Create`, `SetForm`, `SetSense`, `SetMSA`,
`SetMorph`, `SetInflType`, `SetInflectionClass`), `Wordforms`
(`Find`, `Create`, `GetSpellingStatus`, `SetSpellingStatus`, `ApproveSpelling`),
`Segments.GetAnalyses`, `Agents` (`GetHumanAgents`, `FindByType`, `Create`,
`SetHuman`, `IsHuman`). Imported lazily so this module stays import-safe
without a live LCM host.
"""
from __future__ import annotations

import logging
from typing import List, Optional

if __package__:
    from . import categories as _categories_mod
    from .models import (
        AlignmentToken,
        AlignmentTokenKind,
        AnalysisPlan,
        DroppedItemRecord,
        EvalVerdict,
        GrammarCategory,
        GlossPlan,
        IdentityRef,
        MorphBundlePlan,
        ProvisionedAgent,
        ReferenceAction,
        ReferenceCardinality,
        ReferenceDecision,
        ReferenceFieldSpec,
    )
    from . import categories as _categories_mod
    from . import references as _references
    from . import texts as _texts
    from . import verified_write as _verified_write
    from .lcm_unwrap import unwrap as _unwrap
else:  # pragma: no cover
    import categories as _categories_mod  # type: ignore
    from models import (  # type: ignore
        AlignmentToken,
        AlignmentTokenKind,
        AnalysisPlan,
        DroppedItemRecord,
        EvalVerdict,
        GrammarCategory,
        GlossPlan,
        IdentityRef,
        MorphBundlePlan,
        ProvisionedAgent,
        ReferenceAction,
        ReferenceCardinality,
        ReferenceDecision,
        ReferenceFieldSpec,
    )
    import categories as _categories_mod  # type: ignore
    import references as _references  # type: ignore
    import texts as _texts  # type: ignore
    import verified_write as _verified_write  # type: ignore
    from lcm_unwrap import unwrap as _unwrap  # type: ignore

_log = logging.getLogger("gramtrans.Lib.wordforms")


def _report_texts_drop(dropped, record, ctx=None) -> None:
    """Preview/Move texts losses: FR-010 list or ``context._exec_skips`` (#138)."""
    _categories_mod._append_dropped_once_or_exec_skip(
        dropped, record, ctx, category=GrammarCategory.TEXTS)


def _report_drop(dropped, ctx, owner_kind, owner_guid, field_name, reason,
                 item_name="", item_guid="", owner_label="") -> None:
    """One never-silent loss record (non-safe surface: failure/absent ops
    with work pending must reach dropped/exec_skips, never a bare return)."""
    _report_texts_drop(dropped, DroppedItemRecord(
        owner_kind=owner_kind, owner_guid=owner_guid or "?",
        owner_label=owner_label, field_name=field_name,
        item_name=item_name, item_guid=item_guid, reason=reason), ctx)


# Shared helpers from Lib/texts.py — one definition of the WS gate / GUID reader.
_guid_str = _texts._guid_str
capture_per_ws = _texts.capture_per_ws
target_ws_ids = _texts.target_ws_ids
gate_ws_id = _texts.gate_ws_id
id_to_handle = _texts.id_to_handle
_is_dotnet_object = _texts._is_dotnet_object

_AGENT_NAME = "GramTrans"  # provisioned human agent name (FR-009)


# ===========================================================================
# T019 — per-run target GUID index (R4, plan.md Performance Goals)
# ===========================================================================

def build_target_guid_index(ctx, target) -> dict:
    """Return (building + caching once on `ctx._wf_guid_index`) the source-GUID
    → target lexical-object index for morph-bundle wiring.

    Sources, in priority order:
      1. the per-run 024/025 copy-set (`ctx._copy_set`, source_guid → target
         obj) — the objects created earlier this run. Boolean placeholder
         entries (Preview-phase marks) are excluded; only real objects count.
    A miss is resolved lazily against the live target by source GUID (024's
    GUID-preserving create) in `_resolve_ref`. NOT the 024 possibility resolver
    (R4): a missing sense is reported + needs-review, never fabricated.
    """
    idx = getattr(ctx, "_wf_guid_index", None)
    if idx is not None:
        return idx
    idx = {}
    copy_set = getattr(ctx, "_copy_set", None) or {}
    for guid, obj in copy_set.items():
        if obj is True or obj is False or obj is None:
            continue
        idx[str(guid).lower()] = obj
    try:
        object.__setattr__(ctx, "_wf_guid_index", idx)
    except Exception:
        setattr(ctx, "_wf_guid_index", idx)
    return idx


def _target_object_by_guid(target, guid: str, *, dropped=None, ctx=None):
    """Best-effort live-target lookup by (source-preserved) GUID, or None.

    Returns ``_TARGET_GUID_READ_FAILED`` when ``Object`` raised (reported:
    failure ≠ absent)."""
    if not guid:
        return None
    getter = getattr(target, "Object", None)
    if getter is None:
        return None
    try:
        return getter(guid)
    except Exception as exc:  # noqa: BLE001 -- failure != missing referent
        if type(exc).__name__ == "FP_ParameterError":
            return None  # flexicon Object(): GUID genuinely absent
        _report_drop(
            dropped, ctx, "CmObject", guid, "Guid",
            "target morph-bundle referent could not be read by GUID, "
            "so wiring may be left unset: "
            f"{type(exc).__name__}: {exc}",
            item_guid=guid)
        return _TARGET_GUID_READ_FAILED


def _resolve_ref(ctx, target, field_name: str, referent, *,
                 dropped=None) -> Optional[IdentityRef]:
    """Build an IdentityRef for a source morph-bundle referent, or None when the
    source did not set that reference (absent ≠ unresolved)."""
    if referent is None:
        return None
    guid = _guid_str(referent)
    idx = build_target_guid_index(ctx, target)
    obj = idx.get(guid)
    if obj is None:
        obj = _target_object_by_guid(target, guid, dropped=dropped, ctx=ctx)
    if obj is _TARGET_GUID_READ_FAILED:
        return IdentityRef(
            field_name=field_name, source_guid=guid,
            target_obj=None, resolved=False,
            target_lookup_read_failed=True)
    return IdentityRef(
        field_name=field_name, source_guid=guid,
        target_obj=obj, resolved=obj is not None,
    )


# ===========================================================================
# T020 — human-agent provisioning (FR-009, human-agent-provisioning.md)
# ===========================================================================

def plan_agent(target, ctx, dropped=None) -> ProvisionedAgent:
    """Resolve the owning human agent once per run → `models.ProvisionedAgent`.

    Prefer an existing target human agent (reuse → `created=False`, Link in
    Preview); else plan a create (`created=True`, Add). Never raises.
    """
    cached = getattr(ctx, "_wf_agent_decision", None)
    if cached is not None:
        return cached
    agent_ops = getattr(target, "Agents", None)
    existing = None
    read_err = None
    if agent_ops is not None:
        for accessor in ("GetHumanAgents",):
            fn = getattr(agent_ops, accessor, None)
            if fn is None:
                continue
            try:
                agents = list(fn() or [])
            except Exception as exc:  # noqa: BLE001 -- reported if no fallback
                read_err = exc
                agents = []
            if agents:
                existing = agents[0]
                break
        if existing is None:
            fbt = getattr(agent_ops, "FindByType", None)
            if fbt is not None:
                try:
                    agents = list(fbt(True) or [])
                    if agents:
                        existing = agents[0]
                except Exception as exc:  # noqa: BLE001
                    read_err = read_err or exc
    if existing is None and read_err is not None:
        # No fallback found an agent: planning a create may duplicate an
        # existing human agent the read failure hid -- never silent.
        _report_drop(
            dropped, ctx, "CmAgent", "?", "Agents",
            "existing human agents could not be read from the target, so "
            "a new agent may be created instead of reusing one: "
            f"{type(read_err).__name__}: {read_err}")
    decision = ProvisionedAgent(
        target_agent=existing, created=existing is None,
    )
    _stash(ctx, "_wf_agent_decision", decision)
    return decision


def apply_agent(decision, target, ctx, dropped=None):
    """Move-mode — realize the ProvisionedAgent and cache it on `ctx._wf_agent`.

    When `created`, `Agents.Create(name)` then `SetHuman(agent, person=None)` to
    mark it human. Cached so every evaluation this run reuses the single agent
    (no per-evaluation duplication, FR-009). Returns the agent (or None)."""
    cached = getattr(ctx, "_wf_agent", None)
    if cached is not None:
        return cached
    agent = decision.target_agent if decision is not None else None
    agent_ops = getattr(target, "Agents", None)
    if agent is None and getattr(decision, "created", False):
        create = getattr(agent_ops, "Create", None)
        if create is None:
            _report_drop(
                dropped, ctx, "CmAgent", "?", "Create",
                "human agent could not be created: target has no "
                "Agents.Create operations surface",
                item_name=_AGENT_NAME)
        else:
            try:
                agent = create(_AGENT_NAME)
            except Exception as exc:  # noqa: BLE001 -- reported, not silent
                _report_drop(
                    dropped, ctx, "CmAgent", "?", "Create",
                    f"human agent create failed: {type(exc).__name__}: {exc}",
                    item_name=_AGENT_NAME)
                agent = None
            if agent is not None:
                set_human = getattr(agent_ops, "SetHuman", None)
                if set_human is None:
                    _report_drop(
                        dropped, ctx, "CmAgent", _guid_str(agent), "Human",
                        "provisioned agent could not be marked human: "
                        "target has no Agents.SetHuman operations surface",
                        item_name=_AGENT_NAME)
                else:
                    try:
                        set_human(agent, None)
                    except Exception as exc:  # noqa: BLE001
                        _report_drop(
                            dropped, ctx, "CmAgent", _guid_str(agent),
                            "Human",
                            "provisioned agent could not be marked human: "
                            f"{type(exc).__name__}: {exc}",
                            item_name=_AGENT_NAME)
    _stash(ctx, "_wf_agent", agent)
    return agent


# ===========================================================================
# T021/T026/T030 — analysis human-evaluation walk
# ===========================================================================

def _pos_spec() -> ReferenceFieldSpec:
    """CategoryRA target list = LangProject.PartsOfSpeechOA (resolve-or-report)."""
    return ReferenceFieldSpec(
        owner_class="WfiAnalysis",
        field_name="CategoryRA",
        cardinality=ReferenceCardinality.ATOMIC,
        target_list_path=lambda target: target.Cache.LangProject.PartsOfSpeechOA,
        hierarchical=True,
    )


def _verdict_from_eval(evaluation) -> Optional[EvalVerdict]:
    """Map a human `ICmAgentEvaluation` to HUMAN_APPROVED / HUMAN_DENIED.

    Reads the evaluation's approve flag (`Approves`, falling back to `Accepted`).
    A truthy int/bool → approved; falsy → denied. Returns None only when no
    evaluation is present (caller gates that out first). [PROBE] confirm the
    exact flag encoding on the live surface (research R1 / T039).
    """
    if evaluation is None:
        return None
    for attr in ("Approves", "Accepted"):
        val = getattr(evaluation, attr, None)
        if val is not None:
            # LCM: 0/False = disapprove, otherwise approve. (Human evals that
            # exist are approve-or-deny; no "no opinion".)
            return EvalVerdict.HUMAN_APPROVED if val else EvalVerdict.HUMAN_DENIED
    # Evaluation present but no readable flag → treat as approve (a human
    # bothered to evaluate); safest non-destructive assumption, still copied.
    return EvalVerdict.HUMAN_APPROVED


class _ApprovalEval:
    """Lightweight human-evaluation stand-in built from a live
    `IWfiAnalysis.ApprovalStatusIcon`, carrying the `Approves` flag that
    `_verdict_from_eval` reads. Only constructed for a genuine human opinion
    (icon 1 = approved / 2 = disapproved); never for parser-only (icon 0)."""
    __slots__ = ("Approves",)

    def __init__(self, approves: bool):
        self.Approves = approves


def _live_human_evaluation(analysis, dropped=None, ctx=None):
    """Human evaluation from the LIVE LCM surface, or None (FR-006 gate).

    2026-07-15 live-proof fix: `WfiAnalyses.GetHumanEvaluation` and the
    `GetHumanEvaluation()` / `human_evaluation` object hooks that the offline
    fakes expose do NOT exist on a live `IWfiAnalysis`. Without a live path the
    gate returned None for every real analysis, so `plan_analyses` skipped them
    all as "parser-only" and 219 human-approved analyses were silently dropped
    (SC-003 violation). The live human/default-agent opinion is read off
    `IWfiAnalysis.ApprovalStatusIcon`: 1 = approved, 2 = disapproved, 0/other =
    no human opinion (parser-only / unevaluated -> excluded, FR-008).

    Reads the icon via a cast to `IWfiAnalysis` (required live -- the base
    `IAnalysis` does not expose it); falls back to a duck-typed
    `ApprovalStatusIcon` attribute when SIL.LCModel is unavailable (offline
    live-shaped fakes). A bare wordform / gloss token that does not cast ->
    None (no analysis-level human opinion)."""
    icon = None
    read_err = None
    if _is_dotnet_object(analysis):
        # Live object: a cast/import/read failure is a FAILURE, not a
        # parser-only verdict -- report it if no fallback icon reads.
        # (Duck-typed fakes skip the cast entirely, as in
        # `_normalize_token_to_analysis`.)
        try:
            from SIL.LCModel import IWfiAnalysis  # noqa: PLC0415
            icon = IWfiAnalysis(analysis).ApprovalStatusIcon
        except Exception as exc:  # noqa: BLE001
            read_err = exc
            icon = None
    if icon is None:
        try:
            icon = getattr(analysis, "ApprovalStatusIcon", None)
        except Exception as exc:  # noqa: BLE001
            read_err = read_err or exc
            icon = None
    if icon == 1:
        return _ApprovalEval(True)
    if icon == 2:
        return _ApprovalEval(False)
    if read_err is not None:
        _report_human_eval_read_failure(
            dropped, ctx, "WfiAnalysis", _guid_str(analysis) or "?", read_err)
    return None


def _report_human_eval_read_failure(dropped, ctx, owner_kind, owner_guid, exc) -> None:
    """#138: GetHumanEvaluation read errors must not masquerade as parser-only."""
    _report_texts_drop(dropped, DroppedItemRecord(
        owner_kind=owner_kind,
        owner_guid=owner_guid or "?",
        owner_label="",
        field_name="HumanEvaluation",
        item_name="",
        item_guid="",
        reason=("human evaluation could not be read from the source: "
                f"{type(exc).__name__}: {exc}"),
    ), ctx)


def _human_evaluation(source, analysis, dropped=None, ctx=None):
    """Return the analysis's human evaluation object, or None (the FR-006 gate).

    Order: (1) the fake `WfiAnalyses.GetHumanEvaluation` ops hook; (2) a fake
    object exposing `GetHumanEvaluation()` / `human_evaluation`; (3) the LIVE
    LCM surface via `_live_human_evaluation` (`IWfiAnalysis.ApprovalStatusIcon`).
    Paths (1)/(2) keep the offline fakes working; path (3) is the 2026-07-15
    live-proof fix (see `_live_human_evaluation` -- without it every live
    analysis was silently dropped)."""
    analysis_guid = _guid_str(analysis) or "?"
    wa_ops = getattr(source, "WfiAnalyses", None)
    if wa_ops is not None and hasattr(wa_ops, "GetHumanEvaluation"):
        try:
            return wa_ops.GetHumanEvaluation(analysis)
        except Exception as exc:  # noqa: BLE001 -- reported, not parser-only
            _report_human_eval_read_failure(
                dropped, ctx, "WfiAnalysis", analysis_guid, exc)
            return None
    # Fake object fallbacks (offline duck-typed analyses).
    fn = getattr(analysis, "GetHumanEvaluation", None)
    if callable(fn):
        try:
            return fn()
        except Exception as exc:  # noqa: BLE001
            _report_human_eval_read_failure(
                dropped, ctx, "WfiAnalysis", analysis_guid, exc)
            return None
    fake_attr = getattr(analysis, "human_evaluation", None)
    if fake_attr is not None:
        return fake_attr
    # Live LCM surface (real IWfiAnalysis has none of the above).
    return _live_human_evaluation(analysis, dropped, ctx)


def _iter_segment_wordforms(source, segment, *, dropped=None, ctx=None):
    """Yield the (wordform, [analyses]) pairs occurring in a segment.

    Uses `Segments.GetAnalyses` (tokens) and groups by owning wordform via
    `WfiAnalyses.GetOwningWordform`. Tolerant of a fake segment exposing
    `wordforms` (list of objects each with `.analyses`)."""
    seg_ops = getattr(source, "Segments", None)
    wa_ops = getattr(source, "WfiAnalyses", None)
    # Fake fast-path.
    fake_wfs = getattr(segment, "wordforms", None)
    if fake_wfs is not None:
        for wf in fake_wfs:
            yield wf, list(getattr(wf, "analyses", None) or [])
        return
    if seg_ops is None:
        return
    tokens: list = []
    read_err = None
    if hasattr(seg_ops, "GetAnalyses"):
        try:
            tokens = list(seg_ops.GetAnalyses(segment) or [])
        except Exception as exc:  # noqa: BLE001 -- reported when no fallback
            read_err = exc
    if not tokens:
        tokens = list(getattr(segment, "analyses_rs", None) or [])
    if read_err is not None and not tokens:
        seg_guid = _guid_str(segment) or "?"
        _log.warning(
            "plan_analyses: segment %s analyses could not be read: %s: %s",
            seg_guid, type(read_err).__name__, read_err)
        _report_texts_drop(dropped, DroppedItemRecord(
            owner_kind="Segment",
            owner_guid=seg_guid,
            owner_label="",
            field_name="AnalysesRS",
            item_name="",
            item_guid="",
            reason=("segment analyses could not be read from the source: "
                    f"{type(read_err).__name__}: {read_err}"),
        ), ctx)
        return
    seen = {}
    order = []
    for tok in tokens:
        # Resolve the owning wordform via the token's ANALYSIS: a gloss token's
        # owning wordform is found off its analysis (`GetOwningWordform(gloss)`
        # does not resolve one), which is what lets the apply side capture the
        # wordform form and find-or-create the target wordform (2026-07-15 live
        # proof: without this, gloss-backed analyses grouped under the gloss,
        # `GetForm` returned empty, and the target wordform could not be made).
        analysis = _normalize_token_to_analysis(tok, dropped=dropped, ctx=ctx)
        probe = analysis if analysis is not None else tok
        wf = None
        if wa_ops is not None:
            try:
                wf = wa_ops.GetOwningWordform(probe)
            except Exception as exc:  # noqa: BLE001 -- reported below
                if analysis is not None:
                    # Gloss/analysis-backed token: bucketing it under the
                    # gloss mis-associates human-approved content. Report
                    # and skip the token instead (#919).
                    _report_texts_drop(dropped, DroppedItemRecord(
                        owner_kind="WfiAnalysis",
                        owner_guid=_guid_str(analysis) or "?",
                        owner_label="",
                        field_name="OwningWordform",
                        item_name="",
                        item_guid="",
                        reason=("owning wordform could not be read from "
                                f"the source: {type(exc).__name__}: {exc}"),
                    ), ctx)
                    continue
                # Bare wordform / punctuation (#919): still bucket on `tok`,
                # but a read failure is not "no owning wordform" — report it.
                _report_texts_drop(dropped, DroppedItemRecord(
                    owner_kind="WfiWordform",
                    owner_guid=_guid_str(tok) or "?",
                    owner_label="",
                    field_name="OwningWordform",
                    item_name="",
                    item_guid="",
                    reason=("owning wordform could not be read from "
                            f"the source: {type(exc).__name__}: {exc}"),
                ), ctx)
                wf = None
        if wf is None:
            wf = tok  # bare wordform / punctuation token
        key = _guid_str(wf)
        if key not in seen:
            seen[key] = []
            order.append((key, wf))
        seen[key].append(tok)
    for key, wf in order:
        yield wf, seen[key]


def _normalize_token_to_analysis(token, *, dropped=None, ctx=None):
    """Resolve a `Segment.AnalysesRS` token to the `IWfiAnalysis` to reproduce,
    or None for a non-analysis token (bare wordform / punctuation).

    Real FLEx interlinear segments reference the CHOSEN token per word, which is
    most often an `IWfiGloss` (the linguist's chosen gloss) whose owning
    `IWfiAnalysis` carries the human approval + morph bundles -- only
    occasionally a bare `IWfiAnalysis`. (2026-07-15 live proof: 204 gloss tokens
    vs 2 direct analysis tokens on Ejagham Mini; treating every token as an
    analysis and casting to `IWfiAnalysis` missed all 204 glossed words.) Maps:
    `IWfiAnalysis` -> itself; `IWfiGloss` -> its owning `IWfiAnalysis`;
    `IWfiWordform` / `IPunctuationForm` / other -> None.

    Offline duck-typed fallback (no SIL.LCModel): a fake gloss token exposes
    `owning_analysis`; a token exposing `is_analysis == False` is a non-analysis
    (skip); any other fake token is treated as the analysis itself -- back-compat
    with the pre-existing fakes that model segment tokens as bare analyses."""
    if not _is_dotnet_object(token):
        # Duck-typed offline fake. Branch on the OBJECT, not on whether
        # SIL.LCModel happens to be importable: once anything in the process
        # has loaded the LCM assemblies (e.g. another test importing flexicon),
        # the import below succeeds and every cast of a pure-Python fake raises
        # -- which used to return None and silently drop every fake token.
        owning = getattr(token, "owning_analysis", None)
        if owning is not None:
            return owning
        if getattr(token, "is_analysis", True) is False:
            return None
        return token
    try:
        from SIL.LCModel import IWfiAnalysis, IWfiGloss  # noqa: PLC0415
    except Exception as exc:  # noqa: BLE001 -- live token, host unreadable
        _report_texts_drop(dropped, DroppedItemRecord(
            owner_kind="Segment", owner_guid="?", owner_label="",
            field_name="AnalysesRS", item_name="",
            item_guid=_guid_str(token) or "",
            reason=("segment token could not be classified because the "
                    "LCM interface surface could not be read: "
                    f"{type(exc).__name__}: {exc}")), ctx)
        return None
    try:
        return IWfiAnalysis(token)
    except TypeError:
        # Wrong LCM surface for this token — try gloss-backed analysis next.
        pass
    except Exception as exc:  # noqa: BLE001 -- analysis cast/read failure
        _report_texts_drop(dropped, DroppedItemRecord(
            owner_kind="WfiAnalysis",
            owner_guid=_guid_str(token) or "?",
            owner_label="",
            field_name="IWfiAnalysis",
            item_name="",
            item_guid="",
            reason=("segment analysis token could not be read "
                    f"from the source: {type(exc).__name__}: {exc}"),
        ), ctx)
        return None
    try:
        gloss = IWfiGloss(token)
    except TypeError:
        # Wrong LCM surface for this token (wordform / punctuation) — not a
        # gloss-backed analysis and not a reportable read failure.
        return None
    except Exception as exc:  # noqa: BLE001 -- gloss cast/read failure
        _report_texts_drop(dropped, DroppedItemRecord(
            owner_kind="WfiGloss",
            owner_guid=_guid_str(token) or "?",
            owner_label="",
            field_name="IWfiGloss",
            item_name="",
            item_guid="",
            reason=("segment gloss token could not be read "
                    f"from the source: {type(exc).__name__}: {exc}"),
        ), ctx)
        return None
    try:
        return IWfiAnalysis(gloss.Owner)
    except Exception as exc:  # noqa: BLE001 -- gloss w/ unreadable owner
        _report_texts_drop(dropped, DroppedItemRecord(
            owner_kind="WfiGloss",
            owner_guid=_guid_str(token) or "?",
            owner_label="",
            field_name="Owner",
            item_name="",
            item_guid="",
            reason=("segment gloss owning analysis could not be read "
                    f"from the source: {type(exc).__name__}: {exc}"),
        ), ctx)
        return None


def plan_analyses(segment, source, target, ctx, resolver_cache, dropped) -> List:
    """Per-segment pure/decision pass → list of `models.AnalysisPlan`.

    Normalizes each `Segment.AnalysesRS` token to its owning `IWfiAnalysis`
    (`_normalize_token_to_analysis` -- a gloss token resolves to its analysis;
    bare wordform / punctuation tokens are skipped), then keeps only analyses
    with a non-null human evaluation (FR-006); sets the verdict from the eval's
    approve flag (FR-007); resolves CategoryRA via `resolve_or_report_category`
    (FR-011); builds morph bundles (delegated) and computes `needs_review` (an
    approve that lost ≥1 morpheme referent, FR-014; a deny is never downgraded,
    FR-015); captures the WS-gated wordform form + spelling status (FR-013). No
    writes. A given analysis referenced by several gloss tokens is planned once
    (per-wordform dedup by GUID).
    """
    ws_map = dict(getattr(ctx, "_ws_map", None) or {})
    tgt_ws_ids = target_ws_ids(target, dropped, ctx)
    wf_ops = getattr(source, "Wordforms", None)
    plans: List[AnalysisPlan] = []

    for wordform, tokens in _iter_segment_wordforms(
            source, segment, dropped=dropped, ctx=ctx):
        wf_form = {}
        if wf_ops is not None and hasattr(wf_ops, "GetForm"):
            wf_form = capture_per_ws(
                lambda o, h: wf_ops.GetForm(o, h), wordform, source, ws_map, tgt_ws_ids,
                owner_kind="WfiWordform", owner_guid=_guid_str(wordform),
                owner_label="", field_name="Form", dropped=dropped, ctx=ctx,
            )
        spelling = None
        if wf_ops is not None and hasattr(wf_ops, "GetSpellingStatus"):
            def _spelling_failed(exc, _wf=wordform):
                _report_texts_drop(dropped, DroppedItemRecord(
                    owner_kind="WfiWordform",
                    owner_guid=_guid_str(_wf) or "?", owner_label="",
                    field_name="SpellingStatus", item_name="", item_guid="",
                    reason=("spelling status could not be read from the "
                            f"source: {type(exc).__name__}: {exc}")), ctx)
            spelling = _texts._safe(
                lambda: wf_ops.GetSpellingStatus(wordform),
                on_error=_spelling_failed)

        seen_analyses = set()
        for token in tokens:
            analysis = _normalize_token_to_analysis(
                token, dropped=dropped, ctx=ctx)
            if analysis is None:
                # bare wordform / punctuation token — no human analysis.
                continue
            akey = _guid_str(analysis)
            if akey in seen_analyses:
                # same analysis reached via multiple gloss tokens — plan once.
                continue
            seen_analyses.add(akey)
            evaluation = _human_evaluation(source, analysis, dropped, ctx)
            if evaluation is None:
                # FR-006: parser-only / un-evaluated — excluded (countable via
                # SC-001; nothing planned, no write).
                _log.debug("plan_analyses: skip non-human-evaluated analysis %s",
                           _guid_str(analysis))
                continue
            verdict = _verdict_from_eval(evaluation)
            wf_label = _first_text(wf_form)
            category_decision = resolve_or_report_category(
                analysis, target, resolver_cache, dropped, ctx=ctx,
                planned_pos_guids=getattr(ctx, "_planned_pos_guids", None))
            morph_bundles = tuple(plan_morph_bundles(
                analysis, target, ctx, dropped, context_label=wf_label))
            glosses = tuple(plan_glosses(analysis, source, target, ctx, dropped))

            # needs_review (FR-014): an APPROVE that lost ≥1 morpheme referent.
            # A DENY is never downgraded (FR-015).
            has_unresolved = any(mb.unresolved_refs() for mb in morph_bundles)
            needs_review = (verdict == EvalVerdict.HUMAN_APPROVED and has_unresolved)
            if needs_review:
                # FR-016: the downgrade itself is a reported gap — the approve is
                # written no-verdict (T027), so the report is the only signal the
                # linguist has to find and re-approve it once the morpheme lands.
                _report_texts_drop(dropped, DroppedItemRecord(
                    owner_kind="WfiAnalysis",
                    owner_guid=_guid_str(analysis) or "?",
                    owner_label=wf_label,
                    field_name="verdict",
                    item_name="needs-review",
                    item_guid=_guid_str(analysis),
                    reason="approve downgraded to needs-review: "
                           "unresolved morph-bundle reference(s)",
                ), ctx)

            plans.append(AnalysisPlan(
                source_guid=_guid_str(analysis),
                wordform_form=wf_form,
                wordform_guid=_guid_str(wordform),
                spelling_status=spelling,
                verdict=verdict,
                category_decision=category_decision,
                morph_bundles=morph_bundles,
                glosses=glosses,
                needs_review=needs_review,
                # Issue #287: flat record of the POST-downgrade category
                # decision (CREATE already suppressed to REPORT_DROPPED /
                # planned LINK), owner = analysis GUID as stamped at decide.
                reference_decisions=(
                    (_references.reference_decision_record(
                        "WfiAnalysis", _guid_str(analysis) or "?",
                        _pos_spec(), category_decision),)
                    if category_decision is not None else ()),
            ))
    return plans


def resolve_or_report_category(analysis, target, resolver_cache, dropped,
                               planned_pos_guids=None, ctx=None):
    """CategoryRA resolve-or-report variant → `models.ReferenceDecision` (FR-011).

    Calls `references.decide_reference` against `LangProject.PartsOfSpeechOA`,
    then downgrades any CREATE to REPORT_DROPPED: an absent POS is left unset and
    a DroppedItemRecord is emitted. A POS is NEVER fabricated for an analysis.
    Issue #166: when the absent POS is one THIS run creates
    (`planned_pos_guids`, source GUIDs of the planned POS adds), the decision is
    instead a planned LINK (`target_item=None`, `planned=True`) that Move rebinds
    against the POS the grammar leg has by then created. Nothing is reported.
    Returns None when the analysis has no category (nothing to write)."""
    category = getattr(analysis, "CategoryRA", None)
    if category is None and _is_dotnet_object(analysis):
        try:
            from SIL.LCModel import IWfiAnalysis  # noqa: PLC0415
            category = IWfiAnalysis(analysis).CategoryRA
        except Exception as exc:  # noqa: BLE001 -- reported below
            _report_drop(
                dropped, ctx, "WfiAnalysis", _guid_str(analysis) or "?",
                "CategoryRA",
                "analysis category could not be read from the source: "
                f"{type(exc).__name__}: {exc}")
            return None
    if category is None:
        category = getattr(analysis, "category", None)
    if category is None:
        return None
    spec = _pos_spec()
    # Issue #146: on Preview's planning cache a CREATE verdict primes
    # PlannedCreate placeholders. This function never creates, so it must not
    # leave behind any it added itself (that would turn later lookups of the
    # same POS, here or in another consumer, into phantom LINKs). Remember
    # which chain GUIDs were absent beforehand; touches only the chain.
    absent_before = []
    try:
        for anc in _references._ancestor_chain(category):
            g = _guid_str(anc)
            if g and resolver_cache.get(g) is None:
                absent_before.append(g)
    except Exception as exc:  # noqa: BLE001 -- placeholders may leak; report
        absent_before = []
        _report_drop(
            dropped, ctx, "WfiAnalysis", _guid_str(analysis) or "?",
            "CategoryRA",
            "category ancestor chain could not be read, so planned-create "
            "placeholders may leak into the resolver cache: "
            f"{type(exc).__name__}: {exc}",
            item_guid=_guid_str(category))
    owner_guid = _guid_str(analysis) or "?"
    try:
        decision = _references.decide_reference(
            category, target, spec, resolver_cache,
            owner_guid=owner_guid, owner_label="", dropped=dropped)
    except Exception as exc:  # noqa: BLE001 -- reported; CategoryRA unset
        _log.warning(
            "plan_analyses: category of analysis %s could not be resolved: "
            "%s: %s", owner_guid, type(exc).__name__, exc)
        _report_drop(
            dropped, ctx, "WfiAnalysis", owner_guid, "CategoryRA",
            "category could not be resolved against the target "
            f"part-of-speech list: {type(exc).__name__}: {exc}",
            item_name=_references._item_label(category),
            item_guid=_guid_str(category))
        decision = None
    finally:
        for g in absent_before:
            if _references.is_planned_create(resolver_cache.get(g)):
                del resolver_cache[g]
    if decision is None:
        return None
    if (planned_pos_guids
            and (decision.action == ReferenceAction.CREATE
                 or getattr(decision, "planned", False))
            and (_guid_str(category) or "").lower() in planned_pos_guids):
        return ReferenceDecision(action=ReferenceAction.LINK,
                                 target_item=None, source_item=category,
                                 planned=True)
    if (decision.action == ReferenceAction.CREATE
            or getattr(decision, "planned", False)
            or (decision.action == ReferenceAction.LINK
                and decision.target_item is None)):
        drop = DroppedItemRecord(
            owner_kind="WfiAnalysis",
            owner_guid=owner_guid,
            owner_label="",
            field_name="CategoryRA",
            item_name=_references._item_label(category),
            item_guid=_guid_str(category),
            reason="category not in target part-of-speech list",
        )
        _categories_mod._append_dropped_once_or_exec_skip(
            dropped, drop, ctx, category=GrammarCategory.TEXTS)
        return ReferenceDecision(
            action=ReferenceAction.REPORT_DROPPED,
            source_item=category,
            dropped=drop,
        )
    # decide_reference already collected decision.dropped when present (#285)
    return decision


# ===========================================================================
# T030 — word-level gloss human-evaluation gate (FR-008, US4)
# ===========================================================================

def _gloss_human_evaluation(source, gloss, dropped=None, ctx=None):
    """Return a WfiGloss's human evaluation, or None (the FR-008 gate).

    Prefers `WfiGlosses.GetHumanEvaluation`; tolerant of a duck-typed fake that
    exposes `GetHumanEvaluation` / `human_evaluation` on the gloss itself."""
    gloss_guid = _guid_str(gloss) or "?"
    gl_ops = getattr(source, "WfiGlosses", None)
    if gl_ops is not None and hasattr(gl_ops, "GetHumanEvaluation"):
        try:
            return gl_ops.GetHumanEvaluation(gloss)
        except Exception as exc:  # noqa: BLE001
            _report_human_eval_read_failure(
                dropped, ctx, "WfiGloss", gloss_guid, exc)
            return None
    fn = getattr(gloss, "GetHumanEvaluation", None)
    if callable(fn):
        try:
            return fn()
        except Exception as exc:  # noqa: BLE001
            _report_human_eval_read_failure(
                dropped, ctx, "WfiGloss", gloss_guid, exc)
            return None
    fake_attr = getattr(gloss, "human_evaluation", None)
    if fake_attr is not None:
        return fake_attr
    # Live LCM surface (real IWfiGloss has none of the above).
    return _live_gloss_human_evaluation(gloss, dropped, ctx)


def _live_gloss_human_evaluation(gloss, dropped=None, ctx=None):
    """Human evaluation for a live `IWfiGloss`, or None (FR-008 gate).

    2026-07-15 live-proof fix: `WfiGlosses.GetHumanEvaluation` and the
    `GetHumanEvaluation()` / `human_evaluation` object hooks are absent on the
    live surface (same divergence as the analysis gate), so 0 glosses were
    reproduced. A live `IWfiGloss` carries no independent agent opinion; it is
    human content iff its OWNING `IWfiAnalysis` is human-evaluated -- reuse
    `_live_human_evaluation` on the owning analysis (icon 1/2 -> eval, else
    None). Offline duck-typed fallback: a fake gloss exposing `owning_analysis`
    or a direct `ApprovalStatusIcon`."""
    if _is_dotnet_object(gloss):
        try:
            from SIL.LCModel import IWfiGloss, IWfiAnalysis  # noqa: PLC0415
            owner = IWfiAnalysis(IWfiGloss(gloss).Owner)
        except Exception as exc:  # noqa: BLE001 -- not parser-only; report
            _report_human_eval_read_failure(
                dropped, ctx, "WfiGloss", _guid_str(gloss) or "?", exc)
            return None
        return _live_human_evaluation(owner, dropped, ctx)
    # Duck-typed offline fake -- reached whether or not the LCM assemblies are
    # loadable in this process (see `_is_dotnet_object`).
    owning = getattr(gloss, "owning_analysis", None)
    if owning is not None:
        return _live_human_evaluation(owning, dropped, ctx)
    icon = getattr(gloss, "ApprovalStatusIcon", None)
    if icon == 1:
        return _ApprovalEval(True)
    if icon == 2:
        return _ApprovalEval(False)
    return None


def plan_glosses(analysis, source, target, ctx, dropped) -> List:
    """Pure/decision pass → list of human-evaluated `models.GlossPlan` (FR-008).

    Applies the SAME human-evaluation gate as analyses: a `WfiGloss` is kept iff
    it carries a non-null human evaluation. Parser-only / un-evaluated glosses
    are excluded (no plan, no write). Gloss forms are WS-gated (FR-020). No
    writes.
    """
    gl_ops = getattr(source, "WfiGlosses", None)
    ws_map = dict(getattr(ctx, "_ws_map", None) or {})
    tgt_ws_ids = target_ws_ids(target, dropped, ctx)

    analysis_guid = _guid_str(analysis) or "?"
    glosses: list = []
    read_err = None
    if gl_ops is not None and hasattr(gl_ops, "GetAll"):
        try:
            glosses = list(gl_ops.GetAll(analysis) or [])
        except Exception as exc:  # noqa: BLE001 -- reported when no fallback
            read_err = exc
    if not glosses:
        glosses = list(getattr(analysis, "glosses", None)
                       or getattr(analysis, "MeaningsOC", None) or [])
    if read_err is not None and not glosses:
        _log.warning(
            "plan_glosses: analysis %s glosses could not be read: %s: %s",
            analysis_guid, type(read_err).__name__, read_err)
        _report_texts_drop(dropped, DroppedItemRecord(
            owner_kind="WfiAnalysis",
            owner_guid=analysis_guid,
            owner_label="",
            field_name="Glosses",
            item_name="",
            item_guid="",
            reason=("analysis glosses could not be read from the source: "
                    f"{type(read_err).__name__}: {read_err}"),
        ), ctx)
        return []

    plans: List[GlossPlan] = []
    for gloss in glosses:
        evaluation = _gloss_human_evaluation(source, gloss, dropped, ctx)
        if evaluation is None:
            # FR-008: parser-only / un-evaluated gloss — excluded, no write.
            _log.debug("plan_glosses: skip non-human-evaluated gloss %s",
                       _guid_str(gloss))
            continue
        forms = {}
        if gl_ops is not None and hasattr(gl_ops, "GetForm"):
            forms = capture_per_ws(
                lambda o, h: gl_ops.GetForm(o, h), gloss, source, ws_map, tgt_ws_ids,
                owner_kind="WfiGloss", owner_guid=_guid_str(gloss),
                owner_label="", field_name="Form", dropped=dropped, ctx=ctx,
            )
        plans.append(GlossPlan(
            source_guid=_guid_str(gloss),
            forms=forms,
            verdict=_verdict_from_eval(evaluation),
        ))
    return plans


def _apply_glosses(plan, target, analysis_obj, ctx, dropped) -> None:
    """Move-mode — reproduce the human-evaluated glosses (FR-008) on the target
    analysis: create each gloss and write its WS-gated forms."""
    if not plan.glosses:
        return None
    gl_ops = getattr(target, "WfiGlosses", None)
    if gl_ops is None:
        for gplan in plan.glosses:
            _report_drop(
                dropped, ctx, "WfiGloss", gplan.source_guid, "Create",
                "gloss could not be created: target has no WfiGlosses "
                "operations surface")
        return None
    ws_map = dict(getattr(ctx, "_ws_map", None) or {})
    tgt_id2h = id_to_handle(target, dropped, ctx)
    for gplan in plan.glosses:
        # The live `WfiGlosses.Create(analysis, form, wsHandle=None)` requires the
        # gloss form up front (2026-07-15 live proof: calling Create(analysis)
        # alone raised TypeError for all 283 glosses, swallowed by `_safe` -> 0
        # glosses). Create with the first mappable (form, ws-handle), then SetForm
        # the remaining writing systems.
        first_form, first_h = _first_form_and_handle(gplan.forms, ws_map, tgt_id2h)
        if not first_form:
            drop = DroppedItemRecord(
                owner_kind="WfiGloss", owner_guid=gplan.source_guid or "?",
                owner_label="", field_name="Form", item_name="",
                item_guid="", reason="gloss form has no mappable writing system",
            )
            _categories_mod._append_dropped_once_or_exec_skip(
                dropped, drop, ctx, category=GrammarCategory.TEXTS)
            continue
        gloss = _texts._safe(
            lambda f=first_form, hh=first_h: gl_ops.Create(
                analysis_obj, f, hh, guid=gplan.source_guid or None))
        if gloss is None:
            drop = DroppedItemRecord(
                owner_kind="WfiGloss", owner_guid=gplan.source_guid or "?",
                owner_label="", field_name="Create", item_name="",
                item_guid="", reason="gloss create failed",
            )
            _categories_mod._append_dropped_once_or_exec_skip(
                dropped, drop, ctx, category=GrammarCategory.TEXTS)
            continue
        # Remaining writing systems (the first was set at Create; SetForm is
        # idempotent for that WS, so re-setting it is harmless).
        for src_id, text in (gplan.forms or {}).items():
            tgt_id = ws_map.get(src_id, src_id) if ws_map else src_id
            h = tgt_id2h.get(tgt_id)
            if text and (h is not None or not tgt_id2h):
                _apply_gloss_set_form(
                    gl_ops, gloss, text, h, gplan, tgt_id=tgt_id,
                    dropped=dropped, ctx=ctx)
    return None


def _apply_gloss_set_form(gl_ops, gloss, text, handle, gplan, *, tgt_id,
                          dropped, ctx=None):
    """Issue #896: gloss multistring SetForm must not vanish in `texts._safe`."""
    try:
        gl_ops.SetForm(gloss, text, handle)
    except Exception as exc:  # noqa: BLE001 -- LCM/COM failures are wide
        _log.warning(
            "apply_analyses: WfiGloss SetForm failed for %s ws %s: %s",
            gplan.source_guid, tgt_id, exc)
        drop = DroppedItemRecord(
            owner_kind="WfiGloss",
            owner_guid=gplan.source_guid or "?",
            owner_label="",
            field_name="Form",
            item_name=str(tgt_id),
            item_guid="",
            reason=f"gloss SetForm failed: {exc}",
        )
        _categories_mod._append_dropped_once_or_exec_skip(
            dropped, drop, ctx, category=GrammarCategory.TEXTS)


# ===========================================================================
# SC-005 idempotency — analysis structural identity
# ===========================================================================

def _frozen_form_texts(ws_dict) -> frozenset:
    """WS-agnostic form identity: the set of non-empty text values in a
    `{ws_id: text}` dict. Text is copied verbatim source→target, so comparing
    text values (not WS handles/ids) matches a plan's forms against the target's
    reproduced forms regardless of WS mapping."""
    return frozenset(t for t in (ws_dict or {}).values() if t)


def _effective_verdict(plan) -> str:
    """The verdict `_write_verdict` will actually stamp on the target — "A"
    (approve), "D" (deny), or "N" (needs-review / no verdict). Mirrors
    `_write_verdict` exactly so the plan's fingerprint matches what a prior run
    wrote (needs-review is round-trip stable: 026 never creates the referents a
    morph bundle needs, so re-planning yields the same downgrade)."""
    if plan.verdict == EvalVerdict.HUMAN_APPROVED and not plan.needs_review:
        return "A"
    if plan.verdict == EvalVerdict.HUMAN_DENIED:
        return "D"
    return "N"


_MISSING = object()


def _target_verdict(analysis, *, dropped=None, ctx=None, on_error=None) -> str:
    """The verdict already stamped on a target analysis — "A"/"D"/"N".

    A duck-typed / fake target carries `.approved` (True/False/None); a live
    `IWfiAnalysis` exposes it via `ApprovalStatusIcon` (1/2/0), the same accessor
    the source-side gate reads."""
    approved = getattr(analysis, "approved", _MISSING)
    if approved is not _MISSING:
        if approved is True:
            return "A"
        if approved is False:
            return "D"
        return "N"
    icon = None
    read_err = None
    if _is_dotnet_object(analysis):
        try:
            from SIL.LCModel import IWfiAnalysis  # noqa: PLC0415
            icon = IWfiAnalysis(analysis).ApprovalStatusIcon
        except Exception as exc:  # noqa: BLE001 -- reported below
            read_err = exc
            icon = None
    if icon is None:
        try:
            icon = getattr(analysis, "ApprovalStatusIcon", None)
        except Exception as exc:  # noqa: BLE001
            read_err = read_err or exc
            icon = None
    if icon == 1:
        return "A"
    if icon == 2:
        return "D"
    if read_err is not None:
        if on_error is not None:
            on_error(read_err)
        else:
            _report_texts_drop(dropped, DroppedItemRecord(
                owner_kind="WfiAnalysis",
                owner_guid=_guid_str(analysis) or "?",
                owner_label="",
                field_name="HumanEvaluation",
                item_name="",
                item_guid="",
                reason=("existing target analysis verdict could not be read "
                        "for the dedup check, so this analysis may be "
                        f"duplicated: {type(read_err).__name__}: {read_err}"),
            ), ctx)
    return "N"


def _plan_analysis_fingerprint(plan):
    """Structural fingerprint of an AnalysisPlan: (effective verdict, ordered
    morph-bundle form sets, gloss form sets). This is what distinguishes two
    analyses of the same wordform — their morpheme segmentation, chosen glosses,
    and human verdict — and is reproducible on the target, where the created
    analysis carries no source GUID (SC-005). The verdict is included so an
    approved and a disapproved analysis of the same (empty) form are NOT
    collapsed — that would silently lose the denied one (Principle I)."""
    mb_fp = tuple(_frozen_form_texts(mb.form) for mb in (plan.morph_bundles or ()))
    gl_fp = tuple(_frozen_form_texts(g.forms) for g in (plan.glosses or ()))
    return (_effective_verdict(plan), mb_fp, gl_fp)


def _obj_form_texts(obj, ops, handles, on_error) -> frozenset:
    """The set of non-empty per-WS forms of a target morph bundle / gloss, read
    through its ops `GetForm` across the target WS handles (mirrors how the plan
    forms were written)."""
    getter = getattr(ops, "GetForm", None) if ops is not None else None
    if getter is None:
        return frozenset()
    out = set()
    hs = handles or [None]
    for h in hs:
        text = _texts._safe(lambda hh=h: getter(obj, hh), on_error=on_error)
        if text:
            out.add(text)
    return frozenset(out)


def _target_analysis_fingerprint(analysis, wa_ops, mb_ops, gl_ops, handles,
                                 on_error=None, *, dropped=None, ctx=None):
    """The same structural fingerprint as `_plan_analysis_fingerprint`, read off
    an EXISTING target analysis (its reproduced morph bundles + glosses)."""
    owner_guid = _guid_str(analysis) or "?"

    def _report_part_read(exc, field_name):
        if on_error is not None:
            on_error(exc)
            return
        _report_texts_drop(dropped, DroppedItemRecord(
            owner_kind="WfiAnalysis",
            owner_guid=owner_guid,
            owner_label="",
            field_name=field_name,
            item_name="",
            item_guid="",
            reason=("existing target analysis could not be read for the "
                    "dedup check, so this analysis may be duplicated: "
                    f"{type(exc).__name__}: {exc}"),
        ), ctx)

    mbs = _texts._safe(
        lambda: list(wa_ops.GetMorphBundles(analysis) or []),
        on_error=lambda exc: _report_part_read(exc, "MorphBundlesOS")) or []
    mb_fp = tuple(
        _obj_form_texts(
            mb, mb_ops, handles,
            on_error=lambda exc: _report_part_read(exc, "Form"))
        for mb in mbs)
    gls = []
    if hasattr(wa_ops, "GetGlosses"):
        gls = _texts._safe(
            lambda: list(wa_ops.GetGlosses(analysis) or []),
            on_error=lambda exc: _report_part_read(exc, "Glosses")) or []
    gl_fp = tuple(
        _obj_form_texts(
            g, gl_ops, handles,
            on_error=lambda exc: _report_part_read(exc, "Form"))
        for g in gls)
    verdict = _target_verdict(
        analysis, dropped=dropped, ctx=ctx, on_error=on_error)
    return (verdict, mb_fp, gl_fp)


def _analysis_fp_index(ctx, cache, wordform, wa_ops, mb_ops, gl_ops, handles,
                       on_error=None, dropped=None) -> dict:
    """Return (seeding + caching once per wordform) the `fingerprint → analysis`
    index of the analyses ALREADY on this target wordform.

    Seeded from `WfiAnalyses.GetAll(wordform)` so a prior run's analyses are
    recognised (cross-run idempotency); analyses created later this run are
    added by the caller. A fresh wordform seeds empty → nothing is skipped."""
    key = _guid_str(wordform) or str(id(wordform))
    idx = cache.get(key)
    if idx is not None:
        return idx
    idx = {}
    existing = []
    if wa_ops is not None and hasattr(wa_ops, "GetAll"):
        _read_err: list = []
        existing = _texts._safe(lambda: list(wa_ops.GetAll(wordform) or []),
                                on_error=_read_err.append) or []
        if _read_err and not existing:
            existing = list(getattr(wordform, "analyses", None) or [])
        if _read_err and not existing:
            exc = _read_err[0]
            _report_texts_drop(dropped, DroppedItemRecord(
                owner_kind="WfiWordform",
                owner_guid=_guid_str(wordform) or "?", owner_label="",
                field_name="AnalysesOS", item_name="", item_guid="",
                reason=("existing target analyses (AnalysesOS) could not "
                        "be read for the dedup check, so analyses may be "
                        f"duplicated: {type(exc).__name__}: {exc}")), ctx)
    for a in existing:
        fp = _target_analysis_fingerprint(
            a, wa_ops, mb_ops, gl_ops, handles, on_error,
            dropped=dropped, ctx=ctx)
        idx.setdefault(fp, a)
    cache[key] = idx
    return idx


def _resolve_by_guid(target, guid_str, expect_class="WfiAnalysis",
                     *, dropped=None, ctx=None):
    """Return the target object carrying `guid_str`, or None (feature 033).

    `expect_class` is a REQUIRED safety check, not a nicety: GUIDs are unique
    across the whole project, so a lookup that ignores type will happily return
    an object of the wrong class if some other creation path mis-assigned the
    identity. That exact mistake (an analysis GUID stamped onto a wordform)
    caused this lookup to report "analysis already present" and silently skip
    256 of 279 analyses. A class mismatch now returns None.

    Analyses now transfer under their SOURCE GUID, so a target object holding
    that GUID is exactly this analysis -- the durable identity key that
    structural fingerprinting was standing in for while GUIDs were being
    regenerated. Tolerates both the live LCM shape (object repository) and the
    duck-typed offline fakes (`get_object_by_guid`), and never raises: an
    unresolvable GUID simply falls through to the fingerprint path.
    """
    if not guid_str or target is None:
        return None
    def _typed(obj):
        if obj is None or not expect_class:
            return obj
        try:
            actual = getattr(obj, "ClassName", None)
        except Exception as exc:  # noqa: BLE001 -- unreadable != duck fake
            _log.warning(
                "_resolve_by_guid: could not read ClassName for %s (%s: %s); "
                "treating as non-match",
                guid_str, type(exc).__name__, exc)
            return None
        if not isinstance(actual, str) or not actual:
            if _is_dotnet_object(obj):
                try:
                    from SIL.LCModel import ICmObject  # noqa: PLC0415
                    actual = ICmObject(obj).ClassName
                except Exception:  # noqa: BLE001 -- refusal below
                    actual = None
                if isinstance(actual, str) and actual:
                    return obj if actual == expect_class else None
                _log.warning(
                    "_resolve_by_guid: live object has no string ClassName "
                    "(%r) for %s; treating as non-match",
                    actual, guid_str)
                return None
            return obj  # offline duck fake without ClassName
        return obj if actual == expect_class else None

    getter = getattr(target, "get_object_by_guid", None)
    if getter is not None:
        try:
            return _typed(getter(guid_str))
        except Exception as exc:  # noqa: BLE001 -- failure != absent
            _report_drop(
                dropped, ctx, expect_class or "CmObject", guid_str, "Guid",
                "existing target object could not be read for the dedup "
                "check, so it may be duplicated: "
                f"{type(exc).__name__}: {exc}")
            return None
    try:
        from SIL.LCModel import ICmObjectRepository
        from System import Guid as _DotNetGuid
    except ImportError:
        return None
    try:
        repo = target.Cache.ServiceLocator.GetService(ICmObjectRepository)
        parsed = _DotNetGuid.Parse(guid_str)
        if not repo.IsValidObjectId(parsed):
            return None
        return _typed(repo.GetObject(parsed))
    except Exception as exc:  # noqa: BLE001 -- failure != absent (IsValidObjectId)
        _report_drop(
            dropped, ctx, expect_class or "CmObject", guid_str, "Guid",
            "existing target object could not be read for the dedup "
            "check, so it may be duplicated: "
            f"{type(exc).__name__}: {exc}")
        return None


def _log_analysis_fp_fallback(fallback_hits, guid_hits, total) -> int:
    """Record that N analyses were matched STRUCTURALLY, not by source GUID (033).

    Why this is worth a WARNING rather than the `_log.debug` it used to be.
    `_resolve_by_guid` returning None has two causes that are indistinguishable
    at the call site:

      * a LEGACY target, populated before GUID preservation, whose analyses
        carry no source identity -- expected, and the reason the structural
        fingerprint path still exists;
      * GUID preservation itself having BROKEN -- e.g. an upstream signature
        change makes `guid=` silently ignored rather than raising.

    In the second case the fingerprint path absorbs the regression and the run
    still reports success. That is the exact failure shape 033's LESSON section
    describes (the wordform/analysis GUID confusion produced 23 analyses instead
    of 143, invisible because a dedup path swallowed it), and the same shape as
    the flexicon `undoable` default flip -- a silent upstream change absorbed by
    a permissive wrapper. The fallback is not wrong to exist; it was wrong to be
    QUIET.

    Deliberately NOT a `DroppedItemRecord`: nothing is dropped -- the analysis is
    correctly deduped, just by shape instead of identity. Filing these as drops
    would corrupt the drop metric the fidelity census and the full-copy stress
    driver read.

    One aggregated WARNING per `apply_analyses` call, and SILENT when there were
    no fallback hits, so a healthy modern target never sees it -- the same
    cry-wolf discipline as `texts._log_segment_guid_loss`. Returns the number of
    fallback hits (0 = nothing logged), which is also the metric that makes
    retiring this path a measurable decision instead of a judgement call: when
    it reads 0 across every supported target, the path is provably dead code.
    """
    if not fallback_hits:
        return 0
    _log.warning(
        "wordforms: %d of %d analyses were matched by STRUCTURAL fingerprint, "
        "not by source GUID (%d matched by GUID). On a target populated since "
        "GUID preservation landed this should read 0, so a non-zero count means "
        "EITHER the target is legacy (expected -- its analyses carry no source "
        "identity) OR GUID preservation has regressed and this fallback is "
        "silently absorbing it. Check a fresh restored target: if the count is "
        "still non-zero there, it is a regression, not legacy data. "
        "See specs/033-guid-preservation/TODO.md (structural-dedup workaround).",
        fallback_hits, total, guid_hits)
    return fallback_hits


def apply_analyses(plans, source, target, ctx, tag, resolver_cache, dropped) -> None:
    """Move-mode — realize the AnalysisPlans on the target's wordforms.

    Find-or-create the target wordform by form+WS (R7); set spelling status
    (FR-013, non-destructive); `WfiAnalyses.Create`; apply the category decision;
    wire morph bundles + copy human-evaluated glosses (delegated); write the verdict —
      HUMAN_APPROVED and not needs_review → ApproveAnalysis (owned by the run's
        provisioned agent);
      HUMAN_DENIED → RejectAnalysis (incl. the deny-with-unresolvable case);
      NEEDS_REVIEW → write NO human evaluation (natural no-verdict state, R2).
    Records the source→target analysis/wordform map on ctx for alignment (R7).
    Residue-tags the wordform/analysis (Carrier B, R8).

    Idempotent (SC-005). A wordform is deduped by form+WS (`Find`); an analysis
    is deduped so a re-Move is a no-op:
      - within a run, an analysis referenced from several segments is created
        once (fast-path on its source GUID via `_wf_analysis_map`);
      - across runs, GUID FIRST (033): analyses now transfer under their SOURCE
        GUID, so a target object holding that GUID *is* this analysis — the
        exact, durable key. Only when that lookup finds nothing does the
        STRUCTURAL fingerprint (morph-bundle forms + gloss forms) decide, which
        covers LEGACY targets populated before GUID preservation, whose
        analyses carry no source identity. Fallback hits are counted and
        reported in aggregate by `_log_analysis_fp_fallback` so that path
        cannot quietly absorb a GUID-preservation regression.

      Either way, skipping cascades to the analysis's morph bundles + glosses +
      verdict + residue.
    """
    if not plans:
        return None

    wf_ops = getattr(target, "Wordforms", None)
    wa_ops = getattr(target, "WfiAnalyses", None)
    mb_ops = getattr(target, "WfiMorphBundles", None)
    gl_ops = getattr(target, "WfiGlosses", None)
    ws_map = dict(getattr(ctx, "_ws_map", None) or {})
    tgt_id2h = id_to_handle(target, dropped, ctx)
    tgt_handles = list(tgt_id2h.values())
    default_analysis_handle = _default_analysis_handle(target, dropped, ctx)
    agent = getattr(ctx, "_wf_agent", None)

    analysis_map = _map_on_ctx(ctx, "_wf_analysis_map")
    wordform_map = _map_on_ctx(ctx, "_wf_wordform_map")
    fp_index_cache = _map_on_ctx(ctx, "_wf_analysis_fp_index")

    # 033: how each cross-run match was made. Counted so the structural
    # fallback cannot absorb a GUID-preservation regression in silence --
    # see `_log_analysis_fp_fallback`.
    guid_hits = 0
    fp_fallback_hits = 0
    considered = 0

    for plan in plans:
        # SC-005 fast-path: this exact source analysis was already reproduced
        # earlier in THIS run (referenced from another segment) — no-op.
        if plan.source_guid and plan.source_guid in analysis_map:
            continue

        wordform = _find_or_create_wordform(
            plan, wf_ops, ws_map, tgt_id2h, dropped, ctx=ctx)
        if wordform is None:
            continue
        wordform_map[plan.source_guid] = wordform  # keyed by SOURCE analysis guid's wordform
        # Spelling status (FR-013), non-destructive.
        _apply_spelling(plan, wf_ops, wordform, dropped=dropped, ctx=ctx)

        if wa_ops is None:
            _report_drop(
                dropped, ctx, "WfiAnalysis", plan.source_guid, "Create",
                "analysis could not be created: target has no "
                "WfiAnalyses operations surface")
            continue

        # SC-005 cross-run dedup, GUID FIRST (033). Analyses now transfer under
        # their SOURCE GUID, so a target object holding that GUID *is* this
        # analysis -- the durable, exact key. The structural fingerprint below
        # stays as a fallback for LEGACY targets whose analyses were created
        # before GUID preservation and therefore carry no source identity.
        considered += 1
        existing = _resolve_by_guid(target, plan.source_guid, dropped=dropped, ctx=ctx)
        if existing is not None:
            guid_hits += 1
            analysis_map[plan.source_guid] = existing
            _log.debug("apply_analyses: skip analysis already present by GUID %s",
                       plan.source_guid)
            continue

        fp = _plan_analysis_fingerprint(plan)
        def _dedup_read_failed(exc, _plan=plan):
            _report_texts_drop(dropped, DroppedItemRecord(
                owner_kind="WfiAnalysis",
                owner_guid=_plan.source_guid or "?", owner_label="",
                field_name="Analyses", item_name="", item_guid="",
                reason=("existing target analyses could not be read for "
                        "the dedup check, so this analysis may be "
                        f"duplicated: {type(exc).__name__}: {exc}")), ctx)
        fp_index = _analysis_fp_index(ctx, fp_index_cache, wordform, wa_ops,
                                      mb_ops, gl_ops, tgt_handles,
                                      on_error=_dedup_read_failed,
                                      dropped=dropped)
        existing = fp_index.get(fp)
        if existing is not None:
            # Matched by SHAPE, not identity. Counted and warned about in
            # aggregate below: on a modern target this should never fire, so a
            # non-zero tally is either legacy data or a silent regression.
            fp_fallback_hits += 1
            analysis_map[plan.source_guid] = existing
            _log.debug("apply_analyses: skip duplicate analysis (idempotent) %s",
                       plan.source_guid)
            continue

        analysis_obj = _texts._safe(
            lambda: wa_ops.Create(wordform, guid=plan.source_guid or None))
        if analysis_obj is None:
            drop = DroppedItemRecord(
                owner_kind="WfiAnalysis", owner_guid=plan.source_guid or "?",
                owner_label="", field_name="Create", item_name="",
                item_guid="", reason="analysis create failed",
            )
            _categories_mod._append_dropped_once_or_exec_skip(
                dropped, drop, ctx, category=GrammarCategory.TEXTS)
            continue
        analysis_map[plan.source_guid] = analysis_obj
        fp_index[fp] = analysis_obj  # register so a later duplicate is skipped

        # Category (resolve-or-report). Only wire on a resolved (LINK/CREATE/
        # UPDATE→has target_item) decision; REPORT_DROPPED leaves it unset.
        _apply_category(plan, target, analysis_obj, wa_ops, resolver_cache, tag, ws_map, dropped,
                        source=source, ctx=ctx)

        # Morph bundles (identity wiring).
        apply_morph_bundles(analysis_obj, plan.morph_bundles, target, ctx, dropped)

        # Word-level glosses (human-evaluated only, US4/FR-008).
        _apply_glosses(plan, target, analysis_obj, ctx, dropped)

        # Verdict write (the crux).
        _write_verdict(plan, wa_ops, analysis_obj, agent, dropped=dropped, ctx=ctx)

        # Issue #889: residue WRITE_FAILED reaches dropped/exec_skips,
        # not `_safe`'s debug log.
        _texts._apply_residue_or_report(
            wordform, default_analysis_handle, tag, "WfiWordform",
            dropped=dropped, ctx=ctx,
            owner_guid=getattr(wordform, "guid", None) or plan.source_guid or "?",
            owner_label="")
        _texts._apply_residue_or_report(
            analysis_obj, default_analysis_handle, tag, "WfiAnalysis",
            dropped=dropped, ctx=ctx,
            owner_guid=plan.source_guid or "?", owner_label="")

    _log_analysis_fp_fallback(fp_fallback_hits, guid_hits, considered)
    return None


def _write_verdict(plan, wa_ops, analysis_obj, agent, *, dropped, ctx=None):
    """Apply the human verdict, honoring the needs-review no-verdict path (R2)."""
    if plan.verdict == EvalVerdict.HUMAN_APPROVED and not plan.needs_review:
        _apply_verdict_write(
            lambda: wa_ops.ApproveAnalysis(analysis_obj),
            "ApproveAnalysis", plan, dropped=dropped, ctx=ctx)
    elif plan.verdict == EvalVerdict.HUMAN_DENIED:
        _apply_verdict_write(
            lambda: wa_ops.RejectAnalysis(analysis_obj),
            "RejectAnalysis", plan, dropped=dropped, ctx=ctx)
    else:
        # NEEDS_REVIEW: create + write NO human evaluation (natural no-verdict
        # state). No ApproveAnalysis/RejectAnalysis, no in-FLEx marker, no
        # proxy-deny — the report entries convey needs-review (R2/FR-014).
        _log.debug("apply_analyses: analysis %s left needs-review (no verdict)",
                   plan.source_guid)


def _apply_verdict_write(thunk, action_name, plan, *, dropped, ctx=None):
    """Issue #892: verdict flexicon writes must not vanish in `texts._safe`."""
    try:
        thunk()
    except Exception as exc:  # noqa: BLE001 -- LCM/COM failures are wide
        _log.warning(
            "apply_analyses: %s failed for analysis %s: %s",
            action_name, plan.source_guid, exc)
        drop = DroppedItemRecord(
            owner_kind="WfiAnalysis",
            owner_guid=plan.source_guid or "?",
            owner_label="",
            field_name="EvaluationsRC",
            item_name=action_name,
            item_guid="",
            reason=f"{action_name} failed: {exc}",
        )
        _categories_mod._append_dropped_once_or_exec_skip(
            dropped, drop, ctx, category=GrammarCategory.TEXTS)


def _report_category_drop(dropped, record, ctx=None) -> None:
    """CategoryRA Move losses: FR-010 list or ``context._exec_skips`` (#480)."""
    _categories_mod._append_dropped_once_or_exec_skip(
        dropped, record, ctx, category=GrammarCategory.TEXTS)


def _apply_category(plan, target, analysis_obj, wa_ops, resolver_cache, tag, ws_map, dropped,
                    source=None, *, ctx=None):
    decision = plan.category_decision
    if decision is None or decision.action == ReferenceAction.REPORT_DROPPED:
        return  # already reported; leave category unset (FR-011)
    # Issue #287: apply Preview's planned record when the run context
    # carries one -- planned LINK (POS created this run) rebinds by GUID,
    # absent target is a stale-plan REPORT_DROPPED, never re-decided into
    # a CREATE or a fresh verdict. No record (hand-built plan) keeps the
    # stored-decision path below, including the #146/#166 rebind.
    _src_item = getattr(decision, "source_item", None)
    if _references.planned_record_for(
            ctx, plan.source_guid or "?", "CategoryRA", _src_item) is not None:
        try:
            decision = _references.decide_or_planned(
                _src_item, target, _pos_spec(), resolver_cache,
                source=source, owner_guid=plan.source_guid or "?",
                owner_label="", dropped=dropped, context=ctx)
        except Exception as exc:  # noqa: BLE001 -- reported; category unset
            _log.warning(
                "apply_analyses: planned category apply failed for "
                "analysis %s: %s: %s", plan.source_guid,
                type(exc).__name__, exc)
            _report_category_drop(dropped, DroppedItemRecord(
                owner_kind="WfiAnalysis",
                owner_guid=plan.source_guid or "?",
                owner_label="",
                field_name="CategoryRA",
                item_name=(_references._item_label(_src_item)
                           if _src_item is not None else ""),
                item_guid=_guid_str(_src_item) if _src_item is not None else "",
                reason="planned category decision could not be applied "
                       "(category left unset)",
            ), ctx)
            return
        if decision is None or decision.action == ReferenceAction.REPORT_DROPPED:
            return  # stale-plan drop already emitted by reconstruction
    target_item = getattr(decision, "target_item", None)
    if target_item is None and decision.action == ReferenceAction.CREATE:
        # Should not happen (resolve_or_report suppresses CREATE); defensive
        # -- but never silent: the category is left unset.
        src = getattr(decision, "source_item", None)
        _report_category_drop(dropped, DroppedItemRecord(
            owner_kind="WfiAnalysis",
            owner_guid=plan.source_guid or "?",
            owner_label="",
            field_name="CategoryRA",
            item_name=_references._item_label(src) if src is not None else "",
            item_guid=_guid_str(src) if src is not None else "",
            reason="category CREATE decision had no target item "
                   "(category left unset)",
        ), ctx)
        return
    if (target_item is None and decision.action == ReferenceAction.LINK
            and getattr(decision, "planned", False)):
        # Issue #166: the POS this run creates now exists; re-decide against
        # Move's own cache (as texts does for genres/tags). A failed rebind
        # falls through to the loud drop below.
        try:
            rebound = _references.rebind_planned_link(
                decision, target, _pos_spec(), resolver_cache, source)
            if rebound is not None and getattr(rebound, "target_item", None) is not None:
                decision = rebound
        except Exception as exc:  # noqa: BLE001 -- reported below
            _log.warning("apply_analyses: category rebind failed: %s: %s",
                         type(exc).__name__, exc)
        target_item = getattr(decision, "target_item", None)
    if target_item is None and decision.action == ReferenceAction.LINK:
        # Issue #146: a planned/placeholder LINK has nothing to set. Loud, never
        # silent: warn and report the category as dropped.
        src = getattr(decision, "source_item", None)
        _log.warning(
            "apply_analyses: category LINK has no target_item for analysis %s "
            "(planned=%s) -- category left unset",
            plan.source_guid, getattr(decision, "planned", False))
        _report_category_drop(dropped, DroppedItemRecord(
            owner_kind="WfiAnalysis",
            owner_guid=plan.source_guid or "?",
            owner_label="",
            field_name="CategoryRA",
            item_name=_references._item_label(src) if src is not None else "",
            item_guid=_guid_str(src) if src is not None else "",
            reason="category LINK had no target item (unresolved planned link)",
        ), ctx)
        return
    if target_item is None:
        # Remaining actions (e.g. UPDATE) with nothing to set: loud, like
        # the LINK arm above -- never a silent unset category.
        src = getattr(decision, "source_item", None)
        _report_category_drop(dropped, DroppedItemRecord(
            owner_kind="WfiAnalysis",
            owner_guid=plan.source_guid or "?",
            owner_label="",
            field_name="CategoryRA",
            item_name=_references._item_label(src) if src is not None else "",
            item_guid=_guid_str(src) if src is not None else "",
            reason="category decision had no target item "
                   "(category left unset)",
        ), ctx)
        return
    # Issue #168: the resolver hands back a `PartsOfSpeechOA.PossibilitiesOS`
    # element, statically typed `ICmPossibility`. flexicon's SetCategory guards
    # with `isinstance(category, IPartOfSpeech)` -- False for that proxy -- so
    # the uncast call raised FP_ParameterError, `_texts._safe` swallowed it and
    # every legitimate LINK left CategoryRA None, unreported. Cast first; if
    # the set still fails, report it at Move time instead of swallowing it.
    if decision.action == ReferenceAction.UPDATE:
        # Issue #191: Preview plans an UPDATE (the target POS diverges from the
        # source's Name/Abbreviation/Description), so Move must apply it, not
        # just link. `apply_reference`'s UPDATE arm is the same non-destructive
        # merge every other reference site uses; `owner_obj=None` because the
        # link itself is made below through the typed `SetCategory`. A failed
        # merge is reported, and the link is still made (the POS exists).
        try:
            _references.apply_reference(
                decision, target, None, _pos_spec(), resolver_cache, tag,
                ws_map=ws_map or None, source=source, dropped=dropped,
                owner_guid=plan.source_guid or "?", owner_label="")
        except Exception as exc:  # noqa: BLE001 -- reported, never swallowed
            src = getattr(decision, "source_item", None)
            _log.warning(
                "apply_analyses: category UPDATE failed for analysis %s "
                "(%s: %s) -- linking without the update",
                plan.source_guid, type(exc).__name__, exc)
            _report_category_drop(dropped, DroppedItemRecord(
                owner_kind="WfiAnalysis",
                owner_guid=plan.source_guid or "?",
                owner_label="",
                field_name="CategoryRA",
                item_name=_references._item_label(src) if src is not None else "",
                item_guid=(_guid_str(src) if src is not None else "")
                or _guid_str(target_item) or "",
                reason=CATEGORY_UPDATE_FAILED_REASON,
            ), ctx)
    category = _as_part_of_speech(target_item)
    try:
        wa_ops.SetCategory(analysis_obj, category)
    except Exception as exc:  # noqa: BLE001 -- reported, never swallowed
        src = getattr(decision, "source_item", None)
        _log.warning(
            "apply_analyses: SetCategory failed for analysis %s (%s: %s) -- "
            "category left unset", plan.source_guid, type(exc).__name__, exc)
        _report_category_drop(dropped, DroppedItemRecord(
            owner_kind="WfiAnalysis",
            owner_guid=plan.source_guid or "?",
            owner_label="",
            field_name="CategoryRA",
            item_name=_references._item_label(src) if src is not None else "",
            item_guid=(_guid_str(src) if src is not None else "")
            or _guid_str(target_item) or "",
            reason=CATEGORY_SET_FAILED_REASON,
        ), ctx)


# Issue #168: fixed reason for a Move-time CategoryRA set failure (the
# exception text goes to the log, so the record's identity stays stable).
CATEGORY_SET_FAILED_REASON = "category set failed in target"
# Issue #191: a CategoryRA UPDATE decision whose field merge raised.
CATEGORY_UPDATE_FAILED_REASON = "category update failed in target"


def _as_part_of_speech(item):
    """Unwrap a flexicon wrapper and cast to `IPartOfSpeech` (issue #168).

    Live, a POS pulled from `PossibilitiesOS` is an `ICmPossibility` proxy that
    flexicon's `SetCategory` type guard rejects; `IPartOfSpeech(raw)` gives the
    view it accepts (confirmed via FLExTools MCP). Host-free -- or when the
    cast does not apply (an offline fake) -- the unwrapped object passes
    through unchanged, so the caller's own failure handling still sees it."""
    raw = _unwrap(item)
    try:
        from SIL.LCModel import IPartOfSpeech  # lazy -- absent offline
        return IPartOfSpeech(raw)
    except Exception:  # noqa: BLE001 -- no host, or not castable
        return raw


def _apply_spelling(plan, wf_ops, wordform, *, dropped, ctx=None):
    if plan.spelling_status is None:
        return  # nothing planned -- not a loss
    setter = getattr(wf_ops, "SetSpellingStatus", None)
    if setter is None:
        wf_owner = getattr(plan, "wordform_guid", "") or plan.source_guid or "?"
        _report_drop(
            dropped, ctx, "WfiWordform", wf_owner, "SpellingStatus",
            "spelling status could not be written: target has no "
            "Wordforms.SetSpellingStatus operations surface",
            item_name=str(plan.spelling_status))
        return
    try:
        setter(wordform, plan.spelling_status)
    except Exception as exc:  # noqa: BLE001 -- LCM/COM failures are wide
        wf_owner = getattr(plan, "wordform_guid", "") or plan.source_guid or "?"
        _log.warning(
            "apply_analyses: SetSpellingStatus failed for wordform %s: %s",
            wf_owner, exc)
        drop = DroppedItemRecord(
            owner_kind="WfiWordform",
            owner_guid=wf_owner,
            owner_label="",
            field_name="SpellingStatus",
            item_name=str(plan.spelling_status),
            item_guid="",
            reason=f"SetSpellingStatus failed: {exc}",
        )
        _categories_mod._append_dropped_once_or_exec_skip(
            dropped, drop, ctx, category=GrammarCategory.TEXTS)


def _find_or_create_wordform(plan, wf_ops, ws_map, tgt_id2h, dropped, *, ctx=None):
    """Find-or-create the target wordform by form+WS (global identity, R7)."""
    if wf_ops is None:
        _report_drop(
            dropped, ctx, "WfiWordform",
            getattr(plan, "wordform_guid", "") or plan.source_guid,
            "Create",
            "wordform could not be created: target has no Wordforms "
            "operations surface",
            item_name=_first_text(plan.wordform_form),
            item_guid=getattr(plan, "wordform_guid", "") or "")
        return None
    form, handle = _first_form_and_handle(plan.wordform_form, ws_map, tgt_id2h)
    wf_owner = getattr(plan, "wordform_guid", "") or plan.source_guid or "?"
    if not form:
        drop = DroppedItemRecord(
            owner_kind="WfiWordform", owner_guid=wf_owner,
            owner_label="", field_name="Form", item_name="",
            item_guid="", reason="wordform form has no mappable writing system",
        )
        _categories_mod._append_dropped_once_or_exec_skip(
            dropped, drop, ctx, category=GrammarCategory.TEXTS)
        return None
    find_err: list = []
    found = _texts._safe(lambda: wf_ops.Find(form, handle),
                         on_error=find_err.append)
    if find_err:
        exc = find_err[0]
        _report_drop(
            dropped, ctx, "WfiWordform", wf_owner, "Find",
            "existing target wordform could not be read for the dedup "
            "check, so it may be duplicated: "
            f"{type(exc).__name__}: {exc}", item_name=form or "")
    if found is not None:
        return found
    # GUID-preserved (033). Find-by-form still runs first: a wordform IS its
    # surface form, so an existing target wordform is the same wordform even
    # under a different GUID, and reusing it is correct.
    # NOTE: the WORDFORM's own guid, never plan.source_guid (the ANALYSIS's).
    created = _texts._safe(
        lambda: wf_ops.Create(
            form, handle, guid=getattr(plan, "wordform_guid", "") or None))
    if created is None:
        drop = DroppedItemRecord(
            owner_kind="WfiWordform", owner_guid=wf_owner,
            owner_label="", field_name="Create", item_name=form or "",
            item_guid=getattr(plan, "wordform_guid", "") or "",
            reason="wordform create failed",
        )
        _categories_mod._append_dropped_once_or_exec_skip(
            dropped, drop, ctx, category=GrammarCategory.TEXTS)
    return created


def _first_form_and_handle(ws_dict, ws_map, tgt_id2h):
    for src_id, text in (ws_dict or {}).items():
        if not text:
            continue
        tgt_id = ws_map.get(src_id, src_id) if ws_map else src_id
        handle = tgt_id2h.get(tgt_id)
        if handle is not None or not tgt_id2h:
            return text, handle
    return None, None


def _default_analysis_handle(project, dropped=None, ctx=None):
    getter = getattr(project, "GetDefaultAnalysisWSHandle", None)
    if getter is None:
        return None  # absent surface: silent, as id_to_handle
    try:
        return getter()
    except Exception as exc:  # noqa: BLE001 -- residue tagging lost; report
        _report_drop(
            dropped, ctx, "LangProject", "?", "DefaultAnalysisWS",
            "default analysis writing system could not be read, so "
            "residue tagging may be skipped: "
            f"{type(exc).__name__}: {exc}")
        return None


# ===========================================================================
# T023/T028 — morph-bundle identity wiring
# ===========================================================================

_BUNDLE_REF_GETTERS = (
    # (IdentityRef field_name, ops getter method name)
    ("MorphRA", "GetMorph"),
    ("MsaRA", "GetMSA"),
    ("SenseRA", "GetSense"),
    ("InflTypeRA", "GetInflType"),
)

_BUNDLE_REF_READ_FAILED = object()
_TARGET_GUID_READ_FAILED = object()


def _bundle_referent(source_ops, bundle, field_name, getter_name, *,
                     dropped=None, ctx=None, bundle_guid="?", context_label="",
                     form=None):
    """Read a bundle's referent object (ops getter, else raw RA attribute)."""
    if source_ops is not None:
        fn = getattr(source_ops, getter_name, None)
        if fn is not None:
            read_err: list = []
            val = _texts._safe(lambda: fn(bundle), on_error=read_err.append)
            if read_err:
                exc = read_err[0]
                _report_texts_drop(dropped, DroppedItemRecord(
                    owner_kind="WfiMorphBundle",
                    owner_guid=bundle_guid or "?",
                    owner_label=context_label,
                    field_name=field_name,
                    item_name=_first_text(form or {}),
                    item_guid="",
                    reason=("bundle referent could not be read from the source: "
                            f"{type(exc).__name__}: {exc}"),
                ), ctx)
                return _BUNDLE_REF_READ_FAILED
            if val is not None:
                return val
    return getattr(bundle, field_name, None)


def plan_morph_bundles(analysis, target, ctx, dropped, context_label="") -> List:
    """Pure/decision pass → list of `models.MorphBundlePlan`.

    For each bundle capture the WS-gated form and build up to four IdentityRefs
    (MorphRA / MsaRA / SenseRA / InflTypeRA) via the per-run target GUID index
    (R4). Every UNRESOLVED ref emits one DroppedItemRecord (owner_kind
    WfiMorphBundle, field = ref name, reason "referent not copied to target")
    with locate-and-finish context (FR-016): `context_label` carries the owning
    wordform form and `item_name` the morpheme form."""
    source = getattr(ctx, "source_handle", None)
    mb_ops = getattr(source, "WfiMorphBundles", None) if source is not None else None
    ws_map = dict(getattr(ctx, "_ws_map", None) or {})
    tgt_ws_ids = target_ws_ids(target, dropped, ctx)

    analysis_guid = _guid_str(analysis) or "?"
    bundles: list = []
    read_err = None
    if mb_ops is not None and hasattr(mb_ops, "GetAll"):
        try:
            bundles = list(mb_ops.GetAll(analysis) or [])
        except Exception as exc:  # noqa: BLE001 -- reported when no fallback
            read_err = exc
    if not bundles:
        bundles = list(getattr(analysis, "morph_bundles", None)
                       or getattr(analysis, "MorphBundlesOS", None) or [])
    if read_err is not None and not bundles:
        _log.warning(
            "plan_morph_bundles: analysis %s morph bundles could not be read: %s: %s",
            analysis_guid, type(read_err).__name__, read_err)
        _report_texts_drop(dropped, DroppedItemRecord(
            owner_kind="WfiAnalysis",
            owner_guid=analysis_guid,
            owner_label=context_label,
            field_name="MorphBundlesOS",
            item_name="",
            item_guid="",
            reason=("analysis morph bundles could not be read from the source: "
                    f"{type(read_err).__name__}: {read_err}"),
        ), ctx)
        return []

    plans: List[MorphBundlePlan] = []
    for bundle in bundles:
        bundle_guid = _guid_str(bundle)
        form = {}
        if mb_ops is not None and hasattr(mb_ops, "GetForm"):
            form = capture_per_ws(
                lambda o, h: mb_ops.GetForm(o, h), bundle, source, ws_map, tgt_ws_ids,
                owner_kind="WfiMorphBundle", owner_guid=bundle_guid,
                owner_label="", field_name="Form", dropped=dropped, ctx=ctx,
            )
        refs = {}
        for field_name, getter_name in _BUNDLE_REF_GETTERS:
            referent = _bundle_referent(
                mb_ops, bundle, field_name, getter_name,
                dropped=dropped, ctx=ctx, bundle_guid=bundle_guid,
                context_label=context_label, form=form)
            if referent is _BUNDLE_REF_READ_FAILED:
                refs[field_name] = None
                continue
            ref = _resolve_ref(ctx, target, field_name, referent, dropped=dropped)
            refs[field_name] = ref
            if (ref is not None and not ref.resolved
                    and not ref.target_lookup_read_failed):
                # FR-016: unresolved referent — unlinked + reported, with the
                # wordform (owner_label) + morpheme form (item_name) so the gap
                # can be located and finished manually.
                _report_texts_drop(dropped, DroppedItemRecord(
                    owner_kind="WfiMorphBundle", owner_guid=bundle_guid or "?",
                    owner_label=context_label, field_name=field_name,
                    item_name=_first_text(form), item_guid=ref.source_guid,
                    reason="referent not copied to target",
                ), ctx)
        plans.append(MorphBundlePlan(
            source_guid=bundle_guid,
            form=form,
            morph_ref=refs.get("MorphRA"),
            msa_ref=refs.get("MsaRA"),
            sense_ref=refs.get("SenseRA"),
            infl_type_ref=refs.get("InflTypeRA"),
        ))
    return plans


def apply_morph_bundles(analysis_obj, plans, target, ctx, dropped) -> None:
    """Move-mode — create bundles in source order, always SetForm, wire each
    resolved IdentityRef; leave unresolved refs unset (already reported)."""
    if not plans:
        return None
    mb_ops = getattr(target, "WfiMorphBundles", None)
    if mb_ops is None:
        for plan in plans:
            _report_drop(
                dropped, ctx, "WfiMorphBundle", plan.source_guid, "Create",
                "morph bundle could not be created: target has no "
                "WfiMorphBundles operations surface",
                item_name=_first_text(plan.form))
        return None
    ws_map = dict(getattr(ctx, "_ws_map", None) or {})
    tgt_id2h = id_to_handle(target, dropped, ctx)

    for plan in plans:
        bundle = _texts._safe(
            lambda p=plan: mb_ops.Create(analysis_obj, guid=p.source_guid or None))
        if bundle is None:
            drop = DroppedItemRecord(
                owner_kind="WfiMorphBundle", owner_guid=plan.source_guid or "?",
                owner_label="", field_name="Create", item_name="",
                item_guid="", reason="morph-bundle create failed",
            )
            _categories_mod._append_dropped_once_or_exec_skip(
                dropped, drop, ctx, category=GrammarCategory.TEXTS)
            continue
        # Always write the form (legible bundle even when refs are unlinked).
        for src_id, text in (plan.form or {}).items():
            tgt_id = ws_map.get(src_id, src_id) if ws_map else src_id
            h = tgt_id2h.get(tgt_id)
            if text and (h is not None or not tgt_id2h):
                _apply_morph_bundle_set_form(
                    mb_ops, bundle, text, h, plan, tgt_id=tgt_id,
                    dropped=dropped, ctx=ctx)
        # Wire each RESOLVED reference; unresolved stay unset (reported at plan).
        # Issue #168 sweep: MorphRA is the bundle's ALLOMORPH (IMoForm) and is
        # wired by `SetMorph`. It used to go through `SetMorphType`, which
        # flexicon retired (it always raises), so no bundle ever got its
        # allomorph link and `_safe` hid that.
        _wire_ref(mb_ops, "SetSense", bundle, plan.sense_ref, plan, dropped, ctx)
        _wire_ref(mb_ops, "SetMSA", bundle, plan.msa_ref, plan, dropped, ctx)
        _wire_ref(mb_ops, "SetMorph", bundle, plan.morph_ref, plan, dropped, ctx)
        _wire_ref(mb_ops, "SetInflType", bundle, plan.infl_type_ref, plan, dropped, ctx)
    return None


def _apply_morph_bundle_set_form(mb_ops, bundle, text, handle, plan, *, tgt_id,
                                 dropped, ctx=None):
    """Issue #898: morph-bundle multistring SetForm must not vanish in `texts._safe`."""
    try:
        mb_ops.SetForm(bundle, text, handle)
    except Exception as exc:  # noqa: BLE001 -- LCM/COM failures are wide
        _log.warning(
            "apply_morph_bundles: WfiMorphBundle SetForm failed for %s ws %s: %s",
            plan.source_guid, tgt_id, exc)
        drop = DroppedItemRecord(
            owner_kind="WfiMorphBundle",
            owner_guid=plan.source_guid or "?",
            owner_label="",
            field_name="Form",
            item_name=str(tgt_id),
            item_guid="",
            reason=f"morph-bundle SetForm failed: {exc}",
        )
        _categories_mod._append_dropped_once_or_exec_skip(
            dropped, drop, ctx, category=GrammarCategory.TEXTS)


# Issue #168: fixed reason for a Move-time morph-bundle reference set failure.
BUNDLE_REF_SET_FAILED_REASON = "reference set failed in target"


def _report_bundle_ref_set_failure(dropped, ctx, plan, ref, exc) -> None:
    """Issue #380 / #138: never discard a morph-bundle reference set failure."""
    owner_guid = getattr(plan, "source_guid", "") or "?"
    reason = BUNDLE_REF_SET_FAILED_REASON
    record = DroppedItemRecord(
        owner_kind="WfiMorphBundle", owner_guid=owner_guid,
        owner_label="", field_name=ref.field_name,
        item_name=_first_text(getattr(plan, "form", None) or {}),
        item_guid=ref.source_guid or "",
        reason=reason,
    )
    wired_dropped = getattr(ctx, "_dropped", None) if ctx is not None else None
    if wired_dropped is not None:
        wired_dropped.append(record)
        return
    exec_skips = getattr(ctx, "_exec_skips", None) if ctx is not None else None
    if exec_skips is not None:
        if __package__:
            from .models import GrammarCategory, Skip, SkipReason
        else:
            from models import GrammarCategory, Skip, SkipReason  # type: ignore
        exec_skips.append(Skip(
            category=GrammarCategory.TEXTS,
            source_guid=owner_guid,
            reason=SkipReason.DEPENDENCY_UNRESOLVED,
            detail=(f"WfiMorphBundle {owner_guid} {ref.field_name}: "
                    f"{reason} ({type(exc).__name__}: {exc})"),
        ))
        return
    if dropped is not None:
        dropped.append(record)


def _wire_ref(mb_ops, setter_name, bundle, ref, plan=None, dropped=None, ctx=None):
    """Wire one RESOLVED bundle reference. A setter that raises is reported
    as a Move-time drop (issue #168), never swallowed."""
    if ref is None or not ref.resolved or ref.target_obj is None:
        return
    fn = getattr(mb_ops, setter_name, None)
    if fn is None:
        owner_guid = getattr(plan, "source_guid", "") or "?"
        _log.warning(
            "apply_morph_bundles: %s unavailable for bundle %s -- %s left "
            "unset", setter_name, owner_guid, ref.field_name)
        _report_bundle_ref_set_failure(
            dropped, ctx, plan, ref,
            AttributeError(
                f"target WfiMorphBundles has no {setter_name} operations "
                "surface"))
        return
    try:
        fn(bundle, _unwrap(ref.target_obj))
    except Exception as exc:  # noqa: BLE001 -- reported, never swallowed
        owner_guid = getattr(plan, "source_guid", "") or "?"
        _log.warning(
            "apply_morph_bundles: %s failed for bundle %s (%s: %s) -- %s left "
            "unset", setter_name, owner_guid, type(exc).__name__, exc,
            ref.field_name)
        _report_bundle_ref_set_failure(dropped, ctx, plan, ref, exc)


# ===========================================================================
# T024 — segment alignment (AnalysesRS reproduction, FR-012, SC-006)
# ===========================================================================

def _classify_token_live_fallback(token):
    """Best-effort kind when ``ICmObject.ClassName`` could not be read (live LCM)."""
    if not _is_dotnet_object(token):
        return None
    try:
        from SIL.LCModel import (  # noqa: PLC0415
            IPunctuationForm,
            IWfiAnalysis,
            IWfiGloss,
            IWfiWordform,
        )
    except ImportError:
        return None
    for cast, kind in (
        (IWfiAnalysis, AlignmentTokenKind.ANALYSIS),
        (IWfiGloss, AlignmentTokenKind.ANALYSIS),
        (IWfiWordform, AlignmentTokenKind.WORDFORM),
        (IPunctuationForm, AlignmentTokenKind.PUNCTUATION),
    ):
        try:
            cast(token)
        except Exception:  # noqa: BLE001 -- try next LCM interface
            continue
        return kind
    return None


def _classify_token(source, token, *, dropped=None, ctx=None,
                   segment_guid=None):
    """Classify one AnalysesRS token → AlignmentTokenKind."""
    try:
        class_name = getattr(token, "ClassName", None)
    except Exception:  # noqa: BLE001 -- unreadable; ICmObject path below
        class_name = None
    read_err = None
    if class_name is None and _is_dotnet_object(token):
        try:
            from SIL.LCModel import ICmObject  # noqa: PLC0415
            class_name = ICmObject(token).ClassName
        except Exception as exc:  # noqa: BLE001 -- reported below
            read_err = exc
    if class_name is None:
        class_name = getattr(token, "kind", "") or ""
    cn = str(class_name)
    if "Analysis" in cn:
        kind = AlignmentTokenKind.ANALYSIS
    elif "Gloss" in cn:
        kind = AlignmentTokenKind.ANALYSIS  # gloss stands in for its analysis
    elif "Wordform" in cn:
        kind = AlignmentTokenKind.WORDFORM
    elif cn in ("analysis", "wordform", "punctuation"):
        kind = {
            "analysis": AlignmentTokenKind.ANALYSIS,
            "wordform": AlignmentTokenKind.WORDFORM,
            "punctuation": AlignmentTokenKind.PUNCTUATION,
        }[cn]
    else:
        kind = AlignmentTokenKind.PUNCTUATION
    if read_err is not None:
        fb = _classify_token_live_fallback(token)
        if fb is not None:
            kind = fb
        _report_texts_drop(dropped, DroppedItemRecord(
            owner_kind="Segment",
            owner_guid=segment_guid or "?",
            owner_label="",
            field_name="ClassName",
            item_name="",
            item_guid=_guid_str(token),
            reason=("segment alignment token class could not be read "
                    f"from the source: {type(read_err).__name__}: {read_err}"),
        ), ctx)
    return kind


def plan_alignment(segment, ctx, dropped) -> List:
    """Pure/decision pass → ordered list of `models.AlignmentToken`.

    Reads the source token sequence (`Segments.GetAnalyses`), classifies each
    token, and records its source GUID so order + count mirror the source
    (FR-012). The target referent is resolved at apply time from the source→
    target maps built by `apply_analyses` (R7)."""
    source = getattr(ctx, "source_handle", None)
    seg_ops = getattr(source, "Segments", None) if source is not None else None
    seg_guid = _guid_str(segment) or "?"
    tokens: list = []
    read_err = None
    if seg_ops is not None and hasattr(seg_ops, "GetAnalyses"):
        try:
            tokens = list(seg_ops.GetAnalyses(segment) or [])
        except Exception as exc:  # noqa: BLE001 -- reported when no fallback
            read_err = exc
    if not tokens:
        tokens = list(getattr(segment, "analyses_rs", None) or [])
    if read_err is not None and not tokens:
        _log.warning(
            "plan_alignment: segment %s analyses could not be read: %s: %s",
            seg_guid, type(read_err).__name__, read_err)
        _report_texts_drop(dropped, DroppedItemRecord(
            owner_kind="Segment",
            owner_guid=seg_guid,
            owner_label="",
            field_name="AnalysesRS",
            item_name="",
            item_guid="",
            reason=("segment analyses could not be read from the source: "
                    f"{type(read_err).__name__}: {read_err}"),
        ), ctx)
        return []
    out: List[AlignmentToken] = []
    for tok in tokens:
        kind = _classify_token(
            source, tok, dropped=dropped, ctx=ctx, segment_guid=seg_guid)
        if kind == AlignmentTokenKind.ANALYSIS:
            # A gloss/analysis token wires to the target analysis keyed by its
            # OWNING analysis guid -- the same key `apply_analyses` records in
            # `_wf_analysis_map`. The raw gloss token guid would never match.
            # (2026-07-15 live proof: without this only the 2 direct-analysis
            # tokens wired; all 204 gloss tokens dropped as "no referent".)
            norm = _normalize_token_to_analysis(tok, dropped=dropped, ctx=ctx)
            source_guid = _guid_str(norm) if norm is not None else _guid_str(tok)
        else:
            source_guid = _guid_str(tok)
        out.append(AlignmentToken(kind=kind, source_guid=source_guid, target_ref=None))
    return out


def apply_alignment(target_segment, tokens, ctx, dropped) -> None:
    """Move-mode — rebuild the target `AnalysesRS` in source order.

    Resolves each token's target referent from the ctx source→target maps and
    appends it to the target segment's `AnalysesRS`. Where the flexicon wrapper
    exposes no setter, reaches the raw sequence via `Cache`/cast (R5). Preserves
    punctuation / bare-wordform slots. Non-destructive: only rebuilds when the
    target sequence is currently empty (re-run keeps the existing alignment).

    [PROBE] exact `AnalysesRS` write path pending live-runtime confirmation
    (research R5 / T039)."""
    if not tokens:
        return None
    analysis_map = _map_on_ctx(ctx, "_wf_analysis_map")
    wordform_map = _map_on_ctx(ctx, "_wf_wordform_map")

    seq = _analyses_rs(target_segment)
    if seq is None:
        # Whole alignment pending but no AnalysesRS surface (absent attr /
        # ISegment cast failure in `_analyses_rs`): report every token
        # rather than returning as if aligned.
        for tok in tokens:
            _report_drop(
                dropped, ctx, "Segment", _guid_str(target_segment),
                "AnalysesRS",
                "alignment token could not be written: target segment "
                "AnalysesRS is unavailable",
                item_guid=tok.source_guid or "")
        return None
    # Non-destructive: skip when already populated (re-run).
    if _seq_len(seq, dropped, ctx, _guid_str(target_segment)) > 0:
        return None

    for tok in tokens:
        ref = None
        if tok.kind == AlignmentTokenKind.ANALYSIS:
            ref = analysis_map.get(tok.source_guid)
        elif tok.kind == AlignmentTokenKind.WORDFORM:
            ref = wordform_map.get(tok.source_guid)
        # PUNCTUATION (and unresolved) tokens are preserved positionally when
        # the raw surface exposes them; without a target referent we cannot
        # fabricate a punctuation form here, so an unresolved slot is reported
        # rather than silently dropped (SC-006 positional fidelity).
        if ref is None:
            if tok.kind != AlignmentTokenKind.PUNCTUATION:
                drop = DroppedItemRecord(
                    owner_kind="Segment", owner_guid=_guid_str(target_segment) or "?",
                    owner_label="", field_name="AnalysesRS",
                    item_name="", item_guid=tok.source_guid,
                    reason="alignment token had no copied target referent",
                )
                _categories_mod._append_dropped_once_or_exec_skip(
                    dropped, drop, ctx, category=GrammarCategory.TEXTS)
            continue
        # R6 verified write (#853): already-present is success; a silent
        # Add no-op (or raised Add that did not land) reports a Segment
        # WRITE_FAILED drop and the walk continues with the next token --
        # never silently counted as aligned. Broad catch: the old _safe
        # swallowed every Add failure.
        ok, detail = _verified_write.verified_add(
            seq, ref, item_guid=_guid_str(ref) or tok.source_guid or "",
            label="AnalysesRS", catch=(Exception,),
            skip_if_present=True, log=_log)
        if not ok:
            if "returned normally" in detail:
                detail = ("Add returned normally but the referent is "
                          "absent from AnalysesRS on read-back")
            _report_texts_drop(
                dropped,
                DroppedItemRecord(
                    owner_kind="Segment",
                    owner_guid=_guid_str(target_segment) or "?",
                    owner_label="",
                    field_name="AnalysesRS",
                    item_name="",
                    item_guid=tok.source_guid,
                    reason=f"WRITE_FAILED: {detail}",
                ),
                ctx,
            )
    return None


def _analyses_rs(target_segment):
    """Best-effort handle to the target segment's `AnalysesRS` sequence (R5).

    Prefers a direct `AnalysesRS` attribute (fakes + concrete ICmObject);
    otherwise casts through the LCM `ISegment` interface. None on failure."""
    seq = getattr(target_segment, "AnalysesRS", None)
    if seq is not None:
        return seq
    try:
        from SIL.LCModel import ISegment  # lazy
        return ISegment(target_segment).AnalysesRS
    except Exception:
        return None


def _seq_len(seq, dropped=None, ctx=None, segment_guid="?") -> int:
    for attr in ("Count",):
        try:
            val = getattr(seq, attr, None)
        except Exception as exc:  # noqa: BLE001 -- reported below
            val = None
            _report_drop(
                dropped, ctx, "Segment", segment_guid, "AnalysesRS",
                "existing alignment length could not be read, so "
                "alignment may be rebuilt over populated tokens: "
                f"{type(exc).__name__}: {exc}")
        if isinstance(val, int):
            return val
    try:
        return len(seq)
    except Exception as exc:  # noqa: BLE001 -- reported, not silent-empty
        _report_drop(
            dropped, ctx, "Segment", segment_guid, "AnalysesRS",
            "existing alignment length could not be read, so alignment "
            "may be rebuilt over populated tokens: "
            f"{type(exc).__name__}: {exc}")
        return 0


# ===========================================================================
# ctx helpers
# ===========================================================================

def _first_text(ws_dict) -> str:
    """First non-empty string in a WS-keyed dict (a locate label for reports)."""
    for value in (ws_dict or {}).values():
        if value:
            return value
    return ""


def _stash(ctx, name, value):
    try:
        object.__setattr__(ctx, name, value)
    except Exception:
        setattr(ctx, name, value)


def _map_on_ctx(ctx, name) -> dict:
    m = getattr(ctx, name, None)
    if m is None:
        m = {}
        _stash(ctx, name, m)
    return m
