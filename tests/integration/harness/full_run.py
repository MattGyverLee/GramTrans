"""End-to-end orchestration helpers (no pytest asserts; reusable).

Drives the api.py engine facade against a live FLEx project pair:

    source (read-only) --compute_preview--> RunPlan --execute_move--> RunReport

All FLEx / flexicon calls are made lazily inside functions so this module
imports cleanly on a host without flexicon (the test module skips in that case).
ASCII-only console output.

Public API
----------
build_full_selection(exclude) -> Selection
    Every GrammarCategory member set True except those in ``exclude``. All
    pick-sets left empty (engine walks all POSes / transfer-all leaf items).
    ``exclude`` is REQUIRED: see FULL_COVERAGE / LEGACY_STEMLESS_EXCLUSION and
    the note on the function itself.

run_full_transfer(source_name, target_name, target_path, exclude=None)
        -> (RunPlan, RunReport)
    Opens source RO, binds target, compute_preview, execute_move. Sets the
    GRAMTRANS_DEBUG env var first so export/persist diagnostics fire.
    ``exclude`` is a frozenset of GrammarCategory MEMBERS; None keeps this
    function's historical stem-less shape (LEGACY_STEMLESS_EXCLUSION). Pass an
    explicit set when the caller must be able to state, on its artifact, what
    actually ran -- see the note on build_full_selection.

reopen_and_count(target_name) -> dict[str, int]
    Reopens the target fresh (read-only) and returns a few cheap, robust
    inventory counts to prove persistence. Defensive: a missing accessor is
    simply omitted from the returned dict.
"""
from __future__ import annotations

import contextlib
import os
from typing import NamedTuple, Optional, Tuple

from gramtrans.Lib import api
from gramtrans.Lib.debuglog import DEBUG_ENV
from gramtrans.Lib.models import (
    GrammarCategory, RunPlan, RunReport, Selection,
    WSKind, WSMapping, WSMappingEntry,
)


# ---------------------------------------------------------------------------
# Selection builder
# ---------------------------------------------------------------------------

#: Exclude nothing: every GrammarCategory member, stems included. What a FULL
#: copy means, and what feature 035's sweep passes.
FULL_COVERAGE: frozenset = frozenset()

#: The exclusion this module carried as an INVISIBLE DEFAULT until feature 035
#: T045. It is kept, named, so the callers that genuinely want the historical
#: stem-less shape can say so out loud and a reader of their results can see
#: it. It is never a default.
LEGACY_STEMLESS_EXCLUSION: frozenset = frozenset({GrammarCategory.STEMS})


def build_full_selection(exclude: frozenset) -> Selection:
    """Build a Selection with EVERY GrammarCategory True except ``exclude``.

    Pick-sets (pos_picks / affix_picks / stem_picks / leaf_item_picks) are left
    empty so the engine walks all POSes and transfers all leaf items.
    Custom Fields is included (it is a normal GrammarCategory member), which is
    what exercises the PATH-CLOSE-REBIND persist branch in execute_move.

    ``exclude`` IS REQUIRED (feature 035 T045, FR-134/FR-135). It used to
    default to ``frozenset({GrammarCategory.STEMS})``, and that default is the
    exact defect FR-134 names: "the sweep MUST NOT inherit an existing narrower
    harness's default exclusion of this category unexamined, because that
    exclusion exists to serve a different, narrower goal, not because
    transferring this category is known to be unsafe." The stem-less default
    exists here because this harness grew up driving stem-less regression runs;
    a caller who never typed the word "stems" then shipped a run that skipped
    them, and FR-135 forbids exactly that -- an exclusion "expressed as an
    invisible default argument that a reader of the results cannot see".

    Making it required does not forbid the narrow shape; it forbids getting it
    by accident. Pass ``FULL_COVERAGE`` for a real full copy or
    ``LEGACY_STEMLESS_EXCLUSION`` for the historical one.
    """
    categories = {
        cat: True
        for cat in GrammarCategory
        if cat not in exclude
    }
    return Selection(categories=categories)


# ---------------------------------------------------------------------------
# Project open helpers (lazy flexicon import)
# ---------------------------------------------------------------------------

_FLEX_INITIALIZED = False


def _ensure_flex_initialized() -> None:
    """Make FieldWorks AND the SLDR ready for an OpenProject.

    Standalone (non-FlexTools-host) processes MUST initialize the FieldWorks
    libraries before any OpenProject; the host normally does this at startup.
    Skipping it surfaces as ``RegistryHelper.get_CompanyKey()`` throwing
    ArgumentNullException on the first open. Idempotent + safe to re-call.

    Delegates to ``gramtrans.Lib.flexinit``, which re-verifies the SLDR on every
    call rather than trusting a once-per-process latch. A pytest session runs
    many features' fixtures in one process, so a ``FLExCleanup()`` in any of them
    takes the SLDR down for all the rest; the old latch then suppressed re-init
    and the next open quarantined the project's ``WritingSystemStore/*.ldml``
    files. Test projects are shared, real, and in ``Esperanto``'s case
    read-only-in-the-strong-sense, so this harness must not be the thing that
    damages them.
    """
    global _FLEX_INITIALIZED
    from gramtrans.Lib.flexinit import ensure_flex_initialized  # lazy

    ensure_flex_initialized()
    _FLEX_INITIALIZED = True


def _open_source_readonly(source_name: str):
    """Open the source project read-only and return the flexicon handle.

    Raises RuntimeError with an actionable message on failure (caller turns
    this into a pytest.skip).
    """
    from flexicon import FLExProject  # lazy -- absent on hosts without flexicon

    _ensure_flex_initialized()
    proj = FLExProject()
    try:
        proj.OpenProject(projectName=source_name, writeEnabled=False)
    except Exception as exc:  # noqa: BLE001 -- LCM raises a variety of types
        raise RuntimeError(
            "[ERROR] Could not open source project %r read-only: %s"
            % (source_name, exc)
        ) from exc
    return proj


# ---------------------------------------------------------------------------
# T090: a lock file is a claim about a PROCESS, not about a file
# ---------------------------------------------------------------------------
#
# `<project>.fwdata.lock` is written by Palaso's FileLock on OpenProject and
# removed on CloseProject -- flexicon's own `OpenProject` docstring says the
# project "must be closed with `CloseProject()` to save any changes, and
# release the lock", and it says it for the read-only mode too. So a read-only
# open takes the lock exactly like a writing one, and a driver that never
# closes leaves the file behind naming a PID that has long since exited.
#
# `test_038_phon_empty_drop_live._open_or_skip` treated the mere PRESENCE of
# that file as "locked by FieldWorks", which is right for a live lock and
# wrong for a dead one: running a Phase 7 driver made the NEXT suite run skip
# four live assertions and read as green.
#
# The rule below is deliberately ASYMMETRIC. Calling a live lock stale is the
# dangerous direction -- flexicon would overwrite the lock file with our PID
# and delete it on close, stealing the lock from a running FieldWorks, which
# is the blast radius CLAUDE.md's restore-before-write rule exists to avoid.
# Calling a stale lock live merely costs a skip. So STALE is returned ONLY
# when the recorded PID is DEFINITIVELY not running; "running", "cannot tell",
# "no PID in the file" and "file unreadable" all fall to the refuse-to-measure
# side.
#
# Not decided here, on purpose: a recycled PID. If the OS has handed the
# number to some unrelated process the lock is stale and we will still call it
# HELD. That can only make this quieter, never less safe, and matching the
# recorded `ProcessName` to the live image would move a case from HELD to
# STALE -- the one direction that must not be guessed at.
#
# NOTHING HERE DELETES A LOCK FILE, and nothing may: a fixture that removes a
# lock cannot tell a stale one from a live FLEx session.

LOCK_ABSENT = "absent"
LOCK_HELD = "held"
LOCK_STALE = "stale"
LOCK_UNREADABLE = "unreadable"

PROJECTS_ROOT_ENV = "GRAMTRANS_PROJECTS_ROOT"
_DEFAULT_PROJECTS_ROOT = r"C:\ProgramData\SIL\FieldWorks\Projects"


class ProjectLock(NamedTuple):
    """What `<project>.fwdata.lock` says, and whether it still means anything.

    ``state``
        One of ``LOCK_ABSENT`` / ``LOCK_HELD`` / ``LOCK_STALE`` /
        ``LOCK_UNREADABLE``. Only ``LOCK_ABSENT`` and ``LOCK_STALE`` mean a
        caller may open the project.
    ``detail``
        A one-line ASCII explanation fit to print in a skip message or a
        report -- a refusal that does not say WHY is the shape this feature
        keeps filing.
    """

    state: str
    path: Optional[str]
    pid: Optional[int]
    process_name: Optional[str]
    detail: str

    @property
    def blocks_open(self) -> bool:
        """True when a caller must refuse to open rather than measure."""
        return self.state in (LOCK_HELD, LOCK_UNREADABLE)


def _pid_is_running(pid: Optional[int]) -> Optional[bool]:
    """``True`` alive, ``False`` definitively gone, ``None`` cannot tell.

    ``os.kill(pid, 0)`` is NOT usable on Windows: CPython implements os.kill
    there through TerminateProcess, so the POSIX "signal 0 is a liveness
    probe" idiom would terminate the very process it is asking about. The
    Windows branch therefore goes through OpenProcess / GetExitCodeProcess
    with PROCESS_QUERY_LIMITED_INFORMATION, which is read-only by
    construction.
    """
    if pid is None or pid <= 0:
        return None
    if os.name == "nt":
        import ctypes  # noqa: PLC0415 -- Windows-only, kept off the import path
        from ctypes import wintypes  # noqa: PLC0415

        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        STILL_ACTIVE = 259
        ERROR_INVALID_PARAMETER = 87
        ERROR_ACCESS_DENIED = 5
        try:
            k32 = ctypes.WinDLL("kernel32", use_last_error=True)
            k32.OpenProcess.restype = wintypes.HANDLE
            k32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL,
                                        wintypes.DWORD)
            handle = k32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION,
                                     False, pid)
        except Exception:  # noqa: BLE001 -- a probe may not raise
            return None
        if not handle:
            err = ctypes.get_last_error()
            if err == ERROR_INVALID_PARAMETER:
                return False  # no process carries this id
            if err == ERROR_ACCESS_DENIED:
                return True  # it exists; we are simply not allowed to look
            return None
        try:
            code = wintypes.DWORD()
            if not k32.GetExitCodeProcess(handle, ctypes.byref(code)):
                return None
            # STILL_ACTIVE is ambiguous with "exited with code 259"; reading
            # it as alive is the conservative direction.
            return code.value == STILL_ACTIVE
        except Exception:  # noqa: BLE001
            return None
        finally:
            try:
                k32.CloseHandle(handle)
            except Exception:  # noqa: BLE001
                pass
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return None
    return True


def lock_path_for(project_name: str, projects_root=None):
    """Where `<project>.fwdata.lock` lives for ``project_name``."""
    from pathlib import Path  # noqa: PLC0415

    root = (projects_root or os.environ.get(PROJECTS_ROOT_ENV)
            or _DEFAULT_PROJECTS_ROOT)
    return Path(root) / project_name / (project_name + ".fwdata.lock")


def read_project_lock(project_name: str, projects_root=None) -> ProjectLock:
    """Classify ``project_name``'s lock file. Reads; never writes or deletes."""
    import json  # noqa: PLC0415

    path = lock_path_for(project_name, projects_root)
    if not path.exists():
        return ProjectLock(LOCK_ABSENT, None, None, None,
                           "no lock file at " + str(path))
    try:
        raw = path.read_text(encoding="utf-8-sig")
    except OSError as exc:
        return ProjectLock(
            LOCK_UNREADABLE, str(path), None, None,
            "lock file exists but could not be read (%s: %s) -- refusing to "
            "assume it is stale" % (type(exc).__name__, exc))
    pid = None
    process_name = None
    try:
        payload = json.loads(raw)
        process_name = str(payload.get("ProcessName") or "") or None
        pid = int(payload.get("PID"))
    except Exception:  # noqa: BLE001 -- any shape but Palaso's lands here
        pid = None
    if pid is None:
        return ProjectLock(
            LOCK_UNREADABLE, str(path), None, process_name,
            "lock file at " + str(path) + " names no readable PID -- refusing "
            "to assume it is stale")
    who = "PID %d (%s)" % (pid, process_name or "unknown process")
    alive = _pid_is_running(pid)
    if alive is True:
        return ProjectLock(LOCK_HELD, str(path), pid, process_name,
                           "held by " + who + ", which is running")
    if alive is False:
        return ProjectLock(LOCK_STALE, str(path), pid, process_name,
                           "STALE: " + who + " is not running, so the lock "
                           "outlived the process that took it")
    return ProjectLock(LOCK_UNREADABLE, str(path), pid, process_name,
                       "cannot determine whether " + who + " is running -- "
                       "refusing to assume it is stale")


@contextlib.contextmanager
def source_readonly(source_name: str):
    """Open ``source_name`` read-only and CLOSE IT, whatever happens.

    T090: `_open_source_readonly` hands the caller a handle and no promise,
    and the two drivers that called it directly never closed. Every new caller
    should take the lock through this instead, so the pairing is by
    construction rather than by remembering.
    """
    handle = _open_source_readonly(source_name)
    try:
        yield handle
    finally:
        try:
            handle.CloseProject()
        except Exception as exc:  # noqa: BLE001 -- nothing was written to lose
            print("[WARN] CloseProject failed for %r: %s -- the lock file may "
                  "survive this process" % (source_name, exc))


def _dump_plan_composition(plan) -> None:
    """Print per-category actions/skips + duplicate-(category,guid) detection
    for the plan produced by the REAL api path. ASCII-only."""
    from collections import Counter

    def _cat(x):
        c = getattr(x, "category", None)
        return getattr(c, "value", None) or str(c)

    acts = Counter(_cat(a) for a in plan.actions)
    skps = Counter(_cat(s) for s in plan.skips)
    seen = Counter((_cat(a), a.source_guid) for a in plan.actions)
    dups = {k: n for k, n in seen.items() if n > 1}
    print("[PLAN] === actions by category (total=%d) ===" % len(plan.actions))
    for k, n in acts.most_common():
        print("[PLAN]   %-22s %4d" % (k, n))
    print("[PLAN] === skips by category (total=%d) ===" % len(plan.skips))
    for k, n in skps.most_common():
        print("[PLAN]   %-22s %4d" % (k, n))
    print("[PLAN] === duplicate (category,guid) action rows: %d distinct ==="
          % len(dups))
    for (k, g), n in sorted(dups.items(), key=lambda kv: -kv[1])[:8]:
        print("[PLAN]   %dx  %-14s %s" % (n, k, g))


# ---------------------------------------------------------------------------
# Full transfer orchestration
# ---------------------------------------------------------------------------

def _write_report_snapshot(report: RunReport, path: str) -> None:
    """Persist the RunReport as the JSON `census run --run-report` consumes.

    `RunReport.to_snapshot_json` is the single serialiser -- the census reads
    `context.run_id`, `per_category` and (since T024d-a) `matched_to_source`
    out of exactly this shape, so writing anything hand-rolled here would let
    the harness and the census disagree about what a run report is.
    """
    import pathlib

    target = pathlib.Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(report.to_snapshot_json(), encoding="utf-8")
    print("[INFO] run report written: %s" % (target,))


def run_full_transfer(
    source_name: str,
    target_name: str,
    target_path: str,
    *,
    exclude: Optional[frozenset] = None,
    ws_mapping_mode: str = "default-vernacular",
    report_path: Optional[str] = None,
    preview_only: bool = False,
    selection_transform=None,
    oplog=None,
) -> Tuple[RunPlan, RunReport]:
    """Run a full (all-categories-except-STEMS by default) transfer end to end.

    Sets GRAMTRANS_DEBUG=1 (so export/persist diagnostics fire), opens the
    source read-only, binds the target for write, computes the preview plan,
    and executes the move. Returns ``(plan, report)``.

    ``exclude`` is a frozenset of ``GrammarCategory`` MEMBERS (not value
    strings) to leave out of the selection. ``None`` keeps this function's
    historical behaviour -- ``build_full_selection``'s own default, which
    excludes ``STEMS``.

    WHY THIS PARAMETER EXISTS (feature 035 T045a): before it, this function
    built its selection with ``build_full_selection()`` and no arguments, so a
    caller that computed its own exclusion set could not apply it. The 035 sweep
    did exactly that -- it built a selection to RECORD ``coverage_categories``
    on every artifact, then called this function, which silently used a
    different selection. The artifact therefore described a run that did not
    happen. FR-135 forbids expressing an exclusion "as an invisible default
    argument that a reader of the results cannot see", and FR-134 forbids
    inheriting this harness's narrower STEMS exclusion unexamined. Both required
    the exclusion to become a parameter.

    The source handle is closed in a finally block; the target handle is
    closed there too (execute_move never closes the caller's handle -- on the
    custom-field path it persists via in-session checkpoints instead).

    Keyword-only options, all defaulting to the pre-T024c behaviour so the
    dozen existing callers are byte-identical:

    ``exclude``
        Passed to `build_full_selection`. ``None`` keeps this function's
        historical shape, ``LEGACY_STEMLESS_EXCLUSION``; since T045 that is
        named at the call site rather than inherited from the callee, which
        has no default any more. T024c passes ``frozenset()`` because a FULL
        copy must not exclude stems -- the census then measures what a full
        copy actually does, not what a stem-less one does.
    ``ws_mapping_mode``
        ``"default-vernacular"`` (the default) maps only source default vern ->
        target default vern. ``"full"`` gives EVERY source writing system an
        entry, creating in the target any tag it lacks. WS handles are
        per-project and not portable (measured: 999000002 is `en` in
        `Ngoreme FLEx` and `ngq` in `Ngoreme Target`), so a source alternative
        with no mapped counterpart is exactly the T024g failure class; "full"
        is what a real full copy needs.
    ``report_path``
        When set, the RunReport snapshot is written there as JSON. T024c needs
        it on disk because `census run --run-report` is a separate process:
        without it the post-transfer census cannot attribute a single match and
        every out-of-scope class stays in `unexplained_shortfall`.
    ``selection_transform``
        Optional ``Selection -> Selection`` applied after
        `build_full_selection`. Feature 038 T070-T072 uses it to set
        `excluded_deps` on an otherwise identical run, so the deselection is
        the only difference between the two plans being compared. ``None``
        (the default) leaves every existing caller byte-identical.
    ``oplog``
        Optional ``debug.fullsweep.instrument.OperationLog`` (feature 035
        T045b). Records the source open, the target bind, and BOTH closes in
        the finally below, with each one's outcome and wall-clock duration.
        Those two closes are inside bare excepts -- correctly, since a failed
        close must not discard a transfer that succeeded -- and until this
        parameter existed the failure went down with the exception, leaving
        FR-108's CLEAN-CLOSE guard nothing to read. A close that hung is not
        observable from an exception at all (`_close_project_watchdog` only
        LOGS after its deadline; a wedged .NET call cannot be interrupted from
        Python), so the log derives `timed_out` by timing the call against
        `api._SCHEMA_CLOSE_TIMEOUT_S`. ``None`` -- every pre-existing caller --
        is byte-identical to the previous behaviour.
    ``preview_only``
        Stop after `compute_preview` and return ``(plan, None)`` -- NO
        `execute_move`, so nothing is written. Added for feature 038 T067,
        which has to compare the SAME plan built twice (once with
        `CLOSURE_EDGES_VERIFIED` live, once with it emptied) to establish that
        registering a closure edge added edges to the plan and changed nothing
        else. Building the plan through this function rather than a second
        hand-rolled copy of the writing-system setup above is the point: two
        plans are only comparable if everything except the registry was
        identical, and a duplicated harness cannot promise that.
    """
    # Ensure the export/persist diagnostics fire for this run.
    os.environ.setdefault(DEBUG_ENV, "1")

    context = None
    if oplog is not None:
        with oplog.watch("OpenProject(writeEnabled=False)", source_name,
                         kind="open"):
            source_handle = _open_source_readonly(source_name)
    else:
        source_handle = _open_source_readonly(source_name)
    try:
        stub = api.initialize_run(
            source_handle,
            source_project_name=source_name,
            source_project_path="",
        )
        choice = api.TargetCandidate(
            project_name=target_name,
            project_path=target_path,
        )
        if oplog is not None:
            with oplog.watch("bind_target", target_name, kind="initialize"):
                context = api.bind_target(stub, choice)
        else:
            context = api.bind_target(stub, choice)

        # ``exclude=None`` keeps this function's documented historical
        # behaviour, but names it now that `build_full_selection` has no
        # default of its own (T045): the stem-less shape is a choice this line
        # makes, not one a reader has to know the callee's default to see.
        selection = build_full_selection(
            exclude=LEGACY_STEMLESS_EXCLUSION if exclude is None else exclude)
        if selection_transform is not None:
            # Feature 038 T070-T072: the ONLY way to measure a deselection
            # live is to build the same plan twice and change nothing but the
            # Selection. A caller that hand-rolled the second Selection could
            # not promise "nothing else differs", which is the whole claim.
            selection = selection_transform(selection)
        # Map the source's default vernacular WS -> the target's default
        # vernacular WS (identity for the default vern). This is the DEFAULT
        # mode, kept exactly as it was for every pre-T024c caller.
        # GetDefaultVernacularWS() returns a (language-tag, Name) tuple.
        src_vern_tag = source_handle.GetDefaultVernacularWS()[0]
        tgt_vern_tag = context.target_handle.GetDefaultVernacularWS()[0]
        if ws_mapping_mode == "full":
            # Every source WS gets an entry; a tag the target already has maps
            # to itself, a tag it lacks is created there. Leaving a source
            # alternative unmapped is the T024g failure class: the handle is
            # per-project, so it either throws in
            # `WritingSystemManager.Get` (discarding the whole unit of work) or
            # -- worse -- resolves silently to a DIFFERENT writing system.
            target_ids = {w.Id
                          for w in context.target_handle.WritingSystems.GetAll()}
            # Issue #305: "full" includes stored-but-inactive source WSs.
            # Kind mirrors ws_mapping.source_ws_usage: an inactive tag
            # sharing the vernacular base language is vernacular
            # (etu-fonipa beside etu), else analysis.
            _src_ws_ops = source_handle.WritingSystems
            _src_ws = (_src_ws_ops.GetAllInStore()
                       if callable(getattr(_src_ws_ops, "GetAllInStore", None))
                       else _src_ws_ops.GetAll())
            _vern_base = src_vern_tag.split("-", 1)[0]
            try:
                _vern_ids = {w.Id for w in _src_ws_ops.GetVernacular()}
            except Exception:
                _vern_ids = {src_vern_tag}
            _active_ids = {w.Id for w in _src_ws_ops.GetAll()}
            entries = tuple(
                WSMappingEntry(
                    source_ws_id=w.Id,
                    source_ws_kind=(
                        WSKind.VERNACULAR
                        if w.Id in _vern_ids or (
                            w.Id not in _active_ids
                            and w.Id.split("-", 1)[0] == _vern_base)
                        else WSKind.ANALYSIS),
                    target_ws_id=w.Id,
                    create_in_target=(w.Id not in target_ids),
                )
                for w in _src_ws
            )
            ws_mapping = WSMapping(entries=entries)
        elif ws_mapping_mode == "default-vernacular":
            ws_mapping = WSMapping(entries=(
                WSMappingEntry(
                    source_ws_id=src_vern_tag,
                    source_ws_kind=WSKind.VERNACULAR,
                    target_ws_id=tgt_vern_tag,
                    create_in_target=False,
                ),
            ))
        else:
            raise ValueError(
                "[ERROR] unknown ws_mapping_mode %r -- expected "
                "'default-vernacular' or 'full'" % (ws_mapping_mode,))
        state, plan = api.compute_preview(context, selection, ws_mapping=ws_mapping)
        if state is not api.PreviewState.PREVIEW_READY:
            raise RuntimeError(
                "[ERROR] compute_preview did not return PREVIEW_READY; got %r"
                % (state,)
            )
        _dump_plan_composition(plan)

        if preview_only:
            # Principle III: Preview writes nothing, so there is nothing to
            # flush and no report to build. The finally block still closes
            # both handles.
            return plan, None

        report = api.execute_move(context, plan)
        if report_path is not None:
            _write_report_snapshot(report, report_path)
        return plan, report
    finally:
        # The harness IS the host here: on the plain path FLEx only persists
        # writes on CloseProject() (in production gramtrans._run_gui does it),
        # so we close the target to flush before any reopen/count. On the
        # custom-field path execute_move has ALREADY persisted schema+values
        # via in-session checkpoints. The watcher labels a co-held hang in
        # the log after the deadline (it cannot abort the call -- LCM thread
        # affinity forbids off-thread closes); a raised close error is
        # warning-grade here.
        # T045b/FR-108: the bare excepts stay -- a close failure must not
        # discard a transfer that succeeded -- but when an oplog is supplied
        # the failure is RECORDED before it is swallowed, instead of going
        # down with the exception. `oplog.watch` re-raises, so the except
        # clauses below still do exactly what they did.
        if context is not None:
            try:
                if oplog is not None:
                    with oplog.watch("CloseProject(target, watchdog)",
                                     target_name, kind="close"):
                        api._close_project_watchdog(
                            context.target_handle,
                            api._SCHEMA_CLOSE_TIMEOUT_S,
                            "harness target handle",
                        )
                else:
                    api._close_project_watchdog(
                        context.target_handle,
                        api._SCHEMA_CLOSE_TIMEOUT_S,
                        "harness target handle",
                    )
            except Exception as exc:  # noqa: BLE001
                print(f"[WARN] target CloseProject failed/timed out: {exc}")
        try:
            if oplog is not None:
                with oplog.watch("CloseProject(source)", source_name,
                                 kind="close"):
                    source_handle.CloseProject()
            else:
                source_handle.CloseProject()
        except Exception:  # noqa: BLE001
            pass


# ---------------------------------------------------------------------------
# Persistence-proof inventory counts
# ---------------------------------------------------------------------------

# (label, accessor-chain) pairs. Each accessor chain is applied against the
# open flexicon project; a chain that raises / is absent is skipped (defensive).
# These are intentionally cheap, top-level owning collections that a full
# transfer is expected to grow.
_COUNT_ACCESSORS = (
    ("pos", lambda p: p.lp.PartsOfSpeechOA.PossibilitiesOS.Count),
    ("phonemes", lambda p: p.lp.PhonologicalDataOA.PhonemeSetsOS[0].PhonemesOC.Count),
    ("entries", lambda p: p.lexicon.LexiconNumberOfEntries()),
)


def reopen_and_count(target_name: str) -> dict:
    """Reopen ``target_name`` fresh (read-only) and return inventory counts.

    Returns a dict of ``{label: int}`` for each accessor that resolves without
    error. A missing / renamed accessor is silently omitted so the harness
    survives flexicon API drift. The project is always closed before returning.
    """
    from flexicon import FLExProject  # lazy

    _ensure_flex_initialized()
    proj = FLExProject()
    try:
        proj.OpenProject(projectName=target_name, writeEnabled=False)
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(
            "[ERROR] Could not reopen target %r for counting: %s"
            % (target_name, exc)
        ) from exc

    counts: dict = {}
    try:
        for label, accessor in _COUNT_ACCESSORS:
            try:
                value = accessor(proj)
            except Exception:  # noqa: BLE001 -- accessor absent / shape differs
                continue
            try:
                counts[label] = int(value)
            except (TypeError, ValueError):
                continue
    finally:
        try:
            proj.CloseProject()
        except Exception:  # noqa: BLE001
            pass
    return counts


def total_count(counts: dict) -> int:
    """Sum of all inventory counts in a ``reopen_and_count`` result."""
    return sum(counts.values())
