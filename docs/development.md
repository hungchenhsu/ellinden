# Development

How to build, check and test the workspace. To run Ellinden, see the
[container quickstart](quickstart.md) or [local setup](local-development.md).

## Prerequisites

- Rust through rustup. `rust-toolchain.toml` pins **1.99.1**, including rustfmt and
  Clippy. The workspace uses edition 2024 and resolver 3.
- Python **3.11.4 or later**, using only the standard library for policy checks.
- Git for the path corpus tests. Git **2.50 or later** is the project baseline
  because the Enroute integration requires it (ADR-0002).
- `cargo-deny` **0.20.2**: `cargo install --locked cargo-deny --version 0.20.2`.

Run commands below from the repository root. Cargo uses the pinned toolchain
automatically; `rustup show` installs it if necessary. Commit `Cargo.lock` when
dependencies change. All crates have `publish = false`
(ADR-0028).

## Workspace

| Crate | License | Responsibility |
| --- | --- | --- |
| `ellinden-protocol` | Apache-2.0 | API types and the error registry (ADR-0012) |
| `ellinden-backend` | Apache-2.0 | Backend and git policy contracts (ADR-0007) |
| `ellinden-backend-conformance` | Apache-2.0 | Path fixtures and the backend conformance suite (ADR-0007) |
| `ellinden-backend-enroute` | Apache-2.0 | Enroute adapter and hook translation (ADR-0006, ADR-0008) |
| `ellinden-store` | Apache-2.0 | Tenant-scoped metadata access and all SQL (ADR-0010) |
| `ellinden-server` | Apache-2.0 | Shared operations, HTTP/MCP, signed Git policy, and host administration |
| `ellinden-cli` | Apache-2.0 | Thin command-line client over the API ([CLI](cli.md), ADR-0019) |
| `ellinden-container` | Apache-2.0 | Start-up, health checks and backup streams inside the container images (ADR-0033) |

The protocol crate validates typed IDs and byte-field pairs and owns the
[error registry](api/errors.md). The server crate generates the
[OpenAPI description](api/openapi.json) from the MCP request schemas, the [typed success bodies](../crates/ellinden-server/src/responses.rs),
and that registry; a test fails when the published file is stale. The backend crate defines object-safe storage
and git policy traits, including the durable seal required by ADR-0013. The
store crate implements SQLite and Postgres migrations and tenant-scoped metadata
and token operations. The server crate implements strict shared requests, repository and
identity operations, changesets, raw-object reads, durable idempotency, branch
expiry, and recoverable generation compaction. The
`ellinden` binary mounts those operations through HTTP and MCP and implements
private signed-hook policy over the same principal resolution.

Every crate is Apache-2.0 ([ADR-0024](adr/0024-apache-only-licensing.md)).
Inherit shared package settings and lints, but declare each crate's license
explicitly in its own manifest. New workspace crates belong under `crates/`.

## Verification

```sh
cargo fmt --all -- --check
cargo clippy --workspace --all-targets --all-features --locked -- -D warnings
cargo test --workspace --all-features --locked
python3 scripts/check_licenses.py
python3 -m unittest discover -s scripts/tests -v
git diff --check
```

The [CI workflow](../.github/workflows/ci.yml) runs Rust checks on Linux and macOS,
and license checks on Linux. Run `actionlint` after changing workflows if it is
available. The [security workflow](../.github/workflows/security.yml) checks the
workspace and the shipped Enroute against RustSec, Enroute's licenses against
[deny-enroute.toml](../deny-enroute.toml). The images hold no other packages
([ADR-0033](adr/0033-minimal-container-images.md)). It runs when an input changes and every week; GitHub stops the weekly run
after 60 days without activity in the repository. When it fails without a
related change, a new advisory is the usual cause: update the crate, or record an
exception with its reason in the policy and in the
[technical debt register](TECH_DEBT_REGISTER.md). Branch protection requires the DCO, Linux and macOS Rust, and license
policy checks.

## License policy

Run `scripts/check_licenses.py`, not just `cargo deny check licenses`:

1. Cargo metadata resolves every workspace member with all features and no target
   filter. A structural check requires every member to declare Apache-2.0
   explicitly.
2. `cargo-deny` checks the complete workspace with [deny.toml](../deny.toml), which
   allows only the listed permissive licenses. SPDX expressions are evaluated
   by cargo-deny, including `OR` and `AND`; they are not parsed by a custom
   license parser.

The check includes build and dev dependencies and unpublished crates. No target
filter is used, so another platform's dependency is still checked. The checker
does not skip optional dependencies. `--offline` is available after
`cargo fetch --locked` has downloaded dependencies for **all** targets.

The policy tests construct local fixture workspaces and execute the actual
checker. They cover missing and non-Apache workspace licenses, rejected
third-party licenses in normal, transitive, optional, target-specific, build
and dev dependencies, and an allowed permissive alternative in a dual license.

Adding a license to the allow-list requires checking it against
[ADR-0024](adr/0024-apache-only-licensing.md). An unlisted license fails
closed. These checks cannot establish the provenance of copied source; the ADR's no-copyleft-copying
rule still applies. License expression handling is documented in cargo-deny's
[license configuration](https://embarkstudios.github.io/cargo-deny/checks/licenses/cfg.html).

## Path corpus

[paths.rs](../crates/ellinden-backend-conformance/src/paths.rs) stores paths as byte
slices, paired with exact blob contents and git modes. It contains invalid UTF-8,
NFC and NFD forms of the same name, a case collision, CJK, tab/newline characters,
nested paths, an executable, and a symbolic link.

The integration test creates a bare SHA-1 repository in a temporary directory,
writes blobs and an index through git plumbing, and compares a NUL-delimited tree
listing with the original bytes. It verifies blob contents and modes, hashes the
raw tree, and rebuilds the tree to verify the object ID is unchanged. It never
checks paths out onto the host filesystem, where normalization or case folding
could erase the very cases under test. No developer repository is modified.

These are reusable input fixtures and a stock-git round trip, not evidence of
Enroute conformance, Ellinden path parsing, or backend migration correctness.
Those checks belong to the implementations described in ADR-0007.

## Backend conformance suite

[`suite.rs`](../crates/ellinden-backend-conformance/src/suite.rs) checks any
`Backend` against ADR-0007's contracts. It takes a backend and a `Namespace`
that allocates fresh repository IDs under a prefix no one else uses:

1. lifecycle, including prefix listing and recreating a deleted ID empty;
2. refs: each expectation and rejection reason, in request order;
3. commits: `merge_bases` for related and unrelated histories ([ADR-0036](adr/0036-merge-without-a-checkout.md)), modes, nested directories, deletes that empty a directory, CAS, and
   root commits;
4. raw reads, where every object hashes to its ID;
5. the path corpus written with `create_commit`, or `unsupported_path` for
   non-UTF-8 paths when the backend lacks `non_utf8_paths`;
6. copies;
7. when the capability is reported, sealing (ADR-0013) and ref creation receipts
   (ADR-0015).

[`git_edge::run`](../crates/ellinden-backend-conformance/src/git_edge.rs)
checks the stock-Git half of section 5 and the policy decisions in section 7.
Supply an empty repository, its authorized Git URL, an empty local directory,
a reader that lists and reads files from the pushed commit through Ellinden,
and policy controls that can grant read-only access, deny access, and disconnect
the listener while Git stays up. The fixture policy hides `refs/heads/hidden` and refuses updates to
`refs/heads/refused` with `git_edge::REFUSAL_REASON`. When the backend reports
`direct_refs_only` ([ADR-0026](adr/0026-backend-migration-implementation.md)),
the suite also checks that `git ls-remote --symref` names no symbolic ref other
than `HEAD`, that `HEAD` points at the adapter's default branch, and that the
advertised refs are exactly the adapter's `list_refs` minus the hidden ref. The suite pushes the full corpus, verifies raw tree and
blob contents, checks both fetch and push advertisements, and checks denial of reads and writes
with the policy online and offline. In-memory adapter mutations exercise each
policy assertion. Enroute runs this suite through its real signed hooks in the
server transport tests:

```sh
ENROUTE_BIN="$PWD/target/enroute/target/debug/enroute" \
  cargo test --locked -p ellinden-server --test transports enroute_serves_the_stock_git_edge_contract -- --ignored
```

Run the storage interface checks separately:

```sh
ENROUTE_BIN="$PWD/target/enroute/target/debug/enroute" \
  cargo test --locked -p ellinden-backend-enroute --test conformance -- --ignored
```

The same file wraps Enroute in deliberately broken adapters to prove the suite
detects each of the following: corrupted reads, reordered ref outcomes, an
unknown ancestor reported as an error, a copy that ignores the non-fast-forward
flag, a delete that keeps the repository, and a seal that does nothing. The
patch workflow runs both tests in CI against the pinned backend.

## Pinned Enroute patch

[Enroute 0.4.2-ellinden.1](../vendor/enroute/README.md) adds the durable seal
required by ADR-0013 and atomic ref creation receipts required by ADR-0015. Its source is pinned by upstream commit and patch SHA-256,
with the Apache-2.0 license and upstream attribution retained. The preparation
script applies only that patch to a fresh checkout and verifies source drift.
The [patch workflow](../.github/workflows/enroute.yml) tests replicated state,
restart and snapshot persistence, real git writes racing with a seal, and
storage reclamation of late uploads. This verifies the backend primitive;
Ellinden's separate [lifecycle tests](branch-lifecycle.md#evidence) verify the
application state machine and physical reclamation over those primitives.

The adapter implements the storage operations and verifies every raw object's
size and SHA-1. It uses the pinned protobuf sources and signature verifier.
`GitPolicy` receives only ref names for visibility (the hook provides no object
IDs), and receives Enroute's force classification for push commands. The hook
adapter verifies signatures before decoding or invoking policy and refuses
incomplete policy results. The service mounts it on its separate private listener
and implements tenant, token-chain, generation, and reserved-ref checks.

Run the real adapter tests after building the patched backend:

```sh
ENROUTE_BIN="$PWD/target/enroute/target/debug/enroute" \
  cargo test --locked -p ellinden-backend-enroute --test backend -- --ignored
```

These tests start disposable, loopback-only Enroute processes. They cover
lifecycle, ref expectations, changeset CAS, sealed reads and writes, copying
from and into sealed repositories, and byte-exact reads of the full path corpus
after stock-git push and backend copy. The patch workflow runs them in CI.
They do not establish multi-tenant transport isolation or lifecycle reclamation.

### With an S3-compatible bucket

The Enroute suites keep each Enroute's objects in a temporary directory. When
`ELLINDEN_TEST_BUCKET` names a bucket, each Enroute uses a prefix of its own there
instead, and stores every layer in it and none inline. The tests then need the `aws`
command-line client, which they call with the region `us-east-1`. The patch workflow runs all six suites this way against a disposable
SeaweedFS container; its steps show how to start one.

```sh
ENROUTE_BIN="$PWD/target/enroute/target/debug/enroute" \
AWS_ACCESS_KEY_ID=... AWS_SECRET_ACCESS_KEY=... \
ELLINDEN_TEST_BUCKET='s3://ellinden-test?endpoint=http://127.0.0.1:8333&region=us-east-1&allow_http=true' \
  cargo test --locked -p ellinden-server --test durability -- --ignored
```

The tests leave their objects behind, so use a bucket that you can delete.

## Shared operation tests

```sh
ENROUTE_BIN="$PWD/target/enroute/target/debug/enroute" \
  cargo test --locked -p ellinden-server --test service -- --ignored
```

The service test uses a real Enroute process with fault injection around its
adapter. It checks cross-tenant denial at the operation layer, token restriction
checks before replay, byte-field output, pagination, path-collision warnings,
CAS after a lost response, and completion after caller cancellation. Ordinary
tests also check raw git parsing against the path corpus, mode-only diffs, and
encryption that binds a cached response to its identity and request.

Changeset success includes `path_collision_check_complete`. If warning scanning
hits a tree limit or a backend read fails after the commit lands, this field is
false and the successful commit IDs are still returned and cached. The absence
of a collision warning then makes no claim about unscanned paths. A real-backend
regression writes a tree with 100,001 entries to exercise that boundary.

`App` accepts a deployment response key and uses encrypted idempotency envelopes
([ADR-0014](adr/0014-encrypted-idempotency-responses.md)). The network service
loads that key from private storage and acquires the single-process deployment
lock before invoking `recover_at_startup`. Recovery resumes recorded repository
creation/deletion and makes abandoned idempotency reservations retryable.

The separate [transport test](../crates/ellinden-server/tests/transports.rs) starts
real HTTP/MCP and signed-hook listeners with Enroute, then exercises stock Git
clone/fetch/push, cross-tenant denial, reserved refs, and token revocation.
Every operation that names a resource is called with another tenant's token over
both HTTP and MCP and must return `not_found`; operations without a resource ID
must stay inside the caller's tenant. The test compares the cases with the MCP
tool list, so a new operation without a cross-tenant case fails CI.
An optional official MCP SDK client checks interoperability as described in the
local setup. The Enroute CI job pins Git 2.50.0 to upstream commit
`16bd9f20a403117f2e0d9bcda6c6e621d3763e77` and also runs the official MCP SDK
2.3.0 check. The binary test verifies process ownership, encrypted replay after
restart, and immediate host-admin revocation. The [compose workflow](../.github/workflows/compose.yml)
builds the local images, runs the documented MCP agent loop, probes gRPC from an
outside container, checks private metadata mounts, observes physical layer
cleanup, and repeats checks after a process restart with retained volumes.

## Metadata and authorization tests

`cargo test -p ellinden-store` creates disposable SQLite databases. It tests
cross-tenant denial for the implemented store methods, token delegation limits,
human/agent separation, parent revocation, disabled identities, restart
persistence, and unknown or modified migrations. The schema tests require a
non-null `tenant_id` on each tenant table and check that every unique index
on those tables starts with `tenant_id`. The deployment exceptions are
`tenants` and `_sqlx_migrations`. A separate Postgres schema assertion checks
the tenant scope of every exclusion index and the full active branch name key.

Each generation records the backend instance that holds it
([ADR-0026](adr/0026-backend-migration-implementation.md)). Upgrading records
existing generations on the instance `default`, a trigger refuses any change to
a generation's instance, and a compaction's new generation takes the instance of
the generation it compacts. An instance name has 1 to 63 lowercase ASCII
letters, digits and `-`, and starts with a letter or digit. `tests/instances.rs`
checks these rules on every store, and the schema tests upgrade a SQLite
database, and a Postgres one when the test server is set, from the previous
migration.

The server sends every backend call to the instance recorded for the generation
that the call's backend repository ID names (`ellinden-server/src/backends.rs`).
It caches each route, because a generation never changes instance. A call that
names two generations, such as a compaction's `copy_refs`, is refused unless
both are on one instance. A generation on an instance the process does not have
answers `backend_unavailable`. A hook call is attributed to the instance whose
key signed it: the hook adapter groups keys by instance, cannot be built when
two instances share a key ID, and gives each instance its own policy. That
policy answers `not_found` for a generation recorded on another instance, and
for a client context whose generation belongs to a different repository than
the one the context authorizes.

`Config::instances` (`ellinden-server/src/deployment.rs`) resolves the configured
instances: the top-level backend fields describe `default`, and `[backends.<name>]`
adds others. Beside named instances the top-level fields must be all set or all
left out, so a leftover field cannot create an instance at the built-in
addresses. `Config::verifying_keys` refuses a key listed by two instances.
New repositories are created on `new_repositories`, written explicitly by
`reserve_repository_on`. At startup, before recovery or any listener,
`App::check_instances_configured` refuses a configuration that lacks an instance
holding a generation that is not deleted, the instance for new repositories, or
an instance's public Git URL. Repository responses give the public Git URL of
the active generation's instance.

`Backends::connect` runs every instance's checks at once, each within 30
seconds (`EnrouteBackend::connect` probes the capabilities of ADR-0013 and
ADR-0015). An instance that cannot be reached in time waits, and the server
retries its checks every 5 seconds (`Backends::retry_unavailable`). An
instance that answers and fails a check stops startup. One reached only later
stays refused until a restart if it lacks a capability, and is retried after
any other failure.
Until an instance is ready it gets no call: `backend_for` answers
`backend_unavailable`, and its policy refuses every hook call as unavailable.
Repository creation reserves nothing while the `new_repositories` instance is
not ready. Startup recovery, repository recovery and the branch lifecycle
defer a repository whose instance is not ready, without reporting it, and go
on with the others; any other failure no longer stops the repositories after
it.
`ellinden-server/tests/routing.rs` checks backend and hook routing with two
recording backends, on SQLite or Postgres, and the ignored
`binary_serves_repositories_on_two_instances` in `tests/transports.rs` runs
`ellinden serve` over two real Enroute instances, each signing its hooks with
its own key.

### Postgres

`PostgresStore` implements the same traits with the same statements (insertion
order comes from an identity column `seq` instead of `rowid`), under
[ADR-0020](adr/0020-postgres-store.md): one write connection that
holds a session advisory lock, a read-only pool, and migrations in
`migrations/postgres` with the same numbers as SQLite. Text columns use the
`"C"` collation so ordering matches SQLite. An exclusion constraint on a hash
index enforces active branch name uniqueness within each tenant and repository.
A full Git ref can exceed the B-tree index tuple limit. On a hash match,
Postgres checks the original tenant ID, repository ID, and full name.

The store requires PostgreSQL 10 or later for WAL-logged hash indexes and
identity columns. The test harness requires PostgreSQL 13 or later for
`DROP DATABASE ... WITH (FORCE)` during cleanup. The store suite has been run
locally on PostgreSQL 18.2.

The store tests run against Postgres when `ELLINDEN_TEST_POSTGRES_URL` names
a server where they may create databases. Each test gets a fresh database.

```sh
ELLINDEN_TEST_POSTGRES_URL=postgres://ellinden@127.0.0.1:5432/postgres \
  ELLINDEN_TEST_REQUIRE_POSTGRES=1 cargo test --locked -p ellinden-store -- --show-output
```

Each Postgres test reports the connected server version and disposable database
name in its captured output. The CI job "Store suite on Postgres" sets
`ELLINDEN_TEST_REQUIRE_POSTGRES=1`, which makes a silent fallback to SQLite fail.
The same job runs the server's deployment tests, which initialize Postgres
deployments through `ellinden init --metadata-store postgres` and run the host
commands against them ([local setup](local-development.md#postgres-metadata)).
The store suite covers authorization, idempotency, provenance, schema, and a
branch lifecycle and compaction fence smoke test. The full lifecycle and
compaction paths are exercised by the server's integration suites, which the
Enroute workflow runs on SQLite and again on Postgres. Set the same variables
with `ENROUTE_BIN` to run them locally. Restarts that a test simulates reuse
the open Postgres store, because a second writer is refused while the first
holds the lock. Each test opens up to five connections; lower `--test-threads`
if a local server's `max_connections` is small. A killed test run can leave
databases named `ellinden_server_test_*` or `ellinden_test_*` behind; drop them
with `DROP DATABASE ... WITH (FORCE)`.

`SqliteStore::open` uses a single writer, a separate read pool, WAL, foreign keys,
FULL synchronization, and a five-second busy timeout. Mutations re-resolve the
token and all ancestors in the same transaction as the write. The deployment
bootstrap and human-token issuance methods are intended only for host admin
commands. There is no network tenant creation operation.

These store tests are distinct from the real-backend transport tests above.
