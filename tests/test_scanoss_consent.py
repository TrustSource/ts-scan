"""Consent before fingerprints of the scanned code are sent to SCANOSS (#48).

No test needs a network, a terminal, ts-deepscan or SCANOSS: both are replaced by fakes.
"""
import sys
import types

import click
import pytest
from click.testing import CliRunner

from ts_scan.analyse import consent
from ts_scan.cli import cli
from ts_scan.cli import analyse as analyse_cli
from ts_scan.pm.generic import GenericScanner

WFP = '--include-scanoss-wfp'


@pytest.fixture(autouse=True)
def _reset(monkeypatch):
    monkeypatch.delenv('TS_SILENT', raising=False)
    consent.reset()
    yield
    consent.reset()


@pytest.fixture
def terminal(monkeypatch):
    """Simulates a terminal; returns the list of questions asked and lets a test set the answer."""
    state = types.SimpleNamespace(asked=[], answer=False)
    monkeypatch.setattr(consent, 'has_terminal', lambda: True)

    def confirm(text, **kwargs):
        state.asked.append(text)
        assert kwargs.get('default') is False, 'the question must default to no'
        return state.answer

    monkeypatch.setattr(click, 'confirm', confirm)
    return state


@pytest.fixture
def no_terminal(monkeypatch):
    monkeypatch.setattr(consent, 'has_terminal', lambda: False)
    monkeypatch.setattr(click, 'confirm', lambda *a, **k: pytest.fail('must not ask without a terminal'))


@pytest.fixture
def fakes(monkeypatch):
    """Replaces DeepScan and SCANOSS; records how they were called."""
    calls = types.SimpleNamespace(ds_args=[], scanoss=0)

    def analyse_path_with_ds(path, ds_args):
        calls.ds_args.append(list(ds_args))
        return types.SimpleNamespace(summary={'links': {}})

    def scanoss_analyse(scan, api_key):
        calls.scanoss += 1

    fake_scanoss = types.ModuleType('ts_scan.analyse.scanoss')
    fake_scanoss.analyse_scan = scanoss_analyse
    monkeypatch.setitem(sys.modules, 'ts_scan.analyse.scanoss', fake_scanoss)
    monkeypatch.setattr('ts_scan.analyse.deepscan.analyse_path_with_ds', analyse_path_with_ds)
    monkeypatch.setattr(analyse_cli, 'analyse_path_with_ds', analyse_path_with_ds)
    monkeypatch.setattr(analyse_cli, 'require_deepscan', lambda: None)
    monkeypatch.setattr(analyse_cli, 'output_scans', lambda scans, out: None)
    return calls


def _silent_context(args):
    return cli.make_context('ts-scan', args)


# --- the decision -------------------------------------------------------------------------------

def test_silent_flag_agrees_without_asking(no_terminal):
    with _silent_context(['--silent', '--profile', 'default']):
        assert consent.confirm_scanoss_fingerprints() is True


def test_ts_silent_env_agrees_without_asking(monkeypatch, no_terminal):
    monkeypatch.setenv('TS_SILENT', '1')
    with _silent_context(['--profile', 'default']):
        assert consent.is_silent() is True
        assert consent.confirm_scanoss_fingerprints() is True


def test_not_silent_by_default(no_terminal):
    with _silent_context(['--profile', 'default']):
        assert consent.is_silent() is False


def test_no_terminal_declines_and_warns(no_terminal, capsys):
    assert consent.confirm_scanoss_fingerprints() is False
    out = capsys.readouterr().out
    assert '--silent' in out and '--disable-scanoss' in out


@pytest.mark.parametrize('answer', [True, False])
def test_terminal_asks_once_per_run(terminal, answer):
    terminal.answer = answer
    assert consent.confirm_scanoss_fingerprints() is answer
    assert consent.confirm_scanoss_fingerprints() is answer
    assert len(terminal.asked) == 1


# --- analyse and the generic scanner use that one decision -----------------------------------------

def test_analyse_without_terminal_skips_scanoss(tmp_path, fakes, no_terminal):
    result = CliRunner().invoke(analyse_cli.analyse_scan, [str(tmp_path)])

    assert result.exit_code == 0, result.output
    assert fakes.scanoss == 0
    assert fakes.ds_args == [[]]
    assert '--silent' in result.output and '--disable-scanoss' in result.output


def test_analyse_declined_drops_a_wfp_option_given_by_the_user(tmp_path, fakes, terminal):
    result = CliRunner().invoke(analyse_cli.analyse_scan, [str(tmp_path), '--Xdeepscan', WFP])

    assert result.exit_code == 0, result.output
    assert fakes.scanoss == 0
    assert all(WFP not in args for args in fakes.ds_args)


def test_analyse_agreed_sends_fingerprints(tmp_path, fakes, terminal):
    terminal.answer = True
    result = CliRunner().invoke(analyse_cli.analyse_scan, [str(tmp_path)])

    assert result.exit_code == 0, result.output
    assert fakes.scanoss == 1
    assert WFP in fakes.ds_args[0]


def test_analyse_disable_scanoss_does_not_ask(tmp_path, fakes, no_terminal):
    result = CliRunner().invoke(analyse_cli.analyse_scan, [str(tmp_path), '--disable-scanoss'])

    assert result.exit_code == 0, result.output
    assert fakes.scanoss == 0
    assert all(WFP not in args for args in fakes.ds_args)
    assert '--silent' not in result.output


def test_generic_scanner_declined(tmp_path, fakes, terminal):
    GenericScanner().scan(tmp_path)

    assert fakes.scanoss == 0
    assert fakes.ds_args == [[]]


def test_generic_scanner_without_terminal_skips_scanoss(tmp_path, fakes, no_terminal):
    GenericScanner().scan(tmp_path)

    assert fakes.scanoss == 0
    assert fakes.ds_args == [[]]


def test_generic_scanner_silent_sends_fingerprints(tmp_path, fakes, no_terminal):
    with _silent_context(['--silent', '--profile', 'default']):
        GenericScanner().scan(tmp_path)

    assert fakes.scanoss == 1
    assert fakes.ds_args == [[WFP]]


def test_generic_scanner_and_analyse_share_one_question(tmp_path, fakes, terminal):
    terminal.answer = True
    GenericScanner().scan(tmp_path)
    CliRunner().invoke(analyse_cli.analyse_scan, [str(tmp_path)])

    assert len(terminal.asked) == 1
    assert fakes.scanoss == 2


def test_analyse_scan_file_without_deepscan_still_needs_consent(tmp_path, fakes, no_terminal, monkeypatch):
    """A scan read from a file may already carry fingerprints; without consent SCANOSS stays untouched."""
    scan_file = tmp_path / 'scan.json'
    scan_file.write_text('{}')
    monkeypatch.setattr(analyse_cli, 'load_scans_from_file', lambda path, fmt: [types.SimpleNamespace()])

    result = CliRunner().invoke(analyse_cli.analyse_scan, [str(scan_file), '--disable-deepscan'])

    assert result.exit_code == 0, result.output
    assert fakes.scanoss == 0
    assert '--silent' in result.output
