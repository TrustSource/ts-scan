"""Consent for sending code fingerprints to SCANOSS.

Whenever ts-scan queries SCANOSS, winnowing fingerprints (WFP) of the scanned source code leave
the machine. The user has to agree to that, unless ts-scan was started with ``--silent``
(or ``TS_SILENT=1``), which pre-approves it for unattended runs such as CI.

Without a terminal to ask on, and without ``--silent``, the answer is "no": nothing is sent.
"""
import sys
import typing as t

import click

from ..cli import msg

_decision: t.Optional[bool] = None


def has_terminal() -> bool:
    return sys.stdin is not None and sys.stdin.isatty()


def is_silent() -> bool:
    ctx = click.get_current_context(silent=True)
    return bool(ctx and ctx.find_root().params.get('silent'))


def reset() -> None:
    global _decision
    _decision = None


def confirm_scanoss_fingerprints(
        prompt: t.Callable[[], bool] = lambda: click.confirm('Do you agree to send these fingerprints to SCANOSS?',
                                                              default=False)) -> bool:
    """Returns True if code fingerprints may be sent to SCANOSS. The answer is asked once per run."""
    global _decision

    if _decision is not None:
        return _decision

    if is_silent():
        _decision = True
        msg.info('SCANOSS: fingerprints of the scanned code are sent to SCANOSS (--silent)')
    elif not has_terminal():
        _decision = False
        msg.warn('SCANOSS skipped: fingerprints of the scanned code would be sent to SCANOSS and there is '
                 'no terminal to ask for consent. Use --silent to agree in advance, '
                 'or --disable-scanoss to turn SCANOSS off.')
    else:
        msg.warn('SCANOSS identifies open-source snippets by sending fingerprints (hashes) of your source '
                 'code to an external service (scanoss.com). The code itself is not transferred.')
        _decision = prompt()
        if not _decision:
            msg.info('SCANOSS skipped: no fingerprints are sent.')

    return _decision
