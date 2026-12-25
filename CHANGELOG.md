# ts-scan Changelog
All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/) and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Fixes
    * Python packages that declare their license only as trove classifiers (`License :: OSI Approved :: ...`) now get that license; classifiers are the last source after the license expression and the license field, and a license field with the value `UNKNOWN` counts as not set (same behaviour as 1.11.0) (#58)

## [2.0.0] - 2026-12-25

### Breaking Changes
    * The API key and base URL are tool settings: they are taken from the command line, the environment or the user settings file (`~/.ts-scan/config`) only. `api_key` and `base_url` in a project's `tsproject.toml` are ignored with a warning
    * `ts-scan init` no longer accepts `--api-key` and `--base-url`; use the new `ts-scan configure` command instead
    * Options that run programs or write files (`<pm>_executable`, `<pm>_forward`, `output_path`, `node_enableLifecycleScripts`) and values referencing environment variables are ignored with a warning in a project's `tsproject.toml`; pass them on the command line, in the environment or in the user settings file
    * Python scans abort with exit code 2 if the dependencies cannot be resolved, e.g. without access to the package index, instead of reporting incomplete or wrong dependencies
    * PyPI packages are reported under their normalized name (PEP 503), e.g. `pypi:importlib-metadata` instead of `pypi:importlib_metadata`; component keys of such packages change accordingly
    * Python 3.12 or newer is required; Python 3.10 and 3.11 are no longer supported
    * SCANOSS consent: fingerprints (hashes) of the scanned source code are sent to SCANOSS only after you agreed. `ts-scan` asks once per run (default: no), in `analyse` and in the generic scanner of `ts-scan scan`. Without a terminal the answer is no: SCANOSS is skipped with a warning, so unattended `analyse` runs without `--silent` no longer use SCANOSS. Pass the new global option `--silent` (or set `TS_SILENT=1`) to agree in advance, or `--disable-scanoss` to turn SCANOSS off. Earlier 1.x versions send these fingerprints to SCANOSS without asking

### New Features
    * Added `ts-scan configure` to store the API key and base URL in a profile of the user settings file
    * The base URL may now include the API version: `/v2` is appended only if it is missing, so both `https://api.trustsource.io` and `https://api.trustsource.io/v2` work
    * Added dependency scanning for PHP projects managed with Composer
    * Added `--composer:includeDevDependencies` to include Composer development dependencies
    * Added `--composer:includePlatformPackages` to include PHP platform requirements (`php`, `ext-*`, `lib-*`, `composer-*`) together with their well-known licenses
    * Added `--composer:enableMetadataRetrieval` to enrich packages with metadata from Packagist
    * Added dependency scanning for CocoaPods projects (`Podfile.lock`)
    * Added dependency scanning for Swift Package Manager projects (`Package.swift`), ported from the now-retired [ts-spm](https://github.com/TrustSource/ts-spm) plugin
    * Added `--pypi:extras` to include the optional dependencies of selected extras of the scanned Python project
    * Added `--pypi:indexUrl` and `--pypi:extraIndexUrl` to resolve Python dependencies from a company package repository instead of PyPI, also configurable per project in `tsproject.toml`; in tool settings `${VAR}` references are replaced with environment variables, e.g. for credentials from a CI secret; index URLs are passed to pip in the environment and redacted in all messages

### Improvements
    * Resolved Python dependencies with `pip install --dry-run --report`, so that transitive packages are reported with the versions a user of the project would install, instead of the versions installed alongside ts-scan or no version at all (#40)
    * Read the project metadata through pip as well, so that the build backend of the scanned project is taken from the configured package index; the silent fallback to a non-isolated build is removed (#35)
    * Replaced the `shippinglabel` and `build` dependencies with `packaging`
    * Aborted the pip dependency resolution of Python scans after 10 minutes instead of waiting forever on an unreachable package index, and redacted credentials in pip messages also if the URL has no scheme (`user:password@host`)
    * API requests to TrustSource time out after 60 seconds instead of waiting forever; set `TS_REQUEST_TIMEOUT` (seconds) to change the limit. A timeout is reported as an API error
    * Docker image tag policy: each release is published as `trustsource/ts-scan:X.Y.Z` plus the floating tags `X.Y` and `X`, each only if the release is the newest of that line. `latest` is published only for the major version the maintainers have chosen and stays on 1.x until 2.0 becomes the default. Use `trustsource/ts-scan:1` to stay on version 1, or pin `X.Y.Z` or a digest in pipelines; see [Operate ts-scan in a docker container](container.md) (#45)
    * Documentation: corrected the Docker image name to `trustsource/ts-scan` and added `pip install "ts-scan<2"` to stay on version 1 (#45)
    * Added a test workflow running the test suite on Python 3.12, 3.13 and 3.14

### Fixes
    * Stopped following Python requirements of optional extras that were not requested, e.g. documentation and test tools of dependencies such as `sphinx-lint` or `pytest` (#40)
    * Evaluated environment markers of Python requirements, e.g. `python_version < "3.8"` or `platform_system == "Windows"` (#40)
    * Expanded every Python package only once per requested extra and stopped at dependency cycles (#40)
    * Applied the project settings in `tsproject.toml` to `ts-scan scan`; they were only read by commands taking a single path
    * `ts-scan analyse --disable-scanoss` no longer requires SCANOSS to be installed

### Security
    * `ts-scan init` and the default user config are now created readable by the owner only (`0600`)
    * A scanned directory can no longer redirect API calls: a `base_url` in its `tsproject.toml` previously sent the user's API key to an arbitrary endpoint
    * The user settings file is kept owner-only (`0600`) when `ts-scan configure` updates it
    * A scanned directory can no longer make ts-scan run programs, write files or send environment variables to an endpoint of its choice through its `tsproject.toml`
    * Updated all GitHub Actions to current versions without the deprecated Node.js 20 runtime, and replaced the third-party Bandit action, which pulled `actions/upload-artifact@main` unpinned, with a direct Bandit run; all actions are pinned to a full commit SHA, which Dependabot now also keeps up to date

## [1.9.1] - 2026-08-28

### Fixes
    * Continued package-manager scans when dependency resolution produces no lockfile
    * Used NuGet `project.assets.json` as a resolved dependency fallback, including solution scans
    * Handled missing NuGet global-package-path output without failing the scan
    * Added an NLog fallback example and regression coverage

## [1.9.0] - 2026-08-27

### New Features
    * Added `--nuget:separateProjectScans` to create one module scan per project in a NuGet solution

### Improvements
    * Changed the scanner interface to return an iterable of scans, allowing every scanner to produce zero, one, or multiple modules
    * Preserved NuGet solution projects as graph roots and derived module identities from NuGet and MSBuild metadata
    * Added multi-scan handling and regression coverage for analysis, vulnerability checking, conversion, and ordered uploads

### Fixes
    * Improved NuGet project-reference resolution using assets files with project-file fallbacks
    * Preserved exact lockfile-resolved versions and dependency relationships for transitive NuGet packages
    * Prevented vulnerability checks from failing for small or empty scans
    * Prevented SPDX and CycloneDX exports from silently dropping additional scans

## [1.8.0] - 2026-08-17

### New Features
    * Added dependency scanning for Dart and Flutter projects
    * Made in-depth analysis optional through the `analyse` extra, keeping the command visible with installation guidance when unavailable
    * Added a CI/CD guide for failing pipelines when scan-result uploads fail

### Improvements
    * Made the base installation self-contained and moved `ts-deepscan` and SCANOSS into the optional analysis dependency set
    * Added Pyright configuration and corrected typing issues throughout the project
    * Updated security policy links and contact information

### Fixes
    * Fixed NuGet project-reference resolution using project paths and assembly names
    * Preserved actual path casing when locating packages in the global NuGet cache
    * Preferred `dotnet` for SDK-style projects while retaining NuGet CLI support for legacy `packages.config` projects
    * Restored NuGet dependencies into the same persistent cache used for package lookup
    * Installed the complete analysis dependency set in the Docker image

## [1.1.0] - 2025-03-04

### New Features
    * Added "analyse" and "convert" commands
    * Enhanced results enrichment using the SCANOSS API
    * Implemented vulnerability checks for scans using the TrustSource API
    * Added support for SPDX and CycloneDX as input/output formats
    * Published documentation as GitHub Pages
    

## [1.0.0] - 2024-11-06
### New Features

    * Forwarding parameters to PM tools
    * Specifying executable paths
    * Ignoring package managers while scanning
    * Improved import of results produced by the Syft scanner
    * Scan target can be now an URI that can be scanned by Syft enabling docker image scanning

### Fixes
    * Fixed scanning of NPM and NuGet packages
    * Fixed scanning of Maven projects with submodules

## [0.3.0] - 2024-01-22
### New Features
    * Add support for the Syft scanner. The option '--use-syft' enables dependency scanning using Syft
    * Added options '--tag' and '--branch' to the scan command to attach the VCS's tag/branch to the module   

## [0.2.2] - 2023-10-04
### Fixes
    * Fix Maven issues on Windows
### New Features
    * Improved resolution of remote repositories for Maven

## [0.2.1] - 2023-09-10
### Fixes
    * Fix package's setup

## [0.2.0] - 2023-09-08
### New Features
    * Add support for Maven, NPM and Nuget package managers
    * Extraction of sources URLs for Maven packages

## [0.1.2] - 2023-04-04
### New Features
    * Improve/adjust interfaces for adding new pakcage managers

### Fixes
    * Minor bug fixes

## [0.1.1] - 2023-04-03
### New Features
    * License identification in license files from Python's wheel packages

## [0.1.0] - 2023-03-13
### New Features
    * Scanning of PyPi packages
    * Uploading of TS scans
    * Importing of SPDX (JSON and RDF) and CycloneDX SBOMs
