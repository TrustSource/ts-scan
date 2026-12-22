# Operate ts-scan in a docker container

**ts-scan** can be operated in a container. This might be useful, if you want to operate it in a CI/CD chain or as part of a software factory setup and prevent issues with installation, different python versions, etc..

## Pull the docker image
We do maintain a docker image that includes all supported package management systems. This has the advantage, that you must not setup the package managers to asses particular packagemanagement systems. Whenever ts-scan finds the indication of a supported system, it will use it to determine the trasnsitive dependencies.  
The image is published on Docker Hub as `trustsource/ts-scan`. Each release of ts-scan is built and published automatically.

```shell
docker pull trustsource/ts-scan:1
```

### Choose an image tag

Version 2.0.0 of ts-scan contains breaking changes. Releases used to be published as `latest` plus the version tag, so a pipeline that pulled `latest` would have moved to 2.0 without notice. Releases are now published with floating tags per major and minor line. The tag `latest` follows an explicit decision of the maintainers.

| Tag | Follows | Use it when |
|-----|---------|-------------|
| `X.Y.Z`, e.g. `1.10.0` | Nothing. The tag points to one release. | You need reproducible pipelines. This is the recommended choice. |
| `X.Y`, e.g. `1.10` | The newest patch release of that minor version. | You want bug fixes only. |
| `X`, e.g. `1` | The newest release of that major version. | You want all updates, but no breaking changes. |
| `latest` | The version the maintainers currently recommend. | You try ts-scan by hand. Do not rely on it in pipelines. |

Until version 2 becomes the default, `latest` stays on the 1.x line. If you use `latest` today and want to stay on version 1, switch to the tag `1` now:

```shell
docker run --rm -v "$(pwd)":/src trustsource/ts-scan:1 scan /src
```

A floating tag never moves backwards. A patch release of an older line, for example 1.9.2 after 1.10.0, does not change `1` or `latest`.

#### Pin an image by digest

For the strictest reproducibility, pin the image by its digest. A digest identifies the exact image content, even if a tag is moved later.

1. Pull the image: `docker pull trustsource/ts-scan:1.10.0`
2. Read the digest:

    ```shell
    docker inspect --format '{{index .RepoDigests 0}}' trustsource/ts-scan:1.10.0
    ```

    You should see a line like `trustsource/ts-scan@sha256:` followed by 64 hexadecimal characters.
3. Use this value instead of the tag:

    ```shell
    docker run --rm -v "$(pwd)":/src trustsource/ts-scan@sha256:<digest> scan /src
    ```

#### Pin the Python package

If you install ts-scan with pip, the same applies. To stay on version 1 until you have migrated, run:

```shell
pip install "ts-scan<2"
```

## Build the docker image

To simplify usage within docker, we provided a dockerfile in the root of the repository. It will build on the official `python3.12-slim` image.  

> [!NOTE]
>
> Some libraries used by **ts-deepscan**, the file assessment tool, are implemented more natively. This leads to environment specific builds of the dockerfile. Please make sure to remember, when preparing for distributed use.


#### Build a docker image containing ts-scan (x86-64)

Clone the repo and 

```shell
cd <path to the ts-scan>
docker build -t ts-scan .
```

#### Build a docker image containing ts-scan (ARM)

Due to some restrictions ARM processors will require som, modified build. 

```shell
cd <path to the ts-scan>
docker buildx build --platform linux/amd64 -t ts-scan .
```

Reason for this difference is, that `pyminr` - the crypto scanner - might fail to install on ARM chips. 

Also Scancode is using some libs in the default installation, which are not available to the ARM platform. There we provide only the mini-variant. However, this is covered by **ts-scan** setup routine and does not require your attention. 

## Use ts-scan from the docker image

```shell
docker run --rm trustsource/ts-scan:1 <COMMAND>
```

Replace `<COMMAND>` with whatever action you want to perform. See our [use cases](/ts-scan/uc01-autoSoCommit) for more details. 

>  [!CAUTION] 
>
> Scanning of Docker images using Syft from within the *ts-scan* Docker image is **not** supported for security reasons! It would require excessive privileges, so that we recommend to scan docker images from local.

