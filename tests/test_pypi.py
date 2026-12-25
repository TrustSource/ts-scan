"""PyPI scanner: dependencies are resolved with pip, never read from the environment of ts-scan."""
import shutil
import subprocess

from email.message import Message
from pathlib import Path

import pytest
from click.testing import CliRunner

import ts_scan.cli.scan  # registers the 'scan' command
from ts_scan.pm import DependencyResolutionError, pypi
from ts_scan.pm.pypi import PypiScanner, _JsonMetadata, _active_requirements, _parse_requirements

REPORT = Path(__file__).parent / 'fixtures' / 'pip_report.json'


def _meta(name, version, *requires, **fields):
    return _JsonMetadata({'name': name, 'version': version, 'requires_dist': list(requires), **fields})


def _names(reqs):
    return [(r.name, sorted(r.extras)) for r in reqs]


def _keys(dep):
    return [d.key for d in dep.dependencies]


def _find(dep, key):
    stack = [dep]
    while stack:
        d = stack.pop()
        if d.key == key:
            return d
        stack.extend(d.dependencies)
    return None


def _lics(dep):
    return [lic.name for lic in dep.licenses]


@pytest.fixture(autouse=True)
def no_license_text_analysis(monkeypatch):
    # The text analysis needs the optional 'analyse' extra; license names are taken as they are declared
    monkeypatch.setattr(pypi, 'get_license_from_text', lambda *args, **kwargs: None)


@pytest.fixture
def scan_with(monkeypatch, tmp_path):
    """Scans a project with the given root metadata against the given pip resolution."""

    def _scan(root, resolved, **options):
        monkeypatch.setattr(PypiScanner, '_resolve',
                            lambda self, path: ({pypi.canonicalize_name(m.get('Name')): m for m in resolved}, root))
        return PypiScanner(**options).scan(tmp_path)[0].dependencies[0]

    return _scan


@pytest.fixture
def fake_pip(monkeypatch):
    """Replaces the pip call: records arguments and environment, then copies a stored report or fails."""
    calls, envs = [], []

    def _install(report=REPORT, stderr=None, error=None):
        def _exec(self, *args, **kwargs):
            calls.append(list(args))
            envs.append(kwargs.get('env'))
            if error is not None:
                raise error
            if stderr is not None:
                raise subprocess.CalledProcessError(1, ['python', *args], stderr=stderr)
            shutil.copy(report, args[list(args).index('--report') + 1])

        monkeypatch.setattr(PypiScanner, '_exec', _exec)
        return calls

    _install.envs = envs
    return _install


@pytest.fixture
def declared_metadata(monkeypatch):
    """Metadata of the project as the build backend reports it (used when pip cannot resolve)"""
    msg = Message()
    msg['Name'] = 'My_App'
    msg['Version'] = '1.0'
    for req in ('Expr-Pkg>=1.0', 'field-pkg', 'winonly; sys_platform == "win32-nonexistent"',
                'pytest; extra == "dev"'):
        msg['Requires-Dist'] = req
    monkeypatch.setattr(pypi, '_project_wheel_metadata', lambda path: msg)
    return msg


# -- requirement selection ---------------------------------------------------------------------------------------

def test_active_requirements_skip_extras_that_are_not_requested():
    reqs = _parse_requirements(['zipp>=3.20', 'pytest>=6; extra == "test"', 'sphinx-lint; extra == "doc"'])

    assert _names(_active_requirements(reqs, set())) == [('zipp', [])]
    assert _names(_active_requirements(reqs, {'doc'})) == [('zipp', []), ('sphinx-lint', [])]


def test_active_requirements_evaluate_environment_markers():
    reqs = _parse_requirements([
        'importlib-metadata; python_version < "3.8"',
        'colorama; sys_platform == "nonexistent-platform"',
        'tomli; python_version >= "3.0"',
    ])

    assert _names(_active_requirements(reqs, set())) == [('tomli', [])]


def test_active_requirements_merge_repeated_requirements():
    reqs = _parse_requirements(['foo', 'foo[bar]; extra == "all"'])

    assert _names(_active_requirements(reqs, {'all'})) == [('foo', ['bar'])]
    # The parsed requirements are not modified
    assert _names(reqs) == [('foo', []), ('foo', ['bar'])]


def test_json_metadata_offers_the_package_metadata_interface():
    metadata = _JsonMetadata({'name': 'a', 'project_url': ['Source, https://x'], 'license_file': ['LICENSE']})

    assert metadata.get('Name') == 'a'
    assert metadata.get('Project-URL') == 'Source, https://x'
    assert metadata.get_all('Project-URL', []) == ['Source, https://x']
    assert metadata.get_all('License-File', []) == ['LICENSE']
    assert metadata.get_all('Requires-Dist', []) == []
    assert metadata.get('Summary', '') == ''


# -- graph built from the resolution -----------------------------------------------------------------------------

def test_scan_reports_resolved_versions_and_skips_optional_extras(scan_with):
    root = _meta('my-app', '1.0', 'click>=8.1', 'packageurl-python>=0.15', 'pytest; extra == "dev"')
    resolved = [
        _meta('click', '8.5.1', 'colorama; platform_system == "nonexistent"', 'importlib-metadata; python_version < "3.8"'),
        _meta('packageurl-python', '0.17.6', 'setuptools; extra == "build"', 'sqlalchemy>=2; extra == "sqlalchemy"'),
    ]

    dep = scan_with(root, resolved)

    assert _keys(dep) == ['pypi:click', 'pypi:packageurl-python']
    # Versions come from the resolution, not from the environment ts-scan runs in
    assert [d.versions for d in dep.dependencies] == [['8.5.1'], ['0.17.6']]
    assert all(not d.dependencies for d in dep.dependencies)


def test_scan_follows_requested_extras(scan_with):
    root = _meta('my-app', '1.0', 'foo[speedups]', 'pytest; extra == "dev"')
    resolved = [
        _meta('foo', '2.0', 'bar; extra == "speedups"', 'baz; extra == "docs"'),
        _meta('bar', '3.0'),
        _meta('pytest', '9.0', 'pluggy'),
        _meta('pluggy', '1.6'),
    ]

    dep = scan_with(root, resolved, extras=('dev',))

    assert _keys(dep) == ['pypi:foo', 'pypi:pytest']
    assert _keys(dep.dependencies[0]) == ['pypi:bar']
    assert _keys(dep.dependencies[1]) == ['pypi:pluggy']


def test_scan_extras_option_accepts_comma_separated_values():
    assert PypiScanner(extras=('dev, Test', 'docs')).extras == {'dev', 'test', 'docs'}


def test_extras_are_offered_as_a_command_line_option():
    assert PypiScanner.options()['extras']['multiple'] is True


def test_scan_expands_each_package_once_and_stops_at_cycles(scan_with):
    root = _meta('my-app', '1.0', 'a', 'b')
    resolved = [
        _meta('a', '1.0', 'shared'),
        _meta('b', '1.0', 'shared', 'b'),
        _meta('shared', '1.0', 'leaf'),
        _meta('leaf', '1.0'),
    ]

    dep = scan_with(root, resolved)
    a, b = dep.dependencies

    assert _keys(a) == ['pypi:shared']
    assert _keys(a.dependencies[0]) == ['pypi:leaf']
    assert _keys(b) == ['pypi:shared', 'pypi:b']
    assert [(d.versions, d.dependencies) for d in b.dependencies] == [(['1.0'], []), (['1.0'], [])]


def test_scan_follows_extras_requested_by_a_later_occurrence(scan_with):
    root = _meta('my-app', '1.0', 'a', 'foo[speedups]')
    resolved = [
        _meta('a', '1.0', 'foo'),
        _meta('foo', '2.0', 'common', 'bar; extra == "speedups"'),
        _meta('common', '1.0'),
        _meta('bar', '3.0'),
    ]

    dep = scan_with(root, resolved)

    assert _keys(dep.dependencies[0].dependencies[0]) == ['pypi:common']
    assert _keys(dep.dependencies[1]) == ['pypi:bar']


def test_scan_keeps_the_component_key_format_of_1_10(scan_with):
    # 'pypi:' + lower-case name as declared; no PEP 503 rewrite of '_' and '.' in the keys
    root = _meta('My_App', '1.0', 'Importlib_Metadata', 'jaraco.functools')
    resolved = [
        _meta('importlib_metadata', '8.7.0'),
        _meta('jaraco.functools', '4.4.0'),
    ]

    dep = scan_with(root, resolved)

    assert dep.key == 'pypi:my_app'
    assert _keys(dep) == ['pypi:importlib_metadata', 'pypi:jaraco.functools']
    assert [d.name for d in dep.dependencies] == ['importlib_metadata', 'jaraco.functools']


def test_scan_finds_resolved_packages_independent_of_the_spelling(scan_with):
    # Lookups in the resolution are normalized; the key is built from the name in the metadata as in 1.10
    root = _meta('my-app', '1.0', 'Importlib.Metadata')

    dep = scan_with(root, [_meta('importlib_metadata', '8.7.0')])

    assert [(d.key, d.versions) for d in dep.dependencies] == [('pypi:importlib_metadata', ['8.7.0'])]


def test_scan_reports_unresolved_requirements_without_version(scan_with):
    dep = scan_with(_meta('my-app', '1.0', 'missing-pkg'), [])

    assert _keys(dep) == ['pypi:missing-pkg']
    assert dep.dependencies[0].versions == []


def test_scan_ignores_installed_files_of_a_different_version(scan_with):
    # 'click' is installed in the test environment, but in another version than resolved
    dep = scan_with(_meta('my-app', '1.0', 'click'), [_meta('click', '0.0.1')])

    click = dep.dependencies[0]
    assert click.versions == ['0.0.1']
    assert click.package_files == []
    assert click.license_file is None


# -- stored pip report: versions and licenses ------------------------------------------------------------------

def test_scan_of_a_stored_pip_report_gives_versions_and_licenses(fake_pip, tmp_path):
    calls = fake_pip()

    dep = PypiScanner().scan(tmp_path)[0].dependencies[0]

    assert (dep.key, dep.versions) == ('pypi:my_app', ['1.0'])
    # winonly (marker) and pytest (extra not requested) are not followed
    assert _keys(dep) == ['pypi:expr-pkg', 'pypi:field-pkg', 'pypi:classifier-pkg']
    assert [d.versions for d in dep.dependencies] == [['1.4.0'], ['0.9.0'], ['2.3.1']]

    expr, field, classifier = dep.dependencies
    # License expression wins over the license field and the classifiers
    assert _lics(expr) == ['Apache-2.0 OR MIT']
    # A short license field wins over the classifiers
    assert _lics(field) == ['BSD-3-Clause']
    # Only a classifier is declared: it is the last source
    assert _lics(classifier) == ['Apache Software License']

    # Transitive packages of the resolution, the marker of colorama is not met
    assert _keys(expr) == ['pypi:transitive-pkg']
    assert expr.dependencies[0].versions == ['0.7.0']
    # A classifier without a license name gives no license
    assert _lics(expr.dependencies[0]) == []

    assert calls[0][:4] == ['-m', 'pip', 'install', str(tmp_path.resolve())]
    assert {'--dry-run', '--ignore-installed', '--report'} <= set(calls[0])


def test_scan_of_a_stored_pip_report_follows_requested_extras(fake_pip, tmp_path):
    calls = fake_pip()

    dep = PypiScanner(extras=('dev',)).scan(tmp_path)[0].dependencies[0]

    assert 'pypi:pytest' in _keys(dep)
    assert _find(dep, 'pypi:pytest').versions == ['9.0.0']
    assert calls[0][3] == f'{tmp_path.resolve()}[dev]'


def test_classifier_licenses_cover_several_and_unusable_classifiers(scan_with):
    root = _meta('my-app', '1.0', 'a', 'b', 'c')
    resolved = [
        _meta('a', '1', classifier=['License :: OSI Approved :: MIT License',
                                    'License :: OSI Approved :: Apache Software License']),
        _meta('b', '1', classifier=['License :: OSI Approved']),
        _meta('c', '1', classifier=['Programming Language :: Python']),
    ]

    a, b, c = scan_with(root, resolved).dependencies

    assert _lics(a) == ['MIT License', 'Apache Software License']
    assert _lics(b) == _lics(c) == []


def test_pip_inherits_the_index_configuration_from_its_environment(fake_pip, tmp_path):
    fake_pip()

    PypiScanner().scan(tmp_path)

    # No index options: pip reads PIP_INDEX_URL and pip.conf on its own
    assert fake_pip.envs[0] is None or 'PIP_INDEX_URL' not in (fake_pip.envs[0] or {})


def test_pip_is_called_with_a_timeout_and_without_forwarded_arguments(monkeypatch, tmp_path):
    seen = {}

    def _exec(self, *args, **kwargs):
        seen.update(kwargs)
        shutil.copy(REPORT, args[list(args).index('--report') + 1])

    monkeypatch.setattr(PypiScanner, '_exec', _exec)
    PypiScanner().scan(tmp_path)

    assert seen['timeout'] == pypi.PIP_TIMEOUT_SECONDS == 600
    assert seen['forward_args'] is False


# -- no resolution: warning, direct dependencies without versions, no abort ----------------------------------

def test_scan_without_resolution_lists_direct_dependencies_without_versions(fake_pip, declared_metadata, tmp_path):
    fake_pip(stderr='ERROR: No matching distribution found for expr-pkg>=1.0\n')

    dep = PypiScanner().scan(tmp_path)[0].dependencies[0]

    assert (dep.key, dep.versions) == ('pypi:my_app', ['1.0'])
    assert _keys(dep) == ['pypi:expr-pkg', 'pypi:field-pkg']
    assert [(d.versions, d.dependencies) for d in dep.dependencies] == [([], []), ([], [])]


@pytest.mark.parametrize('failure', [
    {'stderr': 'ERROR: No matching distribution found for click\n'},
    {'error': subprocess.TimeoutExpired(['python'], 600)},
    {'error': OSError('cannot write')},
])
def test_scan_command_without_resolution_warns_and_exits_with_0(fake_pip, declared_metadata, monkeypatch,
                                                                tmp_path, failure):
    from ts_scan.cli import cli

    monkeypatch.setenv('HOME', str(tmp_path / 'home'))
    monkeypatch.setenv('PIP_INDEX_URL', 'https://ci:s3cr3t@nexus.example.com/simple')
    fake_pip(**failure)

    project = tmp_path / 'project'
    project.mkdir()
    (project / 'pyproject.toml').write_text('[project]\nname = "my-app"\n')
    out = tmp_path / 'scan.json'

    result = CliRunner().invoke(cli, ['scan', '-o', str(out), str(project)])

    assert result.exit_code == 0, result.output
    text = ' '.join(result.output.split())
    assert 'PIP_INDEX_URL' in text
    assert 's3cr3t' not in text
    written = out.read_text()
    assert 'pypi:expr-pkg' in written and 'pypi:field-pkg' in written
    assert 'winonly' not in written


def test_warning_names_the_reason_and_hides_credentials(fake_pip, declared_metadata, monkeypatch, tmp_path):
    warnings = []
    monkeypatch.setattr(pypi, '_warn', warnings.append)
    fake_pip(stderr='WARNING: Retrying\n'
                    'ERROR: 401 Client Error for url: https://ci:s3cr3t@nexus.example.com/simple/click/\n'
                    'ERROR: No matching distribution found for click>=8.1\n')

    PypiScanner().scan(tmp_path)

    text = ' '.join(warnings)
    assert 'No matching distribution found for click>=8.1' in text
    assert 'https://***@nexus.example.com/simple/click/' in text
    assert 'PIP_INDEX_URL' in text
    assert 's3cr3t' not in text


def test_warning_names_a_timeout(fake_pip, declared_metadata, monkeypatch, tmp_path):
    warnings = []
    monkeypatch.setattr(pypi, '_warn', warnings.append)
    fake_pip(error=subprocess.TimeoutExpired(['python'], pypi.PIP_TIMEOUT_SECONDS))

    PypiScanner().scan(tmp_path)

    assert f'did not finish within {pypi.PIP_TIMEOUT_SECONDS} seconds' in ' '.join(warnings)


def test_warning_names_a_report_without_the_project(fake_pip, declared_metadata, monkeypatch, tmp_path):
    warnings = []
    monkeypatch.setattr(pypi, '_warn', warnings.append)
    report = tmp_path / 'empty.json'
    report.write_text('{"version": "1", "install": []}')
    fake_pip(report=report)

    dep = PypiScanner().scan(tmp_path)[0].dependencies[0]

    assert 'did not report the project' in ' '.join(warnings)
    assert _keys(dep) == ['pypi:expr-pkg', 'pypi:field-pkg']


def test_resolution_error_is_raised_by_the_resolver_itself(fake_pip, tmp_path):
    fake_pip(stderr='ERROR: boom\n')

    with pytest.raises(DependencyResolutionError, match='boom'):
        PypiScanner()._resolve(tmp_path)


def test_redact_url_hides_credentials():
    assert pypi._redact_url('https://user:pw@host:8443/simple') == 'https://***@host:8443/simple'
    assert pypi._redact_url('https://token@host/simple') == 'https://***@host/simple'
    assert pypi._redact_url('https://host/simple') == 'https://host/simple'


def test_redact_urls_hides_credentials_with_and_without_scheme():
    assert pypi._redact_urls('ERROR: 401 for https://user:pw@host/simple') == 'ERROR: 401 for https://***@host/simple'
    assert pypi._redact_urls('proxy error: user:pw@proxy.example.com:3128 refused') == \
        'proxy error: ***@proxy.example.com:3128 refused'
    assert pypi._redact_urls("cannot reach 'ci:s3cr3t@nexus.example.com'") == "cannot reach '***@nexus.example.com'"


def test_redact_urls_keeps_text_without_credentials_readable():
    assert pypi._redact_urls('git@github.com:org/repo.git') == 'git@github.com:org/repo.git'
    assert pypi._redact_urls('ERROR: No matching distribution found for click>=8.1') == \
        'ERROR: No matching distribution found for click>=8.1'
    assert pypi._redact_urls('contact: admin@example.com') == 'contact: admin@example.com'


def test_project_settings_are_not_read_by_the_scan_command():
    # The handling of tsproject.toml is unchanged in 1.x: no index options, no new rules
    assert set(PypiScanner.options()) == {'ignore', 'extras'}
