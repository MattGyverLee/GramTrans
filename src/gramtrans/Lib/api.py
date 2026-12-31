"""UI ↔ engine surface (T058, contracts/module-ui.md).

The single entry point the PyQt UI calls into. Five functions:

- `initialize_run(host_handle)` → builds a `RunContextStub` from the
  FlexTools host's open project.
- `list_target_candidates(stub)` → enumerates available FLEx projects (per
  research.md R5 filesystem scan).
- `bind_target(stub, choice)` → opens the target for write, refuses on
  lock / same-as-source, returns a finalized `RunContext` (FR-019, FR-020).
- `compute_preview(context, selection, ws_mapping)` → two-stage call:
  asks for a WS mapping when `ws_mapping is None`, otherwise returns a
  `RunPlan`. Never mutates target.
- `execute_move(context, plan)` → executes the plan; returns a `RunReport`.

The UI layer (`Lib/ui/`) MUST go through THIS module only (per
contracts/module-ui.md) — no raw flexicon imports in UI code.
"""
from __future__ import annotations

import enum
import logging
import os
import threading
from dataclasses import dataclass, field, fields as _dc_fields, is_dataclass, replace as _dc_replace
from typing import List, Optional, Tuple

if __package__:
    from .models import (
        CreateDefinitionAction,
        DroppedItemRecord,
        GrammarCategory,
        LeafSinkMessage,
        RunContext,
        RunMode,
        RunPlan,
        RunReport,
        Selection,
        WSKind,
        WSMapping,
        dropped_identity,
        merge_dropped_records,
    )
    from .preview import build_run_plan
    from .ws_mapping import (
        WS_ACTIVATE, WS_ACTIVE, WS_CREATE, WSMappingIncomplete, active_ws_ids,
        is_complete, require_ws_store_support, required_ws_set, ws_create_failure,
        ws_create_state,        ws_entries_to_create, ws_is_active,
    )
    from .debuglog import enable_from_env as _enable_debug_logging
    from .sync_props import ws_defs as _ws_defs_incl_stored
else:
    from models import (  # type: ignore
        CreateDefinitionAction,
        DroppedItemRecord,
        GrammarCategory,
        LeafSinkMessage,
        RunContext,
        RunMode,
        RunPlan,
        RunReport,
        Selection,
        WSKind,
        WSMapping,
        dropped_identity,
        merge_dropped_records,
    )
    from preview import build_run_plan  # type: ignore
    from ws_mapping import (  # type: ignore
        WS_ACTIVATE, WS_ACTIVE, WS_CREATE, WSMappingIncomplete, active_ws_ids,
        is_complete, require_ws_store_support, required_ws_set, ws_create_failure,
        ws_create_state,
        ws_entries_to_create, ws_is_active,
    )
    from debuglog import enable_from_env as _enable_debug_logging  # type: ignore
    from sync_props import ws_defs as _ws_defs_incl_stored  # type: ignore

_log = logging.getLogger(__name__)

# Where FLEx projects live on a default FieldWorks install. The historical
# `list_target_candidates` default, named once so the source list (feature 034
# exception 7) cannot drift to a different fallback. A host that knows better
# -- the standalone, which reads what FieldWorks itself records -- overrides it
# via `RunContextStub.projects_root` / the `projects_root` argument.
_DEFAULT_PROJECTS_ROOT = r"C:\ProgramData\SIL\FieldWorks\Projects"

# Anti-deadlock diagnostics for LCM calls that can block cross-process.
#
# FLExProject.CloseProject() "saves pending changes and disposes the LCM object"
# (releasing the file lock). When the target is co-held by another process (a
# second FLExTools/MCP session or the FLEx GUI), the dispose step
# (SharedXMLBackendProvider.ShutdownInternal takes the commit-log mutex with NO
# timeout) can block INDEFINITELY -- the deadlock that froze coverage_report.py
# mid-run on the custom-field schema-write handle. A co-holder is NOT reliably
# detectable up front: co-open succeeds and the Palaso FileLock records only
# one owner (probe-results.md op 009).
#
# CRITICAL THREAD-AFFINITY CONSTRAINT (learned the hard way): LCM calls that
# raise events (Save, CloseProject) MUST run on the thread that opened the
# project. flexicon creates the LCM ThreadHelper on the opening thread, and
# event handlers marshal to it via ISynchronizeInvoke.Invoke; a pump-less
# Python host never services invokes queued from another thread, so running
# Save/Close on a watchdog thread deadlocks LCM itself (observed live: a
# post-transfer Save with 169 gathered changes wedged on a daemon thread
# while a schema-only Save, which gathers nothing and raises nothing,
# sailed through). So we do NOT bound these calls by running them off-thread.
# Instead a passive WATCHER thread labels a hang in the log/console after
# the deadline, converting a mystery freeze into an actionable diagnosis
# while the call runs on the correct thread.
_SCHEMA_CLOSE_TIMEOUT_S = float(
    os.environ.get("GRAMTRANS_SCHEMA_CLOSE_TIMEOUT", "90")
)


def _watched_call(fn, timeout_s: float, what: str, diagnose=None):
    """Run ``fn()`` ON THIS THREAD with a passive hang-labeling watcher.

    LCM thread affinity forbids moving the call to a watchdog thread (see the
    module comment above). If ``fn`` has not returned within ``timeout_s``
    seconds, a daemon watcher emits a WARNING naming the operation and the
    likely cause (a co-holder of the target project) -- it cannot abort the
    call (a wedged .NET call cannot be safely interrupted from Python), but
    the operator sees exactly what is stuck and why instead of a silent
    freeze. Exceptions from ``fn`` propagate unchanged.

    ``diagnose``: optional zero-arg callable returning extra diagnostic text
    for the timeout warning (run on the watcher thread; exceptions swallowed).
    """
    done = threading.Event()

    def _watch() -> None:
        if not done.wait(timeout_s):
            msg = (
                f"{what} has not completed after {timeout_s:g}s -- the target "
                f"is almost certainly open in another process (a second "
                f"FLExTools/MCP session or the FLEx GUI). Close every other "
                f"holder of the project; if this process stays stuck, kill it "
                f"and re-run single-owner. (Deadline via the "
                f"GRAMTRANS_SCHEMA_CLOSE_TIMEOUT env var.)"
            )
            if diagnose is not None:
                try:
                    msg += f"\n[DIAG] {diagnose()}"
                except Exception as exc:  # noqa: BLE001 -- diagnostics only
                    msg += f"\n[DIAG] unavailable: {exc!r}"
            _log.warning("%s", msg)
            print(f"[WARN] {msg}", flush=True)

    w = threading.Thread(
        target=_watch, name=f"gramtrans-watch-{what}", daemon=True
    )
    w.start()
    try:
        return fn()
    finally:
        done.set()


def _close_project_watchdog(proj, timeout_s: float, what: str) -> None:
    """Call ``proj.CloseProject()`` on this thread with a hang-labeling watcher."""
    _watched_call(proj.CloseProject, timeout_s, f"CloseProject() for {what}")


def _persist_without_close(proj, what: str) -> None:
    """Persist all pending changes -- INCLUDING custom-field schema -- to disk
    without disposing the LCM cache. This is FLEx's own persist path: custom
    fields ride on every normal commit (BackendProvider.HaveAnythingToCommit
    pulls the full list from the metadata cache; XMLBackendProvider.
    WriteCommitWork writes the <AdditionalFields> element), so no
    CloseProject() is needed to make a schema write durable.

    flexicon's non-undoable open (the mode every GramTrans handle uses)
    normally holds an ambient NonUndoableTask from OpenProject onward, and
    UnitOfWorkService.Save() throws "Commit at wrong place" (and rolls back!)
    while any task is open. So the persist step is the same triplet
    CloseProject() runs minus the deadlock-prone Dispose():
    EndNonUndoableTask -> IUndoStackManager.Save -> BeginNonUndoableTask
    (restoring the ambient-task invariant CloseProject expects later).

    That ambient task is an ASSUMPTION about flexicon's open mode, not a
    guarantee, so each step is guarded: flexicon's `undoable=True` mode opens
    no session-long task at all, and its per-operation transaction CMs can
    close the ambient one in the default mode too. We end only if a task is
    actually open, and re-open only what we ourselves closed.

    Everything runs on the CALLER'S thread (LCM thread affinity: event
    handlers raised during Save marshal to the opening thread via
    ThreadHelper.Invoke -- see _watched_call); the watcher only labels a
    hang, it never moves the call off-thread.
    """
    from SIL.LCModel import IUndoStackManager  # lazy -- unavailable in unit tests

    mca = proj.project.MainCacheAccessor
    usm = proj.ObjectRepository(IUndoStackManager)
    _log.debug(
        "_persist_without_close: End/Save/Begin checkpoint for %s "
        "(handle id=%s)", what, id(proj),
    )
    def _diagnose_backend() -> str:
        """Reflect the XML backend's private state (watcher-thread safe: field
        reads only, no LCM calls that marshal). Names the wedge when Save
        blocks: a stale-mtime mismatch means the commit consumer bailed into
        ReportProblem's UI marshal, which a pump-less host never services."""
        from System.IO import File as DotNetFile  # noqa: PLC0415
        from SIL.LCModel.Utils import ReflectionHelper  # noqa: PLC0415

        parts = []
        bep = ReflectionHelper.GetField(usm, "m_dataStorer")
        parts.append(f"backend={bep.GetType().Name}")
        try:
            recorded = ReflectionHelper.GetField(bep, "m_lastWriteTime")
            path = str(proj.project.ProjectId.Path)
            current = DotNetFile.GetLastWriteTimeUtc(path)
            parts.append(f"m_lastWriteTime={recorded.ToString('o')}")
            parts.append(f"fwdata_mtime_utc={current.ToString('o')}")
            parts.append(f"mtime_match={recorded.Equals(current)}")
        except Exception as exc:  # noqa: BLE001
            parts.append(f"mtime_reflect_failed={exc!r}")
        try:
            ct = ReflectionHelper.GetProperty(bep, "CommitThread")
            if ct is None:
                parts.append("CommitThread=None")
            else:
                parts.append(f"CommitThread.m_isIdle={ReflectionHelper.GetField(ct, 'm_isIdle')}")
        except Exception as exc:  # noqa: BLE001
            parts.append(f"commit_thread_reflect_failed={exc!r}")
        return " ".join(str(p) for p in parts)

    # The ambient task is an ASSUMPTION about flexicon's open mode, not a
    # guarantee -- so verify rather than assert. flexicon's write-path
    # transaction work (branch `write-path-transactions-b1-b3`) adds an
    # `undoable=True` mode in which OpenProject opens NO session-long task
    # ("each UndoableOperation wraps its own"), and its per-operation
    # transaction CMs can close the ambient one in the default mode too.
    # Calling End unconditionally then raises
    #   System.InvalidOperationException: Cannot end task that has not been
    #   started
    # and aborts the whole run. See flexicon issue filed alongside this.
    try:
        mca.EndNonUndoableTask()
    except Exception as exc:  # noqa: BLE001 -- .NET InvalidOperationException
        # The envelope is GONE: a rollback somewhere left the undo FSM in
        # ReadyForBeginTask (flexicon FLExProject.AbortSession documents this
        # exact state). We must stop here, LOUDLY, because neither recovery
        # works and both corrupt the run:
        #   * continue without re-opening -> every later write dies with
        #     "Not in the right state to register a change";
        #   * re-open blindly -> an unbalanced extra task, so CloseProject's
        #     single End leaves one open, Save() throws "Commit at wrong
        #     place" AND ROLLS BACK -- the whole transfer is silently lost
        #     (observed: Target.fwdata reverted from Target.bak).
        # Compensating correctly needs the task depth, which flexicon does not
        # expose. See flexicon issue #243.
        raise RuntimeError(
            f"cannot persist {what}: flexicon's non-undoable session envelope "
            f"is gone ({type(exc).__name__}: {exc}). A rollback destroyed it "
            "and it cannot be safely restored from here -- re-opening it "
            "unbalanced makes CloseProject's Save() roll the transfer back. "
            "This is flexicon #243; GramTrans needs a released flexicon "
            "(pyflexicon>=4.3.1) rather than an in-progress write-path branch."
        ) from exc
    try:
        _watched_call(
            usm.Save, _SCHEMA_CLOSE_TIMEOUT_S, f"Save() for {what}",
            diagnose=_diagnose_backend,
        )
    finally:
        # Always restore the ambient task, even if Save raised -- the handle
        # stays usable and CloseProject()'s EndNonUndoableTask still has a
        # task to end. Balanced by construction: we only reach here when the
        # End above succeeded (otherwise we raised), so this Begin restores
        # exactly one task, never a surplus one.
        mca.BeginNonUndoableTask()
    _log.debug(
        "_persist_without_close: checkpoint for %s persisted (handle id=%s)",
        what, id(proj),
    )


# ============================================================================
# Custom-field schema constants (LCM / CellarPropertyType refs)
# ============================================================================

# CellarPropertyType values for list-backed reference fields.
# ReferenceAtomic = 24 (LCM CellarPropertyType.ReferenceAtomic)
# ReferenceCollection = 26 (LCM CellarPropertyType.ReferenceCollection)
# See probe-results.md §"destinationClass / list-field ruling".
_LIST_FIELD_TYPES: frozenset = frozenset((24, 26))

# Object-typed custom fields: destinationClass names the owned/referred class.
_OBJECT_CUSTOM_FIELD_TYPES: frozenset = frozenset((23, 24, 25, 26, 27, 28))

# CmPossibility.ClassID in LCM — legacy default when the source MDC does not
# yield a destination class for a list-backed reference field (#320).
# Prefer the source's ``GetDstClsId`` (``CreateDefinitionAction.destination_class``).
_CM_POSSIBILITY_CLASS_ID: int = 7  # CmPossibility


def _add_custom_field_destination_class(act) -> int:
    """Map a CreateDefinitionAction to AddCustomField's destinationClass arg."""
    dest = int(getattr(act, "destination_class", 0) or 0)
    if act.field_type in _LIST_FIELD_TYPES:
        return dest if dest else _CM_POSSIBILITY_CLASS_ID
    if act.field_type in _OBJECT_CUSTOM_FIELD_TYPES:
        return dest
    return 0

# CellarPropertyType values LibLCM's commit serializer can actually write
# (the exhaustive case list of BackendProvider.GetFlidTypeAsString; anything
# else THROWS "Property element name not recognized" at commit time, and the
# serializer's catch path -- ReportProblem -> WinForms Control.Invoke --
# wedges a headless host forever). AddCustomField itself does NOT validate,
# so we must: a Nil(0)-typed field is a delayed-action process killer.
# Boolean=1 Integer=2 Numeric=3 Float=4 Time=5 Guid=6 Image=7 GenDate=8
# Binary=9 String=13 MultiString=14 Unicode=15 MultiUnicode=16
# OwningAtomic=23 ReferenceAtomic=24 OwningCollection=25
# ReferenceCollection=26 OwningSequence=27 ReferenceSequence=28
_SERIALIZABLE_FIELD_TYPES: frozenset = frozenset(
    (1, 2, 3, 4, 5, 6, 7, 8, 9, 13, 14, 15, 16, 23, 24, 25, 26, 27, 28)
)

# ============================================================================
# Stub + candidate types (contracts/module-ui.md)
# ============================================================================

class PreviewState(enum.Enum):
    NEEDS_WS_MAPPING = "needs_ws_mapping"
    PREVIEW_READY = "preview_ready"


@dataclass(frozen=True)
class RunContextStub:
    """Partial RunContext built before the target is picked. The target
    fields are filled in by `bind_target`."""
    source_handle: object
    source_project_name: str
    source_project_path: str
    run_id: str
    started_at: str
    # Feature 034 exception 4 (FR-001): where this host says FLEx projects
    # live. Last and defaulted so every existing positional construction is
    # unaffected. Empty means "use the caller's default", which is how the
    # FlexTools path keeps the historical
    # C:\ProgramData\SIL\FieldWorks\Projects literal -- see
    # list_target_candidates. The standalone fills it from what FieldWorks
    # itself records, so a relocated projects directory is honoured.
    projects_root: str = ""


@dataclass(frozen=True)
class TargetCandidate:
    """One entry in the target-picker list."""
    project_name: str
    project_path: str

    def __post_init__(self) -> None:
        if not self.project_name:
            raise ValueError("TargetCandidate.project_name must be non-empty")


@dataclass(frozen=True)
class SourceCandidate:
    """One entry in the source-picker list.

    Feature 034 exception 7: deliberately the same two fields, in the same
    order, as `TargetCandidate`. The two pickers answer the same question about
    different roles, and the wizard's step 1 now presents them as a matched
    pair of rows -- so anything that made the two candidate types differ would
    show up as the two dialogs behaving differently about the same thing.
    """
    project_name: str
    project_path: str

    def __post_init__(self) -> None:
        if not self.project_name:
            raise ValueError("SourceCandidate.project_name must be non-empty")


@dataclass(frozen=True)
class RequiredWSMapping:
    """The set of source (ws_id, kind) pairs the current Selection touches —
    returned by `compute_preview` when the user hasn't supplied a mapping
    yet."""
    pairs: frozenset = field(default_factory=frozenset)  # frozenset[(str, WSKind)]


# ============================================================================
# Exceptions (contracts/module-ui.md error surfaces)
# ============================================================================

class TargetUnavailable(Exception):
    """Raised by `bind_target` when the target is locked / read-only /
    otherwise unwritable (FR-020). The UI shows a modal and returns to the
    target picker."""


class SameProjectError(Exception):
    """Raised by `bind_target` when the user picked the same project as
    the source (FR-019). UI shows a modal and refuses to advance."""


class PreviewStale(Exception):
    """Raised by `execute_move` when the plan it was passed doesn't match
    the current Selection/WSMapping. UI bug — the state-machine gate in
    contracts/module-ui.md should prevent this from ever happening."""


# ============================================================================
# API functions
# ============================================================================

def initialize_run(host_handle, *, source_project_name: str,
                   source_project_path: str = "",
                   projects_root: str = "") -> RunContextStub:
    """Build a partial RunContext from the host's open source project.

    The host hands us its already-open project handle (the source per
    Clarification Q2). We mint the run_id + started_at now so they are
    stable across the WS mapping + preview + Move sequence.

    `projects_root` (feature 034 exception 4, FR-001) is where this host says
    FLEx projects live. FlexTools does not pass it and gets the historical
    default; the standalone passes the registry-derived location so a
    relocated projects directory is honoured.
    """
    import datetime
    now = datetime.datetime.now()
    return RunContextStub(
        source_handle=host_handle,
        source_project_name=source_project_name,
        source_project_path=source_project_path,
        run_id="GT-" + now.strftime("%Y%m%d-%H%M%S"),
        started_at=now.strftime("%Y-%m-%dT%H:%M:%S"),
        projects_root=projects_root,
    )


def list_target_candidates(stub: RunContextStub,
                           projects_root: str = _DEFAULT_PROJECTS_ROOT,
                           ) -> List[TargetCandidate]:
    """Enumerate FLEx projects in the standard directory (research.md R5),
    excluding the source project by path.

    Feature 034 exception 4: the stub's `projects_root` wins when set. It is
    empty on every FlexTools run, so that path still walks the positional
    default and gets an identical candidate list.
    """
    candidates: List[TargetCandidate] = []
    root = getattr(stub, "projects_root", "") or projects_root
    for name, path in _walk_flex_projects(root):
        # Exclude source if paths match (case-insensitive on Windows).
        if _same_project_path(stub.source_project_path, path):
            continue
        if stub.source_project_name and name == stub.source_project_name:
            continue
        candidates.append(TargetCandidate(project_name=name, project_path=path))
    return candidates


def list_source_candidates(
    projects_root: str = "",
    exclude_names: Tuple[str, ...] = (),
    exclude_paths: Tuple[str, ...] = (),
) -> List[SourceCandidate]:
    """Enumerate FLEx projects offerable as the SOURCE (feature 034 exception 7).

    The deliberate mirror of `list_target_candidates`: same directory rule
    (a `<name>/<name>.fwdata` pair), same root, same sort order. A host that
    has no source of its own -- the standalone -- asks for this list on step 1
    of the wizard; FlexTools never calls it, because FlexTools *is* the source.

    `projects_root` empty falls back to the same historical
    `C:\\ProgramData\\SIL\\FieldWorks\\Projects` literal
    `list_target_candidates` defaults to, so the two lists cannot silently
    disagree about where projects live.

    `exclude_names` / `exclude_paths` are how "you cannot pick the project you
    already bound as the target" is expressed. Excluding rather than
    disabling matches what `list_target_candidates` already does for the
    source, and keeps the same-project rule symmetric in both directions --
    `bind_target` still refuses it by name *and* by path as the backstop.
    """
    root = projects_root or _DEFAULT_PROJECTS_ROOT
    banned_names = {n for n in exclude_names if n}
    candidates: List[SourceCandidate] = []
    for name, path in _walk_flex_projects(root):
        if name in banned_names:
            continue
        if any(_same_project_path(p, path) for p in exclude_paths):
            continue
        candidates.append(SourceCandidate(project_name=name, project_path=path))
    return candidates


def _walk_flex_projects(root: str) -> List[Tuple[str, str]]:
    """`(name, path)` for every FLEx project directory under `root`, sorted.

    The one place that knows what a FLEx project looks like on disk (research
    R5: a directory holding a same-named `.fwdata` file), so the source list
    and the target list cannot drift apart.
    """
    out: List[Tuple[str, str]] = []
    if not root or not os.path.isdir(root):
        return out
    for name in sorted(os.listdir(root)):
        path = os.path.join(root, name)
        if not os.path.isdir(path):
            continue
        if not os.path.isfile(os.path.join(path, f"{name}.fwdata")):
            continue
        out.append((name, path))
    return out


def _same_project_path(a: str, b: str) -> bool:
    """Case- and trailing-separator-insensitive path identity (Windows)."""
    if not a or not b:
        return False
    return (os.path.normcase(a).rstrip(os.sep)
            == os.path.normcase(b).rstrip(os.sep))


def _disable_project_sharing(project_path: str, project_name: str) -> bool:
    """Force the plain (exclusive) XML backend for a write session by turning
    OFF the target's project-sharing flag before it is opened.

    LibLCM silently upgrades a kXML open to kSharedXML whenever
    <project>/SharedSettings/LexiconSettings.plsx says projectSharing="true"
    (LcmCache.GetProviderTypeFromProjectId -> LcmSettings.IsProjectSharingEnabled).
    The SharedXML backend is a multi-process peer protocol (global commit-log
    mutex, cross-peer reconciliation, UI marshals on its writer thread) that
    a pump-less headless host cannot safely participate in: observed live, a
    large commit wedged the mutex-holding writer and every subsequent Save()
    deadlocked. GramTrans's contract is EXCLUSIVE write access to the target
    (bind_target refuses locked targets), so sharing buys nothing here and
    the plain XML backend is the proven-correct path. As a bonus, with
    sharing off a co-holder (FLEx GUI / second session) makes OpenProject
    fail FAST with a lock error instead of deadlocking mid-run.

    Returns True if the flag was flipped, False if it was already off / the
    settings file does not exist. Fail-loud on unexpected file content.
    """
    import re

    plsx = os.path.join(project_path, "SharedSettings", "LexiconSettings.plsx")
    if not os.path.isfile(plsx):
        return False
    with open(plsx, encoding="utf-8") as fh:
        text = fh.read()
    new_text, n = re.subn(
        r'(<ProjectLexiconSettings\b[^>]*\bprojectSharing=")true(")',
        r"\g<1>false\g<2>",
        text,
        count=1,
    )
    if n == 0:
        return False
    with open(plsx, "w", encoding="utf-8") as fh:
        fh.write(new_text)
    _log.warning(
        "bind_target: disabled projectSharing on %r (%s) -- GramTrans "
        "requires exclusive write access; the SharedXML backend deadlocks "
        "headless hosts. Re-enable sharing in FLEx (Project Properties > "
        "Sharing) if you use it.",
        project_name, plsx,
    )
    return True


def bind_target(stub: RunContextStub, choice: TargetCandidate) -> RunContext:
    """Open the chosen target for write, raise on lock/read-only/same-project.

    This call DOES touch the LCM layer (opens the target), so it can't be
    fully exercised in unit tests. The lock-detection mechanism per R11
    surfaces as a `TargetUnavailable` — the caller (UI) returns to the
    picker.
    """
    # Feature 034 T028/FR-028, FR-029: these strings are shown to the user
    # verbatim by the wizard's QMessageBox, so they are written for a linguist
    # rather than for a developer -- they name the project and say what to do.
    # The text lives here rather than in `gramtrans.standalone.errors` because
    # the FR-016 import direction forbids shared code depending on the shell;
    # the shell's own copies of these messages add the log-file path, which
    # this layer has no way to know.
    if stub.source_project_name == choice.project_name:
        raise SameProjectError(
            f"The source and the target are the same project "
            f"({choice.project_name!r}). GramTrans copies grammar from one "
            "project into another, so it needs two different projects. Choose "
            "a different target."
        )
    if stub.source_project_path and os.path.normcase(stub.source_project_path).rstrip(os.sep) == os.path.normcase(choice.project_path).rstrip(os.sep):
        raise SameProjectError(
            f"The source and the target are the same project on disk "
            f"({choice.project_path}), even though the names differ. GramTrans "
            "needs two different projects. Choose a different target."
        )

    try:
        from flexicon import FLExProject  # lazy
    except ImportError:
        raise TargetUnavailable(
            "flexicon is not installed; cannot open the target project."
        )

    # Exclusive-backend guard: must run BEFORE OpenProject (the backend type
    # is chosen at open from the on-disk sharing flag).
    try:
        _disable_project_sharing(choice.project_path, choice.project_name)
    except Exception as exc:  # noqa: BLE001 — diagnose-don't-block
        _log.warning(
            "bind_target: could not check/disable projectSharing for %r: %s "
            "(a shared-backend open may deadlock on Save under a co-holder)",
            choice.project_name, exc,
        )

    target = FLExProject()
    try:
        # `undoable=False` is passed EXPLICITLY and is load-bearing: it selects
        # flexicon's "Phase 1" open, where OpenProject holds one session-long
        # NonUndoableTask that every GramTrans write rides on, and which
        # `_persist_without_close`'s End -> Save -> Begin triplet is built
        # around. flexicon 4.4.0 flipped this default to `undoable=True`
        # ("Phase 2": no session envelope, each UndoableOperation opens its
        # own task), which silently broke that contract -- OpenProject then
        # never opens the envelope, so EndNonUndoableTask() raises "Cannot end
        # task that has not been started" on the first checkpoint and the run
        # dies. Do NOT drop this argument to "take the default"; adopting
        # Phase 2 means restructuring every write into an UndoableOperation.
        try:
            target.OpenProject(
                projectName=choice.project_name, writeEnabled=True,
                undoable=False)
        except TypeError:
            # flexicon predating the `undoable=` parameter: its only mode IS
            # Phase 1, so the plain call already gives us what we asked for.
            target.OpenProject(
                projectName=choice.project_name, writeEnabled=True)
    except Exception as exc:  # noqa: BLE001 — LCM raises a variety of types
        # FR-029: name *which* project is locked and what to do, rather than
        # surfacing the raw LCM text. The "even for a Preview" sentence is
        # here because `bind_target` opens the target write-enabled in both
        # modes, and "but I only ran a Preview" is the objection this gets.
        raise TargetUnavailable(
            f"GramTrans could not open the target project "
            f"{choice.project_name!r} because something else is using it.\n\n"
            f"Close {choice.project_name!r} in FieldWorks Language Explorer and "
            "try again. The target must be closed even for a Preview.\n\n"
            f"Details: {exc!s}"
        ) from exc

    # Persist diagnostics: the target is opened writeEnabled=True with an
    # EXPLICIT undoable=False (see above -- never rely on flexicon's default,
    # which flipped in 4.4.0). A non-undoable open changes how/whether
    # CloseProject persists writes.
    _log.debug(
        "bind_target: opened %r writeEnabled=True, undoable=False passed "
        "EXPLICITLY (never the flexicon default, which flipped to True in "
        "4.4.0); handle id=%s",
        choice.project_name, id(target),
    )

    return RunContext(
        source_handle=stub.source_handle,
        source_project_name=stub.source_project_name,
        source_project_path=stub.source_project_path,
        target_handle=target,
        target_project_name=choice.project_name,
        target_project_path=choice.project_path,
        run_id=stub.run_id,
        started_at=stub.started_at,
    )


def compute_preview(context: RunContext,
                    selection: Selection,
                    ws_mapping: Optional[WSMapping],
                    ) -> Tuple[PreviewState, object]:
    """Compute a preview plan.

    Phase 3c wizard change: WS is now a project-level page-1 decision made
    once up-front.  The two-stage NEEDS_WS_MAPPING handshake is RETIRED.
    When `ws_mapping` is None, an empty identity mapping is substituted
    (the wizard has already collected WS choices on page 1).

    Returns:
        (PREVIEW_READY, RunPlan) — always; the plan consumes the Selection
            + WSMapping directly.

    Never mutates target (Principle III).
    """
    # WS handshake retired (Phase 3c wizard): treat None as empty identity mapping.
    # The wizard collects WS choices on page 1; by the time compute_preview is
    # called the mapping is already resolved (or empty for projects with matching WSes).
    if ws_mapping is None:
        ws_mapping = WSMapping(entries=())

    plan = build_run_plan(context, selection, ws_mapping,
                          context.source_handle, context.target_handle)
    return (PreviewState.PREVIEW_READY, plan)


def _ensure_custom_fields(proj, create_actions: list) -> list:
    """Custom-field pre-pass: create missing field definitions on the OPEN
    target handle, then persist the schema WITHOUT closing.

    Called by execute_move BEFORE transfer.execute. Creates each field via
    IFwMetaDataCacheManaged.AddCustomField on ``proj`` (the caller's target
    handle), then checkpoints via _persist_without_close so the schema is on
    disk before any value write. This is FLEx parity: AddCustomFieldDlg runs
    AddCustomField in-memory and lets a normal commit write the
    <AdditionalFields> element -- it never closes the project, which is why
    FLEx never hangs here. The old PATH-CLOSE-REBIND close/reopen dance
    deadlocked whenever anything co-held the target, because only the
    Dispose() step (not Save) takes the SharedXML commit-log mutex without a
    timeout.

    Parameters
    ----------
    proj:
        The already-open write-enabled (non-undoable) target FLExProject.
        AddCustomField is purely an in-memory metadata-cache mutation, so the
        new flids are immediately usable by this same handle -- no reopen.
    create_actions:
        List of CreateDefinitionAction instances from the plan.  Only NEW
        fields (plan_action returned CreateDefinitionAction) reach here;
        already-present fields are Skip(ALREADY_PRESENT_BY_IDENTITY).

    Returns
    -------
    list[str]
        Names of fields successfully created (for logging).  On any
        AddCustomField returning flid==0 or raising, raises RuntimeError
        with field name + cause (fail-loud, per probe-results.md).

    Notes
    -----
    - No reload happens anymore, so the flids AddCustomField returns stay
      valid for this session. (The old flids-renumber-on-reload warning only
      applied to the retired close/reopen dance.)
    - Crash-safety: a crash between the schema checkpoint and the value
      writes leaves a valid project with empty custom fields -- same as
      creating a field in FLEx and never filling it in. The reverse order
      (values before schema) would be the ghost-field corruption trap.
    - Idempotency: if the field already exists (FindField truthy) when this
      runs, skip AddCustomField for that field -- safe for re-run.
    - 4th arg to AddCustomField is destinationClass (Int32), NOT
      list_root_guid.  For non-list types pass 0; for list types pass
      GetClassId(list_root_class).  list_root_guid is the 7th arg of the
      extended overload (probe-results.md).
    """
    created: list = []
    if not create_actions:
        return created

    try:
        from SIL.LCModel.Infrastructure import IFwMetaDataCacheManaged
    except ImportError as exc:
        raise RuntimeError(
            f"SIL.LCModel.Infrastructure not available: {exc}"
        ) from exc

    _log.debug(
        "_ensure_custom_fields: running AddCustomField pre-pass for %d "
        "action(s) on the caller's target handle id=%s",
        len(create_actions), id(proj),
    )
    mdc_managed = IFwMetaDataCacheManaged(proj.Cache.MetaDataCacheAccessor)
    cf_ops = proj.CustomFields

    for act in create_actions:
        # Idempotency: skip if already present (re-run safety).
        existing = cf_ops.FindField(act.owner_class, act.field_name)
        if existing:
            continue
        # FAIL-LOUD type guard: AddCustomField accepts ANY CellarPropertyType
        # (including Nil=0) but the commit serializer only writes the types in
        # _SERIALIZABLE_FIELD_TYPES -- anything else detonates LATER on the
        # commit-writer thread and wedges the process (see the frozenset's
        # comment). Refuse here, before any schema mutation.
        if act.field_type not in _SERIALIZABLE_FIELD_TYPES:
            raise RuntimeError(
                f"Refusing to create custom field "
                f"{act.owner_class}.{act.field_name!r}: CellarPropertyType "
                f"{act.field_type} is not serializable by LibLCM "
                f"(GetFlidTypeAsString would throw at commit time and wedge "
                f"the process). A type of 0 means the source field's type "
                f"was never harvested -- check "
                f"categories._harvest_field_shape / GetAllFields."
            )
        # AddCustomField's 3rd arg is a CellarPropertyType enum, not a
        # raw int; pythonnet won't coerce int->Enum implicitly (TypeError
        # "Use Enum(int_value)"). Wrap the stored int field_type.
        from SIL.LCModel.Core.Cellar import CellarPropertyType  # noqa: PLC0415
        from System import Guid as DotNetGuid  # noqa: PLC0415
        field_type_enum = CellarPropertyType(act.field_type)
        field_ws = getattr(act, "field_ws", 0)
        destination_class = _add_custom_field_destination_class(act)
        if act.field_type in _LIST_FIELD_TYPES:
            # 7-arg overload for list-backed reference fields:
            #   (className, fieldName, fieldType, destinationClass,
            #    fieldHelp, fieldWs, fieldListRoot: Guid)
            list_root_guid = DotNetGuid.Parse(act.list_root_guid)
            flid = mdc_managed.AddCustomField(
                act.owner_class, act.field_name, field_type_enum,
                destination_class, "", field_ws, list_root_guid,
            )
        else:
            # 7-arg overload so the source's wsSelector carries over
            # (String/MultiUnicode fields need it for FLEx display):
            #   (className, fieldName, fieldType, destinationClass,
            #    fieldHelp, fieldWs, fieldListRoot=Guid.Empty)
            # OwningAtomic/multiparagraph fields need the source destination
            # class (e.g. StText), not 0 (#319).
            flid = mdc_managed.AddCustomField(
                act.owner_class, act.field_name, field_type_enum,
                destination_class, "", field_ws, DotNetGuid.Empty,
            )
        if not flid:
            raise RuntimeError(
                f"AddCustomField returned flid=0 for "
                f"{act.owner_class}.{act.field_name!r} "
                f"(type {act.field_type}); schema write failed."
            )
        created.append(act.field_name)

    _log.debug(
        "_ensure_custom_fields: AddCustomField pre-pass done (created=%r); "
        "checkpointing schema to disk without closing (handle id=%s)",
        created, id(proj),
    )
    _persist_without_close(proj, "custom-field schema write")

    return created


# Programming errors are never converted into report drops: a drop would hide
# a defect in GramTrans behind a "could not be created" line.
_PROGRAMMING_ERRORS = (AttributeError, TypeError, NameError)


def _is_dotnet_overload_error(exc: BaseException) -> bool:
    """True for pythonnet's .NET overload-resolution failure, which is raised
    as a plain TypeError ("No method matches given arguments ...").

    pythonnet (3.0.5, pinned in build/requirements.lock) gives this failure no
    type of its own -- its MRO is TypeError -> Exception -- so the message is
    the only discriminator. `test_pythonnet_overload_wording_is_still_matched`
    calls a real .NET method with bad arguments and fails if a pythonnet
    upgrade changes the wording. If it ever does change unnoticed, the error
    re-raises as a programming error and aborts the Move loudly; it never
    turns into a silent drop."""
    return isinstance(exc, TypeError) and "no method matches" in str(exc).lower()


def _ws_create_failure(tag: str, cause: str) -> "DroppedItemRecord":
    """Issue #44: the never-silent record for a target writing system that
    `_ensure_writing_systems` was asked to create and could not. The run
    continues (one bad tag must not abort the Move), but every alt in that
    WS is then dropped by `ApplySyncableProperties`, so the failure must
    reach the report the user reads, not only the log.

    Built by `ws_mapping.ws_create_failure`, which Preview's read-only
    pre-Move check (`ws_mapping.preflight_ws_creates`, issue #78) shares, so
    the failure Preview predicts and the one Move hits are the same record."""
    return ws_create_failure(tag, cause)


def _attach_dropped_items(report, records):
    """Return `report` with `records` appended to its `dropped_items`
    (RunReport is frozen, so via dataclasses.replace). Duck-typed results
    without that field (test stubs) pass through, like
    `_attach_leaf_warnings`.

    Issue #76: deduped on `models.dropped_identity` -- a record already in
    the report, or repeated within `records`, is not appended again. On a
    collision an "info" record is upgraded to "warning" when the later one is
    a warning (`models.merge_dropped_records`)."""
    if not records or not is_dataclass(report):
        return report
    if "dropped_items" not in {f.name for f in _dc_fields(report)}:
        return report
    merged = merge_dropped_records(report.dropped_items, records)
    return _dc_replace(report, dropped_items=tuple(merged))


def _ensure_writing_systems(proj, source, plan, failures=None) -> list:
    """Create target writing systems flagged ``create_in_target=True`` in the
    plan's WSMapping, BEFORE any value write.

    Without this, a source WS the target lacks (audio ``*-Zxxx-x-audio``, IPA
    ``*-fonipa``, a related-language variant, …) is mapped by
    ``to_ws_map_dict`` to a target Id that does not exist, so every
    ``ApplySyncableProperties`` call SILENTLY DROPS that WS's content and the
    field lands empty (never-silent breach). Live-confirmed: copying a project
    with an audio WS into a clean target created 0 writing systems.

    Mirrors the custom-field schema pre-pass (``_ensure_custom_fields``): a
    writing system is a project-level schema-ish object, so creation is an
    in-memory metadata mutation (``WritingSystemOperations.Create``) followed by
    a ``_persist_without_close`` checkpoint that writes the WS store to disk
    before any value write -- the SAME exclusive-write + checkpoint discipline
    AddCustomField needs. Idempotent (skips a tag that already ``Exists``) and
    fail-soft per WS (one bad tag never aborts the others or the Move). Returns
    the list of created language tags.

    Fail-soft is not fail-silent (issue #44): every tag that could not be
    created appends a `DroppedItemRecord` to `failures` (when given), which
    the caller folds into `RunReport.dropped_items`. A Move entry point that
    passes no `failures` list only gets the log line.
    """
    if failures is None:
        failures = []
    to_create = ws_entries_to_create(getattr(plan, "ws_mapping", None))
    if not to_create:
        return []
    if __package__:
        from .models import WSKind
    else:
        from models import WSKind  # type: ignore
    try:
        from flexicon import WritingSystemOperations
    except _PROGRAMMING_ERRORS:
        raise  # a bug in our code/import surface, not a creatable failure
    except Exception as exc:  # noqa: BLE001
        _log.warning(
            "_ensure_writing_systems: WritingSystemOperations unavailable (%s); "
            "cannot create %d target WS(s) -- their content will be dropped",
            exc, len(to_create), exc_info=True,
        )
        cause = f"WritingSystemOperations unavailable: {type(exc).__name__}: {exc}"
        failures.extend(_ws_create_failure(str(e.target_ws_id), cause) for e in to_create)
        return []

    tgt_ops = WritingSystemOperations(proj)
    try:
        src_ops = WritingSystemOperations(source) if source is not None else None
    except Exception:  # noqa: BLE001
        _log.debug("_ensure_writing_systems: source WS ops unavailable; "
                   "using tag as display name", exc_info=True)
        src_ops = None

    def _src_display_name(source_ws_id: str, fallback: str) -> str:
        if src_ops is None:
            return fallback
        try:
            for w in _ws_defs_incl_stored(src_ops, include_stored_inactive=True):
                if str(getattr(w, "Id", "")) == str(source_ws_id):
                    dn = src_ops.GetDisplayName(w)
                    return dn or fallback
        except Exception:  # noqa: BLE001
            _log.debug("_ensure_writing_systems: display-name lookup failed for %r",
                       source_ws_id, exc_info=True)
        return fallback

    # Shared with Preview's `ws_mapping.preflight_ws_creates` (issue #78):
    # "present" means ACTIVE (flexicon >= 4.8.0, issue #250: `Exists` is
    # active-only). A tag stored but not active is WS_ACTIVATE: `Create`
    # reuses the stored LDML and only activates it.
    require_ws_store_support(tgt_ops)
    active = active_ws_ids(tgt_ops)

    created: list = []
    for e in to_create:
        tag = str(e.target_ws_id)
        state, why = ws_create_state(tgt_ops, tag, active)
        if state == WS_ACTIVE:
            _log.debug("_ensure_writing_systems: WS %r already active; skip", tag)
            continue
        if state == WS_ACTIVATE:
            _log.info("_ensure_writing_systems: WS %r is stored but inactive; "
                      "Create will activate it", tag)
        elif state != WS_CREATE:  # WS_UNDETERMINED: still attempt, Create guards itself
            _log.warning("_ensure_writing_systems: cannot determine state of WS %r: "
                         "%s; attempting Create", tag, why)
            # Not log-only: Preview's preflight already warns on this state
            # (ws_mapping.preflight_ws_creates), so Move reports the same
            # record rather than the undetermined state dying in the log
            # while Create is attempted on a guess.
            failures.append(_ws_create_failure(
                tag, why or "writing-system state could not be determined"))
        # By value (issue #75): the entry may carry the other import path's WSKind.
        kind = getattr(e, "source_ws_kind", WSKind.VERNACULAR)
        is_vern = getattr(kind, "value", kind) == WSKind.VERNACULAR.value
        name = _src_display_name(getattr(e, "source_ws_id", ""), tag)
        try:
            tgt_ops.Create(tag, name, is_vernacular=is_vern)
            # Re-check: Create returning is not proof the tag is now active.
            if not ws_is_active(tgt_ops, tag):
                _log.warning("_ensure_writing_systems: WS %r is not active after "
                             "Create (state=%s)", tag, state)
                failures.append(_ws_create_failure(
                    tag, "not active after Create (writing system could not be "
                         "created or activated)"))
                continue
            created.append(tag)
            if active is not None:
                active.add(tag.lower())
            _log.info(
                "_ensure_writing_systems: created target WS %r (name=%r, vernacular=%s)",
                tag, name, is_vern,
            )
        except _PROGRAMMING_ERRORS as exc:
            # pythonnet surfaces a .NET overload-resolution failure ("No method
            # matches given arguments for Create") as TypeError. That is a
            # per-WS LCM refusal (e.g. an unparseable tag), not a bug in our
            # code: record it and keep going instead of aborting the Move.
            if not _is_dotnet_overload_error(exc):
                raise  # a bug in our code, not a genuine LCM failure: fail loudly
            _log.warning(
                "_ensure_writing_systems: could not create WS %r: %s: %s",
                tag, type(exc).__name__, exc, exc_info=True,
            )
            failures.append(_ws_create_failure(tag, f"{type(exc).__name__}: {exc}"))
        except Exception as exc:  # noqa: BLE001 -- one bad tag must not abort the Move
            _log.warning(
                "_ensure_writing_systems: could not create WS %r: %s: %s",
                tag, type(exc).__name__, exc, exc_info=True,
            )
            failures.append(_ws_create_failure(tag, f"{type(exc).__name__}: {exc}"))
    if created:
        _persist_without_close(proj, "writing-system store write")
    return created


def execute_move(context: RunContext, plan: RunPlan,
                 report_sink=None) -> RunReport:
    """Execute the plan against the target. PRECONDITION: caller has verified
    the plan was produced from the current Selection/WSMapping (UI
    state-machine gate, contracts/module-ui.md).

    WS mapping is NOT a parameter here by design: the WSMapping is a
    preview-time concern that `compute_preview` has already baked into `plan`
    (how source WS-tagged strings resolve into target objects). `execute_move`
    is a faithful executor of an already-decided plan. Do NOT add a WSMapping
    argument and re-map at execute time — that would let the committed result
    diverge from the previewed one. The plan is the single source of truth.

    Custom-field create path (T017, reworked): if the plan contains
    CreateDefinitionActions for new custom fields, this function:
      1. Collects those actions from plan.actions.
      2. Calls _ensure_custom_fields(context.target_handle, ...) to
         AddCustomField each new field on the existing handle and checkpoint
         the schema to disk via _persist_without_close. No close, no reopen,
         no handle rebind -- the flids are live in the in-memory metadata
         cache immediately (FLEx-parity; see _persist_without_close).
      3. After transfer.execute, checkpoints again so the VALUE writes are on
         disk even if the caller's final CloseProject later wedges on a
         co-held target.
    transfer.execute internals are unchanged (Principle: zero edits to transfer).

    `report_sink` (optional, issue #50): a FlexTools-style report object. Every
    per-item .Warning/.Error a leaf handler emits is collected onto the
    returned `RunReport.leaf_warnings` and logged regardless; when a sink is
    supplied, every call is also forwarded to it.
    """
    # Honor GRAMTRANS_DEBUG on the export path (idempotent, no-op when off).
    _enable_debug_logging()
    if plan.context is not context and plan.context != context:
        raise PreviewStale(
            "Plan's context does not match the call context; the UI must "
            "re-Preview before Move."
        )
    if __package__:
        from .transfer import execute
        from .residue import ImportResidueTag
    else:
        from transfer import execute  # type: ignore
        from residue import ImportResidueTag  # type: ignore

    tag = ImportResidueTag(
        run_id=context.run_id,
        source_project_name=context.source_project_name,
        timestamp=context.started_at,
    )

    # Custom-field create path: CreateDefinitionActions for new custom fields.
    create_actions = [
        a for a in plan.actions
        if isinstance(a, CreateDefinitionAction)
    ]
    if _log.isEnabledFor(logging.DEBUG):
        _log.debug(
            "execute_move: entry  actions=%d create_actions=%d "
            "source=%r target=%r target_handle_id=%s tag=%r",
            len(plan.actions), len(create_actions),
            context.source_project_name, context.target_project_name,
            id(getattr(context, "target_handle", None)),
            tag.serialize() if hasattr(tag, "serialize") else str(tag),
        )
    if create_actions:
        # Schema pre-pass on the caller's own handle: AddCustomField is an
        # in-memory metadata-cache mutation; the checkpoint inside persists
        # the <AdditionalFields> schema to disk with NO close/reopen (the
        # close-to-persist dance was the co-held deadlock). The caller's
        # context keeps the one true handle, so the wizard cleanup in
        # gramtrans._run_gui closes the right object.
        _ensure_custom_fields(context.target_handle, create_actions)

    # Writing-system pre-pass (same exclusive-write + checkpoint discipline as
    # the custom-field schema pre-pass above): materialize every WSMapping entry
    # flagged create_in_target=True BEFORE transfer.execute runs, so source
    # WS-tagged content (audio / IPA / related-language variants) routes into a
    # real target WS instead of being silently dropped by ApplySyncableProperties.
    ws_failures: list = []
    created_ws = _ensure_writing_systems(
        context.target_handle, context.source_handle, plan, ws_failures
    )
    if created_ws:
        _log.info("execute_move: created %d target writing system(s): %s",
                  len(created_ws), ", ".join(created_ws))

    # Issue #50: per-item `report_sink.Warning(...)` explanations from leaf
    # handlers must NOT be discarded. A collecting sink records every Warning
    # / Error onto the returned RunReport (`leaf_warnings`) and logs it at
    # WARNING/ERROR so it reaches the debug log; when the caller supplies a
    # real FlexTools report object, every call is teed through to it too.
    sink = _CollectingReportSink(report_sink)
    try:
        report = execute(plan, context.source_handle, context.target_handle, sink, tag)
        report = _attach_dropped_items(report, ws_failures)
        return _attach_leaf_warnings(report, sink.messages)
    finally:
        if create_actions:
            # Persist the value writes NOW, decoupled from the caller's final
            # CloseProject: even if a co-held close later wedges (and the
            # watchdog abandons it), the transferred data is already on disk.
            try:
                _persist_without_close(
                    context.target_handle, "post-transfer value writes"
                )
            except Exception as exc:  # noqa: BLE001 — must not mask execute()
                _log.warning(
                    "execute_move: post-transfer checkpoint failed/timed out "
                    "(final CloseProject becomes the persist point): %s", exc,
                )


class _CollectingReportSink:
    """The `report_sink` handed to `transfer.execute` by `execute_move`
    (issue #50). Exposes the FlexTools report-object methods the handlers
    call (.Info / .Warning / .Error / .Blank).

    - Warning / Error: recorded as `LeafSinkMessage`s (surfaced on
      `RunReport.leaf_warnings`) AND logged at WARNING / ERROR.
    - Info: progress chatter, logged at INFO only (not recorded).
    - Every call is forwarded to `inner` when the caller supplied a real
      report object; a failing inner sink never aborts the Move.

    Extra positional/keyword args (FlexTools' optional `ref` URL) are
    accepted and passed through.
    """

    def __init__(self, inner=None) -> None:
        self._inner = inner
        self.messages: List[LeafSinkMessage] = []

    def _forward(self, method: str, *args, **kwargs) -> None:
        if self._inner is None:
            return
        try:
            getattr(self._inner, method)(*args, **kwargs)
        except Exception as exc:  # noqa: BLE001 -- a report UI must not abort a write pass
            _log.warning("execute_move: caller report sink .%s failed: %s: %s",
                         method, type(exc).__name__, exc)

    def Info(self, msg, *args, **kwargs) -> None:  # noqa: N802
        _log.info("execute_move [report] %s", msg)
        self._forward("Info", msg, *args, **kwargs)

    def Warning(self, msg, *args, **kwargs) -> None:  # noqa: N802
        self.messages.append(LeafSinkMessage(level="WARNING", message=str(msg)))
        _log.warning("execute_move [report] %s", msg)
        self._forward("Warning", msg, *args, **kwargs)

    def Error(self, msg, *args, **kwargs) -> None:  # noqa: N802
        self.messages.append(LeafSinkMessage(level="ERROR", message=str(msg)))
        _log.error("execute_move [report] %s", msg)
        self._forward("Error", msg, *args, **kwargs)

    def Blank(self, *args, **kwargs) -> None:  # noqa: N802
        self._forward("Blank", *args, **kwargs)


def _attach_leaf_warnings(report, messages):
    """Return `report` with the collected sink messages appended to its
    `leaf_warnings` (RunReport is frozen, so via dataclasses.replace).
    Duck-typed results without that field (test stubs) pass through."""
    if not messages or not is_dataclass(report):
        return report
    if "leaf_warnings" not in {f.name for f in _dc_fields(report)}:
        return report
    return _dc_replace(
        report,
        leaf_warnings=tuple(report.leaf_warnings) + tuple(messages),
    )
