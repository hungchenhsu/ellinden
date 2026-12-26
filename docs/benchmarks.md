# Local backend benchmarks

Run this harness to measure the time one client waits for branch creation, a
Git write and a clone. It starts an Ellinden deployment with SQLite and signed
Enroute hooks, an independent Enroute server with a file bucket, and a stock
Git daemon. All listeners use ephemeral loopback ports. Each invocation creates
its own temporary directories, credentials and repositories. No containers or
existing deployments are involved.

## Reproduce a run

Use a trusted single-user host or an isolated VM with no untrusted processes.
The benchmark assumes exclusive access to its loopback services, as described
in the [local development guide](local-development.md). Confirm this assumption
with `--trusted-local-host` before running it.

Use the [development prerequisites](development.md) and the pinned sources in
[vendor/enroute/manifest.toml](../vendor/enroute/manifest.toml). From a clean
checkout at the commit you want to measure, run:

```sh
python3 scripts/prepare_enroute.py
(cd target/enroute && cargo build --locked --release --bin enroute)
cargo build --locked --release -p ellinden-server --bin ellinden
python3 scripts/benchmark_backends.py --trusted-local-host --runs 9 \
  --ellinden target/release/ellinden \
  --enroute target/enroute/target/release/enroute > target/backend-benchmarks.json
```

Without `--ellinden` and `--enroute`, the harness uses the debug builds in
`target/debug` and `target/enroute/target/debug`. Always build both executables
with the same profile. Save the JSON alongside the build commands. It contains
every sample in milliseconds, medians, UTC time, Git version, OS, architecture,
logical CPU count, checkout revision and dirty flag, the source pin and patch
digest, and the SHA-256 digest of each executable. Record storage, CPU model,
build profile and other activity when comparing machines. The program emits
results only after all trials and data checks succeed.

## Workload and timing boundaries

Each server gets one unreported warmup, then the requested number of measured
trials. The starting server rotates every round. The processes persist but
each trial gets an empty repository, the same seeded main commit and a fresh
clone destination. The seed has one deterministic 64 KiB file. The second
commit adds one deterministic 1 KiB file. Both commits are prepared once,
using fixed identity and time. There is a single client without concurrency.

| Metric | Ellinden over Enroute | Standalone Enroute and stock Git |
| --- | --- | --- |
| Branch creation | One HTTP `create_ephemeral_branch` with a ten-minute TTL, including authentication, metadata reservation and durable ref creation. | One stock Git push of a new branch at the seed. These controls provide a plain ref without expiry. |
| Write latency | One stock Git push advancing main from the seed to the prepared child. Includes Git startup, packing, transfer and signed policy hooks. | The same Git push, same commit and objects. Enroute serves smart HTTP. The stock daemon serves the native Git protocol. |
| Clone | One stock `git clone --no-checkout` to an empty destination over the authenticated Git endpoint. | The same clone over the control's network transport. |

Durations use a monotonic clock. Repository provisioning, seed pushes, fixture
creation, verification and teardown are outside the timers. The harness checks
the new branch on the remote before writing, and also reads Ellinden's branch
state and expiry. It checks HEAD, remote-tracking main and trial, and both files from the new clone. This
measures warm local servers and the host's normal filesystem cache. A new
destination prevents client object reuse. Cache eviction, WAN latency, agent
API `write_changeset` latency, automatic expiry and storage reclamation are
outside this workload.

## Comparison coverage

**walgit — not measured.** At upstream commit `80e9a20`, the documented
persistent setup needs an S3-compatible or GCS bucket. The documented source
build also needs tools unavailable on the measurement host, including
`protoc` and `pnpm`. No build or runtime timing is claimed for it. See the
[pinned upstream instructions](https://github.com/tobi/walgit/blob/80e9a20b29e29aefd16a4dae6f8e274cce85cca5/README.md#running-it).

## Local measurements

These are local development numbers. Publishing a benchmark is optional
([ADR-0025](adr/0025-order-of-work.md)) and remains open. All cells below
are medians in milliseconds for the same run on an Apple
M2 Max (12 logical CPUs, 32 GiB RAM), local disk, Darwin 25.6.0 arm64, Apple Git
2.54.0. Ellinden and Enroute used release builds. The measurement finished on
2026-12-11T02:01:48 UTC at Ellinden commit `634a7a361508`,
with pinned Enroute `0.3.0-cambium.2` (the same code as `0.3.0-ellinden.2`
under its code-name label), nine measured runs per server and one
warmup per server. Background activity and filesystem caches were uncontrolled.
They predate the move to Enroute 0.4.2 and have not been repeated.

| Server | Branch (ms) | Write (ms) | Clone (ms) |
| --- | ---: | ---: | ---: |
| Ellinden over Enroute | 8.48 | 43.60 | 53.68 |
| Enroute alone | 39.70 | 41.58 | 54.17 |
| Stock Git daemon | 46.66 | 56.83 | 52.56 |

## Allocator in the container images

The images' `ellinden` is a static musl program. musl's own allocator is slow for
this server, in part because it takes one lock for all threads, so the server
uses mimalloc there. The native archives link glibc or the platform's C library
and keep its allocator. SQLite's C code still allocates through musl.

musl's allocator is hardened against memory errors in the program, and mimalloc by
default is not. The server handles credentials, so it uses mimalloc's `secure`
option, which checks for double frees and corrupted free lists.

These are one-off measurements; the pull request that added mimalloc has the
scripts. They were made on 2026-12-24 on GitHub's 4-CPU `ubuntu-24.04` (amd64) and
`ubuntu-24.04-arm` (arm64) runners, with `wrk` on the same machine, images built
from commit `f2263cd` with and without mimalloc, SQLite, and one repository of 1,002
files. Each cell is the median requests per second of three 8-second runs, musl's
allocator first and mimalloc without `secure` second. The order alternated between
rounds. No request failed. The two allocators' rounds overlap for `get_repository` at
1 connection on arm64 and at 64 on amd64, and touch for `list_commits` at 1 on amd64.

| Operation | Connections | amd64 | arm64 |
| --- | ---: | ---: | ---: |
| `get_repository` | 1 | 1017 → 1032 | 768 → 775 |
| `get_repository` | 64 | 1597 → 2087 | 881 → 966 |
| `get_repository` | 512 | 1508 → 1976 | 727 → 829 |
| MCP `tools/list` | 1 | 387 → 882 | 419 → 845 |
| MCP `tools/list` | 64 | 354 → 2147 | 226 → 1552 |
| MCP `tools/list` | 512 | 339 → 2176 | 204 → 1496 |
| `read_file`, 64 KiB | 1 | 328 → 415 | 245 → 280 |
| `read_file`, 64 KiB | 64 | 695 → 1164 | 535 → 847 |
| `read_file`, 64 KiB | 512 | 741 → 1085 | 496 → 701 |
| `list_tree`, 1,000 entries | 1 | 99 → 132 | 74 → 96 |
| `list_tree`, 1,000 entries | 64 | 149 → 641 | 108 → 692 |
| `list_tree`, 1,000 entries | 512 | 102 → 607 | 54 → 745 |
| `list_commits`, 30 commits | 1 | 91 → 108 | 62 → 72 |
| `list_commits`, 30 commits | 64 | 375 → 481 | 297 → 437 |
| `list_commits`, 30 commits | 512 | 283 → 426 | 246 → 378 |

A second run compared mimalloc with and without `secure`, at 64 and 512 connections
and without `list_commits`. With `secure`, the medians were between 14% lower and 5%
higher: up to 14% lower for `list_tree` and 11% for `tools/list` and `get_repository`,
and within 9% for `read_file`.

The cost is memory. In the first run the server held 25 to 27 MiB just after starting
instead of 10 to 13 MiB, and 72 to 81 MiB after the load instead of 41 to 53 MiB. When
the next round began in the same container, musl's allocator had returned memory, down
to 20 to 23 MiB, and mimalloc still held 69 to 77 MiB. In the second run it held 117 to
133 MiB after the load, and 126 to 148 MiB with `secure`; the highest peak was 166 MiB.
Writes were not measured.

## Round trips to the metadata store

A CPU profile of `get_repository` with SQLite, on GitHub's amd64 runner, counted about 90
thread switches for one request at 1 connection. sqlx runs each SQLite connection on a
thread of its own, so every statement, `BEGIN`, `COMMIT` and connection test is a round trip
between threads. SQLite itself used about 13% of the CPU time.

Two kinds of round trip were removed: a test of each pooled connection before use, which
repeats the one made when it was returned, and a transaction around a single `SELECT`. The
table compares the images before and after, measured on 2026-12-27 as in the previous
section but with 3-second runs, commit `c8a04f8` as the base, and mimalloc with `secure` in
both. No request failed.

| Operation | Connections | amd64 | arm64 |
| --- | ---: | ---: | ---: |
| `get_repository` | 1 | 736 → 1002 | 775 → 992 |
| `get_repository` | 64 | 1277 → 1321 | 915 → 911 |

At 64 connections there is no measurable gain. After the change, requests per second at 64
connections are 32% higher than at 1 on amd64 and 8% lower on arm64, and each request takes
2.0 and 2.7 times the CPU time. The cause is not known.
