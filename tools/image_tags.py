#!/usr/bin/env python3
"""Compute the Docker image tags for a release tag (tag policy of issue #45).

For a release tag ``X.Y.Z`` the result is:

* ``X.Y.Z`` always.
* ``X.Y`` if X.Y.Z is the highest released version within X.Y.
* ``X`` if X.Y.Z is the highest released version within X.
* ``latest`` if X equals ``LATEST_MAJOR`` and X.Y.Z is the highest released
  version within X.

The logic is pure: no network, no git. The caller passes the existing release
tags (one per line on stdin). Invalid input ends in a non-zero exit before
anything is printed.
"""
import argparse
import re
import sys

_VERSION = re.compile(r'([0-9]+)\.([0-9]+)\.([0-9]+)')
_NUMBER = re.compile(r'[0-9]+')
_REPOSITORY = re.compile(r'[a-z0-9][a-z0-9._-]*(/[a-z0-9][a-z0-9._-]*)*')


class ValidationError(ValueError):
    """Raised when an input does not satisfy the strict format."""


def _parse_version(text):
    match = _VERSION.fullmatch(text) if isinstance(text, str) else None
    if match is None:
        return None
    return tuple(int(part) for part in match.groups())


def compute_tags(release_tag, existing_tags, latest_major):
    """Return the image tags for ``release_tag`` in a fixed order.

    ``existing_tags`` may contain anything; entries that are not strict
    ``X.Y.Z`` versions are ignored. ``latest_major`` is the string value of the
    repository variable.
    """
    release = _parse_version(release_tag)
    if release is None:
        raise ValidationError(
            f'release tag must match X.Y.Z (digits only): {release_tag!r}')
    if not isinstance(latest_major, str) or _NUMBER.fullmatch(latest_major) is None:
        raise ValidationError(
            f'LATEST_MAJOR must be a non-negative integer: {latest_major!r}')

    released = {release}
    for entry in existing_tags:
        parsed = _parse_version(entry)
        if parsed is not None:
            released.add(parsed)

    major, minor, _ = release
    in_minor = [v for v in released if v[:2] == (major, minor)]
    in_major = [v for v in released if v[0] == major]
    top_of_minor = release == max(in_minor)
    top_of_major = release == max(in_major)

    result = ['{}.{}.{}'.format(*release)]
    if top_of_minor:
        result.append(f'{major}.{minor}')
    if top_of_major:
        result.append(str(major))
        if major == int(latest_major):
            result.append('latest')
    return result


def main(argv=None, stdin=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--release-tag', required=True)
    parser.add_argument('--latest-major', required=True)
    parser.add_argument('--repository', required=True,
                        help='image repository, e.g. trustsource/ts-scan')
    args = parser.parse_args(argv)

    try:
        if _REPOSITORY.fullmatch(args.repository) is None:
            raise ValidationError(f'invalid repository: {args.repository!r}')
        source = sys.stdin if stdin is None else stdin
        existing = [line.strip() for line in source.read().splitlines()]
        result = compute_tags(args.release_tag, existing, args.latest_major)
    except ValidationError as err:
        print(f'image_tags: {err}', file=sys.stderr)
        return 2

    for tag in result:
        print(f'{args.repository}:{tag}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
