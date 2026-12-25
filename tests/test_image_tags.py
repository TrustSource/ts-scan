"""Tests for tools/image_tags.py, the Docker image tag policy (issue #45)."""
import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / 'tools' / 'image_tags.py'

_spec = importlib.util.spec_from_file_location('image_tags', SCRIPT)
image_tags = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(image_tags)

compute_tags = image_tags.compute_tags
ValidationError = image_tags.ValidationError

ALL_V1 = ['1.0.0', '1.9.0', '1.9.1', '1.10.0']


def tags(release, existing, latest_major):
    return compute_tags(release, existing, latest_major)


def test_highest_release_gets_all_floating_tags_and_latest():
    assert tags('1.10.0', ALL_V1, '1') == ['1.10.0', '1.10', '1', 'latest']


def test_new_major_is_not_latest_while_latest_major_is_1():
    assert tags('2.0.0', ALL_V1, '1') == ['2.0.0', '2.0', '2']


def test_patch_of_old_major_still_moves_latest():
    existing = ALL_V1 + ['2.0.0']
    assert tags('1.10.1', existing, '1') == ['1.10.1', '1.10', '1', 'latest']


def test_older_minor_gets_minor_tag_but_not_major_or_latest():
    existing = ALL_V1 + ['1.9.2']
    assert tags('1.9.2', existing, '1') == ['1.9.2', '1.9']


def test_older_patch_gets_only_full_version():
    existing = ALL_V1 + ['1.9.2']
    assert tags('1.9.1', existing, '1') == ['1.9.1']


def test_latest_major_2_gives_latest_for_2_0_0():
    result = tags('2.0.0', ALL_V1 + ['2.0.0'], '2')
    assert result == ['2.0.0', '2.0', '2', 'latest']


def test_release_tag_need_not_be_in_existing_list():
    assert tags('1.10.0', ['1.9.0'], '1') == ['1.10.0', '1.10', '1', 'latest']
    assert tags('1.10.0', [], '1') == ['1.10.0', '1.10', '1', 'latest']


def test_release_tag_in_existing_list_does_not_change_result():
    assert tags('1.10.0', ['1.10.0'], '1') == ['1.10.0', '1.10', '1', 'latest']


def test_comparison_is_numeric_not_lexicographic():
    # 1.9.0 > 1.10.0 lexicographically, but not numerically.
    assert tags('1.9.0', ['1.10.0'], '1') == ['1.9.0', '1.9']
    assert tags('1.10.0', ['1.9.0'], '1') == ['1.10.0', '1.10', '1', 'latest']
    assert tags('1.0.9', ['1.0.10'], '1') == ['1.0.9']


def test_result_is_independent_of_existing_order_and_duplicates():
    a = tags('1.10.1', ['2.0.0', '1.10.0', '1.9.0'], '1')
    b = tags('1.10.1', ['1.9.0', '1.10.0', '2.0.0', '2.0.0', '1.9.0'], '1')
    assert a == b == ['1.10.1', '1.10', '1', 'latest']


def test_other_majors_do_not_influence_the_result():
    assert tags('1.2.3', ['2.0.0', '3.1.0', '0.9.9'], '1') == [
        '1.2.3', '1.2', '1', 'latest']


def test_equal_to_latest_major_but_lower_than_existing_in_that_major():
    existing = ['1.10.0', '1.10.1']
    assert tags('1.10.0', existing, '1') == ['1.10.0']


def test_existing_tags_that_are_not_release_tags_are_ignored():
    existing = ['v9.9.9', '2.0.0-rc1', 'nightly', '', '1.0', '1.0.0.0', '1.10.0']
    assert tags('1.10.0', existing, '1') == ['1.10.0', '1.10', '1', 'latest']


@pytest.mark.parametrize('bad', [
    '2.0.0-rc1', 'v2.0.0', '2.0', '2', '', '2.0.', '.2.0', '2..0',
    '2.0.0\n', ' 2.0.0', '2.0.0 ', '2.0.0+build', '-1.0.0', '1.0.x',
    '٢.0.0',  # Arabic-Indic digit: not [0-9]
    '1.0.0; echo hi', '$(id)',
])
def test_invalid_release_tag_is_rejected(bad):
    with pytest.raises(ValidationError):
        compute_tags(bad, [], '1')


@pytest.mark.parametrize('bad', [
    '', '-1', 'abc', '1.0', '+1', ' 1', '1 ', '1\n', '1.5', '١', 'one',
])
def test_invalid_latest_major_is_rejected(bad):
    with pytest.raises(ValidationError):
        compute_tags('1.0.0', [], bad)


def test_latest_major_zero_is_valid():
    assert tags('0.3.1', ['0.3.0'], '0') == ['0.3.1', '0.3', '0', 'latest']


def run_cli(*args, stdin=''):
    return subprocess.run(
        [sys.executable, '-I', str(SCRIPT), *args],
        input=stdin, capture_output=True, text=True, check=False)


def test_cli_prints_one_prefixed_tag_per_line():
    r = run_cli('--release-tag', '1.10.0', '--latest-major', '1',
                '--repository', 'trustsource/ts-scan',
                stdin='1.9.0\n1.10.0\n')
    assert r.returncode == 0, r.stderr
    assert r.stdout.splitlines() == [
        'trustsource/ts-scan:1.10.0',
        'trustsource/ts-scan:1.10',
        'trustsource/ts-scan:1',
        'trustsource/ts-scan:latest',
    ]


def test_cli_reads_existing_tags_from_stdin_and_ignores_blank_lines():
    r = run_cli('--release-tag', '2.0.0', '--latest-major', '1',
                '--repository', 'trustsource/ts-scan',
                stdin='\n1.10.0\n\n')
    assert r.returncode == 0, r.stderr
    assert r.stdout.splitlines() == [
        'trustsource/ts-scan:2.0.0',
        'trustsource/ts-scan:2.0',
        'trustsource/ts-scan:2',
    ]


@pytest.mark.parametrize('release,latest', [
    ('2.0.0-rc1', '1'), ('v2.0.0', '1'), ('2.0', '1'), ('', '1'),
    ('2.0.0', ''), ('2.0.0', '-1'), ('2.0.0', 'x'),
])
def test_cli_rejects_invalid_input_with_nonzero_exit_and_no_output(release, latest):
    r = run_cli('--release-tag', release, '--latest-major', latest,
                '--repository', 'trustsource/ts-scan')
    assert r.returncode != 0
    assert r.stdout == ''
    assert r.stderr.strip() != ''


@pytest.mark.parametrize('repo', ['', 'Trust Source/x', 'a/b;rm', '-x/y', 'a/b\nc'])
def test_cli_rejects_invalid_repository(repo):
    r = run_cli('--release-tag', '1.0.0', '--latest-major', '1',
                '--repository', repo)
    assert r.returncode != 0
    assert r.stdout == ''


def test_cli_requires_all_arguments():
    r = run_cli('--release-tag', '1.0.0')
    assert r.returncode != 0
    assert r.stdout == ''
