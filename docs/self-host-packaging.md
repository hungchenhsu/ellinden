# Self-host packaging

The [packaging workflow](../.github/workflows/package.yml) builds candidate
native archives when a pull request or a push to `main` changes a packaging
input, and can be started by hand. It runs with a read-only repository token
and checkout credential persistence disabled, and the runners discard the
candidate packages after the checks finish. Releases are built by a separate
workflow; see [releasing.md](releasing.md).

## Native archives

From a checkout with clean packaging inputs, use the [development prerequisites](development.md)
and Python 3.11.4 or later. Run:

```sh
python3 scripts/package_self_host.py target/packages
```

On Linux, add `--build-in-container` to build in the Debian 12 images that the
script pins for each toolchain, as CI does; this needs rootful Docker. A Linux build on a newer distribution may fail the glibc check
below, which also needs `readelf` from binutils.

If an earlier `scripts/prepare_enroute.py` run stopped partway, the script
refuses the incomplete `target/enroute` checkout; delete that directory and
run again.

The script builds the locked `ellinden` server and `ellinden-cli` client in
release mode. It prepares or verifies the pinned, patched Enroute checkout and
builds it with its own toolchain. The archive is named
`ellinden-<version>-<target>.tar.gz` after the workspace version and Rust host
triple ([ADR-0030](adr/0030-preview-release-packaging.md)); the script prints
the revision it was built from. It checks the inputs and revision again before
installing the verified archive. Its top-level directory includes:

- `bin/ellinden`, `bin/ellinden-cli` and `bin/enroute`.
- `ABOUT.txt`, which states the license, version and source commit of each
  binary.
- The Ellinden license (`LICENSE-APACHE`), and in `vendor/enroute/` the Enroute
  license, NOTICE, patch, description of the changes and source pins.
- `licenses/`, the notices described [below](#third-party-notices).
- `examples/enroute-local.toml`, the configuration for the signed backend.

On Windows the script builds `ellinden-cli` only and packs `bin/ellinden-cli.exe`,
`ABOUT.txt`, `LICENSE-APACHE` and its `licenses/` into
`ellinden-<version>-<target>.zip`. The server runs
from the container images there (ADR-0030). The C runtime is linked into the
client, so it runs without the Visual C++ Redistributable. The script passes
that flag through Cargo's `--config`, which a `RUSTFLAGS` variable overrides.

The script extracts the archive, runs each binary with `--version`, checks the
bundled non-binary files against the checkout, then prints the archive's
SHA-256 digest. On Linux it also refuses a binary that needs a shared library
other than glibc's and `libgcc_s`, or a glibc symbol newer than 2.36, and on
Windows a binary that needs a Visual C++ runtime DLL. CI builds
on Linux x86_64 and arm64, macOS arm64 and Windows x86_64, each for its native
runner. A self-host still needs the Git version in the
[local deployment guide](local-development.md) and the runtime libraries for
that build, and a supervisor that starts Enroute again when it exits with an error.
To run the guide from an extracted archive, use `bin/ellinden`
and `bin/enroute` wherever it references build output.

Archive members carry no owner names, IDs or timestamps and have fixed modes, but the binaries
themselves are not yet built reproducibly. The clean-tree check covers tracked
files only: environment variables such as `RUSTFLAGS`, a personal Cargo
configuration or ignored files can still change the binaries, so treat a
locally built archive as evidence for its revision, not as the authoritative
build of it.

## Third-party notices

[third_party_notices.py](../scripts/third_party_notices.py) runs after each
build, in the same container or on the same machine, and reads the crate
sources that were just built. For each Cargo workspace it writes:

- `<name>.txt`: every third-party crate in the build for that target, build
  dependencies included, and then each distinct license, copyright and notice
  file those crates ship, copied word for word.
- `<name>-rust.html`: the Rust toolchain's own notices for the standard library.

A crate without its own license text stops the build. Find the text, then add
the crate to `REVIEWED` in the script. Which licenses are allowed is a separate
check ([ADR-0024](adr/0024-apache-only-licensing.md),
[ADR-0031](adr/0031-third-party-licenses-in-releases.md)).

The images hold the same kind of files in `/usr/share/licenses/third-party/`,
with those of the `ellinden-container` helper, and the licenses of musl and of
the root certificates next to them.

## Container images

The [Dockerfile](../Dockerfile) has separate `ellinden` and `enroute` runtime
targets. Both start from an empty base and hold static programs, without a shell
or a distribution ([ADR-0033](adr/0033-minimal-container-images.md)). The [Compose workflow](../.github/workflows/compose.yml) already
builds both targets when the crates, backend pin or container files change and
runs them together end to end, so this workflow does not build them again. To build on a machine with Docker:

```sh
docker build --target ellinden .
docker build --target enroute .
```

The [Compose quickstart](quickstart.md) covers the two images running together,
including the signing configuration and private network.

## Before distribution

[ADR-0030](adr/0030-preview-release-packaging.md) sets the supported
platforms, image names, versions, checksums, attestations and how a release
is authorized. A runner's archive is disposable build evidence.

Before any archive or image is distributed, it also needs:

- [x] License texts and copyright notices for the third-party crates linked
  into each binary, Enroute's included.
- [x] A statement that `ellinden` and `ellinden-cli` are Apache-2.0
  ([ADR-0024](adr/0024-apache-only-licensing.md)), with the source revision
  they were built from, in each archive.
- [x] The same statement for the images: the license file is in them, and the
  release build records the revision in a label.
- [x] Enroute's modification notice and patch (`vendor/enroute/README.md` and
  the pinned patch), as Apache-2.0 §4 requires for a modified work.
- [x] For images: the notices of musl and of the root certificates. The images
  contain no distribution packages and no Git, so no source has to be attached
  ([ADR-0033](adr/0033-minimal-container-images.md)).
- [ ] Reproducible binaries, so a third party can recompute the digest. A
  pre-alpha preview may ship without them (ADR-0030).
- [x] The repository settings that ADR-0030 lists, checked and recorded in
  [releasing.md](releasing.md#repository-settings).
- [x] The release's Compose file started on Docker Desktop for Windows, and the
  native Windows CLI creating and reading a repository against it, or release
  notes that say the Windows path is untested (ADR-0030). They say so for
  `0.1.0-pre-alpha.1`.
- [x] Documents that say nothing is published yet updated: `SECURITY.md`, the
  repository map in `CLAUDE.md`, the published-images note in `ROADMAP.md`,
  both READMEs and the quickstart. The READMEs and the quickstart point at
  the release's Compose file, which names the images by digest (ADR-0030); the
  digests exist only after publication.
- [x] For a pre-alpha preview: release notes that carry the statements
  [ADR-0028](adr/0028-preview-before-moves.md) and
  [ADR-0029](adr/0029-defer-trademark-searches.md) require.
