# Roadmap

Ellinden is built in phases ([ADR-0001](docs/adr/0001-scope-and-phases.md)). Each phase ships something usable on its own and has exit criteria. Items are checked off in the pull request that completes them.

The phases are listed in the order of work set by [ADR-0025](docs/adr/0025-order-of-work.md): Phase 1b, then Phase 3, then Phase 2. Phase numbers are kept because the ADRs refer to them. After the product rename ([ADR-0027](docs/adr/0027-product-name.md)), a pre-alpha preview comes before the move procedure is built, and a later ADR may reorder the remaining work after early feedback ([ADR-0028](docs/adr/0028-preview-before-moves.md)). Before that preview, the first use was made easier ([ADR-0035](docs/adr/0035-first-use-before-preview.md)); the first preview was published on 2026-12-27.

## Phase 0: Foundations

Decisions and scaffolding before any code.

**Decisions**

- [x] Scope, phases, and deployment models ([ADR-0001](docs/adr/0001-scope-and-phases.md))
- [x] Git protocol at the edge, storage through pluggable backends ([ADR-0002](docs/adr/0002-git-compatible-edge.md))
- [x] Licensing ([ADR-0003](docs/adr/0003-licensing.md), superseded by [ADR-0024](docs/adr/0024-apache-only-licensing.md))
- [x] Agent-first interface principles ([ADR-0004](docs/adr/0004-agent-first-interfaces.md))
- [x] Internationalization ([ADR-0005](docs/adr/0005-internationalization.md))
- [x] Spike: run Enroute locally and check its quickstart, gRPC API, hooks, and limitations against the Phase 1a needs below ([ADR-0006](docs/adr/0006-enroute-spike.md))
- [x] Storage backend interface and its conformance test suite ([ADR-0007](docs/adr/0007-storage-backend-interface.md))
- [x] How git traffic is authorized: Enroute's hooks, no proxy ([ADR-0008](docs/adr/0008-git-traffic-authorization.md))
- [x] Reclaiming storage from expired ephemeral branches on Enroute, which reclaims storage only when a repository is deleted ([ADR-0009](docs/adr/0009-ephemeral-branch-reclamation.md))
- [x] Ellinden's metadata store, SQLite first, then Postgres ([ADR-0010](docs/adr/0010-metadata-store.md))
- [x] Tenancy and authentication model ([ADR-0011](docs/adr/0011-tenancy-and-authentication.md))
- [x] API transport and error code registry ([ADR-0012](docs/adr/0012-api-transport-and-errors.md))
- [x] Durable seal before final reconciliation and deletion ([ADR-0013](docs/adr/0013-sealed-generation-reclamation.md))
- [x] Encrypted idempotency response replay, including token minting ([ADR-0014](docs/adr/0014-encrypted-idempotency-responses.md))
- [x] Multiple late-write rescue values ([ADR-0016](docs/adr/0016-multiple-rescue-values.md))
- [x] Durable ref creation receipts for unambiguous branch ownership ([ADR-0015](docs/adr/0015-durable-ref-creation-receipts.md))
- [x] Durable reconciliation progress and write-ahead rescue intents ([ADR-0017](docs/adr/0017-durable-reconciliation-progress.md))

**Scaffolding**

- [x] Cargo workspace, pinned toolchain (`rust-toolchain.toml`), crate layout ([development guide](docs/development.md))
- [x] CI: `cargo fmt`, `cargo clippy`, `cargo test` ([workflow](.github/workflows/ci.yml))
- [x] CI license policy: every crate declares Apache-2.0, and third-party dependencies pass the ADR-0024 allow-list ([checker](scripts/check_licenses.py))
- [x] Path test corpus: non-UTF-8, NFC vs NFD, and case-colliding paths (ADR-0005; [corpus](crates/ellinden-backend-conformance/src/paths.rs))

The scaffolding checks can be run locally as described in the development guide.

**Open-source readiness**

- [x] Contribution policy: DCO 1.1, not a CLA ([ADR-0024](docs/adr/0024-apache-only-licensing.md))
- [x] `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md` (Contributor Covenant 2.1), `SECURITY.md`
- [x] Issue templates, pull request template, `CODEOWNERS`
- [x] DCO sign-off check in CI
- [x] Turn on GitHub private vulnerability reporting (`SECURITY.md` depends on it)
- [x] Turn on GitHub Discussions for workload reports and design questions
- [x] Dated comparison with existing projects ([docs/comparison.md](docs/comparison.md))
- [x] Publish the Code of Conduct contact email (replace the placeholder)
- [x] Protect `main`: require pull requests and the DCO check
- [x] Require sign-off on commits made in the GitHub web interface
- [x] Open a labelled issue for each open Phase 0 item, with the question, constraints, and acceptance criteria ([`phase-0` issues](https://github.com/hungchenhsu/ellinden/issues?q=label%3Aphase-0))
- [x] Choose the final product name and run trademark, crates.io, and domain checks before the first published release (ADR-0025): Ellinden ([ADR-0027](docs/adr/0027-product-name.md); the US and EU trademark searches are deferred until before a name is taken on a language package registry or the first release that is not a pre-alpha preview, [ADR-0029](docs/adr/0029-defer-trademark-searches.md))

**Exit criteria:** every open ADR above is accepted, the workspace builds in CI, the license policy check is enforced, and every open-source readiness item is done.

## Phase 1a: A slice people can try

The smallest Ellinden that shows the agent layer working over Enroute.

- [x] Single Ellinden binary plus Enroute, started together with one command (container compose file), with Enroute pinned to a version tag
- [x] Ellinden implements Enroute's hooks (authentication, visibility, pre-receive, post-receive) and verifies that hook calls come from Enroute
- [x] SQLite metadata store, including branch lifecycle and compaction recovery
- [x] Tenants and scoped, short-lived tokens; tenant and identity fields (human or agent) in every record ([store tests](crates/ellinden-store/tests/authorization.rs); transport isolation remains below)
- [x] API: create and delete repositories
- [x] API: write a changeset (paths and contents) without a checkout, with an idempotency key
- [x] API: read a file at a revision, list a tree, diff two revisions
- [x] Ephemeral branches with a TTL and cleanup, with storage reclaimed by the method chosen in the reclamation ADR
- [x] Stock git clone, fetch, and push through Enroute, authorized by Ellinden, with a documented and tested minimum git version (Enroute requires Git 2.50 or later)
- [x] Structured errors with stable codes for every call above
- [x] MCP server exposing the same operations ([transport and SDK checks](docs/local-development.md#verify-the-transport-and-mcp-client))
- [x] Cross-tenant denial tests for the API, MCP, and git traffic, plus a check that Enroute's gRPC listener is not reachable from outside ([compose verification](scripts/verify_compose.py))
- [x] Five-minute quickstart, plus an example script that drives an agent loop against Ellinden ([walkthrough](docs/quickstart.md))

**Exit criteria:**

- Following only the quickstart, a new user can start Ellinden, connect an agent through MCP, and have it create a repository, write and read changes, and clone them with stock git.
- An expired ephemeral branch is cleaned up, and its storage is reclaimed by the method chosen in the reclamation ADR.
- Requests without a valid token are rejected everywhere, including git traffic.
- A valid token for one tenant cannot reach another tenant's repositories through the API, MCP, or git.

## Phase 1b: Production basics

- [x] Postgres metadata store ([ADR-0020](docs/adr/0020-postgres-store.md)), selectable in `ellinden init` ([local setup](docs/local-development.md#postgres-metadata)), with the Enroute server integration suites run against it in CI ([workflow](.github/workflows/enroute.yml))
- [x] Object storage configuration guide for Enroute (S3-compatible) ([guide](docs/object-storage.md), its steps checked by hand with Enroute 0.3.0; CI runs the integration suites with a bucket ([workflow](.github/workflows/enroute.yml)))
- [x] Full error code registry, published as part of the API contract ([registry](docs/api/errors.md), [OpenAPI description](docs/api/openapi.json))
- [x] Provenance fields on changes (agent, model, session ID) ([ADR-0018](docs/adr/0018-commit-provenance.md))
- [x] CLI as a thin client over the API, with HTTPS, `--json` output and message catalogs for human output (`en` and `zh-TW`) ([CLI](docs/cli.md), [ADR-0019](docs/adr/0019-cli.md), [ADR-0021](docs/adr/0021-cli-tls.md), [loopback TLS test](crates/ellinden-cli/tests/tls.rs))
- [x] Cross-tenant isolation tests extended to every endpoint, run in CI ([transport test](crates/ellinden-server/tests/transports.rs), [compose verification](scripts/verify_compose.py))
- [x] Backend conformance test suite, run in CI ([suite](docs/development.md#backend-conformance-suite))
- [x] Crash-recovery and durability tests, and a documented backup and restore procedure ([backup and restore](docs/backup.md))
- [ ] Tested procedure for moving repositories to another backend ([ADR-0023](docs/adr/0023-backend-migration.md)), run between two Enroute instances
- [x] Self-host packaging: release binaries and container images ([first preview](https://github.com/hungchenhsu/ellinden/releases/tag/v0.1.0-pre-alpha.1), [how it is published](docs/releasing.md))

Optional, not part of the exit criteria:

- [ ] Published benchmarks against Enroute alone, walgit, and a stock git server (ephemeral branch creation, write latency, clone time)

**Exit criteria:** a single-tenant deployment can be installed from published release binaries or container images, operated and backed up by following the docs alone, and moved to another backend instance by the tested procedure, and tenant isolation and conformance tests pass in CI.

## Before the preview: first use

What people report about agents and git, answered before the preview ([ADR-0035](docs/adr/0035-first-use-before-preview.md)).

- [x] Connect an agent with one command, and list only the tools its token may call ([quickstart](docs/quickstart.md#connect-your-agent), [check](scripts/verify_connect.py))
- [x] Import an existing repository with documented steps, checked in CI ([steps](docs/quickstart.md#bring-an-existing-repository))
- [x] Edit part of a file without resending it ([operation](docs/api/operations.md#write-and-read))
- [x] Merge a branch without a checkout, with conflicts reported as data ([operation](docs/api/operations.md#merge-a-branch))
- [x] Keep agents from rewriting or deleting the default branch by accident, and make a moved branch recoverable ([how](docs/branch-lifecycle.md#recover-a-rewritten-or-deleted-branch))
- [x] Read the commit log without a clone ([operation](docs/api/operations.md#commit-history))

## Phase 3: Review and merge policy

Policy for what lands, with humans and agents treated differently. Built before Phase 2, and without depending on its derived-data index (ADR-0025).

- [ ] Enforce the human/agent identity distinction
- [ ] Approvals bound to a specific commit and dismissed when new commits arrive
- [ ] An agent's approval never satisfies a human-approval requirement
- [ ] Directory-level permissions
- [ ] Risk tiers determined by the change itself
- [ ] Policy hooks that external review tools can report into
- [ ] Merge gate driven by policy, without a global lock

**Exit criteria:** a repository can require human approval on chosen paths, accept agent-only merges on low-risk changes, and prove which commit each approval covered.

## Phase 2: History and scale

- [ ] Derived-data index: values computed from parent commits, eager or deferred
- [ ] Log, path history, and blame APIs built on the index
- [ ] Search API, including CJK text
- [ ] Repository event streams and webhooks
- [ ] Second storage backend (walgit is the first candidate)
- [ ] The move procedure from Phase 1b, run between two different backends
- [ ] Decide, in an ADR, whether an Ellinden-owned Scion-style storage engine is needed

**Exit criteria:** history queries need no clone, two backends pass the conformance suite, and a repository can be moved between them by the tested procedure.
