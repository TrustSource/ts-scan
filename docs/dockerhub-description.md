# ts-scan Docker image

**ts-scan** scans software projects for dependencies, licenses and vulnerabilities and creates an SBOM. This image contains ts-scan with all supported package managers.

## Quick start

```shell
docker run --rm -v "$(pwd)":/src trustsource/ts-scan:1 scan /src
```

## Choose a tag

Version 2.0.0 of ts-scan contains breaking changes. Releases are published with floating tags per major and minor line, so that pipelines do not move to a new major version without notice.

| Tag | Follows | Use it when |
|-----|---------|-------------|
| `X.Y.Z`, e.g. `1.10.0` | Nothing. The tag points to one release. | You need reproducible pipelines (recommended). |
| `X.Y`, e.g. `1.10` | The newest patch release of that minor version. | You want bug fixes only. |
| `X`, e.g. `1` | The newest release of that major version. | You want all updates, but no breaking changes. |
| `latest` | The version the maintainers currently recommend. | You try ts-scan by hand. Do not rely on it in pipelines. |

Until version 2 becomes the default, `latest` stays on the 1.x line. If you use `latest` and want to stay on version 1, switch to the tag `1` now.

## Pin by digest

For the strictest reproducibility, pin the image by its digest:

```shell
docker pull trustsource/ts-scan:1.10.0
docker inspect --format '{{index .RepoDigests 0}}' trustsource/ts-scan:1.10.0
```

Use the printed value, `trustsource/ts-scan@sha256:...`, instead of the tag.

## pip users

If you install ts-scan with pip, run `pip install "ts-scan<2"` to stay on version 1 until you have migrated.

## More information

Full documentation: https://trustsource.github.io/ts-scan/container/
