"""One Preview/Move narration seam (issue #286).

The same plan used to be narrated through two channels callers stitched
by hand: channel A, the report (``RunReport`` -> ``render_text_summary``),
and channel B, the Preview-only extra lines
(``preview.render_preview_extra_lines`` behind the #164 safe wrapper).
CLI, wizard and stats panel each composed them differently, Move got
only channel A, and the GUI stats panel never rendered dropped or
relocated items at all (CLI text only).

This module is the one place that turns a plan and/or a report into
operator text, section by section, so callers stop stitching:

- ``summary_lines``    -- ``report.render_text_summary`` (includes the
  dropped + relocated sections, byte-identical to before).
- ``extra_lines``      -- the Preview extra sections (reversals, config
  views, reference decisions, Deferred Links as its own section per
  #282 decision 11, overwrite deletions, ...), rendered under the #164
  safe-wrapper contract: a renderer bug degrades to no extra lines plus
  a ``warning``, never an aborted Preview/Move.
- ``dropped_lines`` / ``relocated_lines`` -- the same sections the
  summary embeds, standalone, for surfaces that render their own
  layout (the GUI stats panel).

Relocation classification stays where #169 put it (report build); this
module only renders. Preview therefore still does not predict
relocations -- that remains a named remainder on #286, not a silent
change of the #169 ruling.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Tuple

if __package__:
    from .report import (
        render_dropped_lines,
        render_relocated_lines,
        render_text_summary,
    )
else:
    from report import (  # type: ignore
        render_dropped_lines,
        render_relocated_lines,
        render_text_summary,
    )


@dataclass(frozen=True)
class Narration:
    """Operator text for one plan/report, by section. Callers render the
    sections their surface has room for; composition lives here."""

    summary_lines: Tuple[str, ...] = ()
    extra_lines: Tuple[str, ...] = ()
    warning: str = ""
    dropped_lines: Tuple[str, ...] = ()
    relocated_lines: Tuple[str, ...] = ()

    @property
    def preview_detail_lines(self) -> Tuple[str, ...]:
        """GUI form: extra lines with a trailing ``[WARN]`` line when the
        extra-lines renderer failed (issue #164)."""
        return self.extra_lines + (
            ("[WARN] " + self.warning,) if self.warning else ())


def _default_extra_renderer():
    if __package__:
        from .preview import render_preview_extra_lines
    else:
        from preview import render_preview_extra_lines  # type: ignore
    return render_preview_extra_lines


def safe_extra_lines(plan, render=None) -> Tuple[Tuple[str, ...], str]:
    """Issue #164 (Principle I): run the Preview extra-lines renderer
    without letting a renderer bug abort the Preview -- and, on the
    module paths, the Move that follows it.

    Returns ``(lines, warning)``: the renderer's output (``()`` on
    failure) and ``""`` on success, else one line naming the failure for
    the caller to surface. ``render`` defaults to
    ``preview.render_preview_extra_lines``; callers pass their own
    module-level name so a patched renderer is honoured."""
    renderer = render if render is not None else _default_extra_renderer()
    try:
        return tuple(renderer(plan)), ""
    except Exception as exc:  # noqa: BLE001 - boundary: report, don't abort
        return (), (f"Preview detail lines could not be rendered "
                    f"({type(exc).__name__}: {exc}); the preview above is "
                    f"incomplete.")


def preview_detail_lines(plan, render=None) -> Tuple[str, ...]:
    """Extra lines with trailing ``[WARN]`` on renderer failure (#164)."""
    lines, warning = safe_extra_lines(plan, render)
    return lines + (("[WARN] " + warning,) if warning else ())


def narrate(plan=None, report=None, render_extra=None) -> Narration:
    """Compose every narration section for a plan and/or report.

    Either argument may be omitted: Preview surfaces pass both (plan for
    the extra sections, report for the summary), Move surfaces pass the
    report, the CLI Preview passes the plan before a report exists.
    ``render_extra`` is the caller's extra-lines renderer name (patched
    renderer honoured, #164); defaults to
    ``preview.render_preview_extra_lines``."""
    extra_lines: Tuple[str, ...] = ()
    warning = ""
    if plan is not None:
        extra_lines, warning = safe_extra_lines(plan, render_extra)
    if report is None:
        return Narration(extra_lines=extra_lines, warning=warning)
    return Narration(
        summary_lines=tuple(render_text_summary(report)),
        extra_lines=extra_lines,
        warning=warning,
        dropped_lines=render_dropped_lines(report),
        relocated_lines=render_relocated_lines(report),
    )
