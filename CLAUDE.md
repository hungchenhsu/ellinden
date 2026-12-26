# Ellinden: agent entry point

This file is the single source of truth for repository rules and the repository map. Claude Code reads it directly; other agents reach it through `AGENTS.md`. Keep it short: decisions belong in `docs/adr/`, plans in `ROADMAP.md`.

## 1. What this is and where it stands

- Ellinden is an open-source, agent-first layer for git repositories, written in Rust, over pluggable git storage engines (Enroute first). Its code name was `cambium` ([ADR-0027](docs/adr/0027-product-name.md)); ADRs before 0027 still use it.
- **The gap it fills:** forges and object-storage git engines each cover part of what agent fleets need ([docs/comparison.md](docs/comparison.md)). Ellinden combines the rest into one lifecycle over storage engines that can be swapped: tenant isolation, human and agent identities, ephemeral branches whose storage is reclaimed, an agent API and MCP server, provenance, and merge policy. Judge every scope decision against this gap. Do not rebuild what a storage backend already does well.
- **Stage:** Phase 1a is implemented, and most of Phase 1b; `ROADMAP.md` lists the open items. A local container quickstart and an MCP agent example exercise the complete slice. The order of work is Phase 1b, then Phase 3, then Phase 2 (ADR-0025); after the product rename (ADR-0027), a pre-alpha preview comes before the move procedure (ADR-0028). The first preview, `0.1.0-pre-alpha.1`, is published. The move procedure waits for early feedback, and a new ADR then orders the remaining work. See `ROADMAP.md`.
- The repository is public. Contributions follow `CONTRIBUTING.md` and require a DCO sign-off.

## 2. Language

Everything committed to this repository is in English: code, comments, documentation, commit messages, pull request text, and issue and review replies. The only exception is README translations (`README.<locale>.md`), which change in the same commit as `README.md`. For anything committed here, this rule overrides personal agent defaults.

## 3. Repository map

- `README.md`, `README.zh-TW.md`: public introduction. Keep the translation in sync.
- `ROADMAP.md`: phase checklist. Check items off in the pull request that completes them.
- `docs/comparison.md`: dated comparison with existing projects. Update it, with sources, when the landscape changes.
- `docs/adr/`: architecture decision records, indexed in `docs/adr/README.md`. An accepted ADR's decision is never rewritten; a new ADR supersedes it, and only the old ADR's Status line changes.
- `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, `SECURITY.md`: community policies.
- `docs/TECH_DEBT_REGISTER.md`: known gaps and deferred work, each with what closes it.
- `.github/`: issue and pull request templates, `CODEOWNERS`, and the workflows (listed in `.claude/judgment-overlay.md`).
- `crates/`: protocol, backend contracts, conformance fixtures, SQLite and Postgres store, Enroute adapter, shared operations, CLI, and the helper inside the container images. Layout and boundaries: `docs/development.md`.
- `vendor/enroute/`: the pinned Enroute revision and Ellinden's patch to it; `scripts/prepare_enroute.py` checks out and patches the source.
- `docs/benchmarks.md` and `scripts/benchmark_backends.py`: the local comparison with Enroute alone and stock Git.
- `compose.yaml`, `Dockerfile`, `deploy/`, and `docs/quickstart.md`: local container deployment; `examples/agent-loop.py` and `scripts/verify_compose.py` verify the agent loop and network/storage boundaries.
- `docs/releasing.md`, `release/`, `.github/workflows/release-build.yml`, and `.github/workflows/publish.yml`: how a preview is built, approved and published, its release notes, and the list of abandoned versions.
- `docs/object-storage.md`: keeping Enroute's objects in an S3-compatible bucket, and what was tested.
- `examples/gitea-handoff/`: local demo that hands agent commits from Ellinden to a Gitea pull request; run end to end by hand, not covered by CI.
- `docs/gitea-handoff.md`: using Ellinden alongside an existing forge, and the handoff's limits.
- `scripts/check_licenses.py`, `deny.toml`, `deny-enroute.toml`: the workspace license rule, and the license and advisory policies for the workspace and for the Enroute that releases ship.
- `scripts/root_certificates.py`: the root certificates in the Enroute image (ADR-0033).
- `scripts/third_party_notices.py`: license texts and notices of the crates in each release binary.
- `scripts/package_self_host.py` and `docs/self-host-packaging.md`: the native self-host archives, checked in CI and attached to releases.
- `LICENSE-APACHE`: the verbatim license text. Never edit it. Everything in the repository is Apache-2.0, except third-party files that carry their own notice (ADR-0024).
- `AGENTS.md`: thin adapter for other agents, plus the Codex review guidelines.
- `.claude/judgment-overlay.md`: caution domains, verification commands, permissions, and where lessons go.

## 4. Environment

Rust **1.99.1** is pinned in `rust-toolchain.toml` (edition 2024, resolver 3). All crates live under `crates/`; `docs/development.md` records their responsibilities. Python 3.11.4+, Git 2.50+, and cargo-deny 0.20.2 are required for the checks.

```sh
cargo fmt --all -- --check
cargo clippy --workspace --all-targets --all-features --locked -- -D warnings
cargo test --workspace --all-features --locked
python3 scripts/check_licenses.py
python3 -m unittest discover -s scripts/tests -v
git diff --check
```

## 5. Project rules

- **Licensing (ADR-0024).** Every crate declares `license = "Apache-2.0"`, and third-party dependencies follow the ADR-0024 allow-list, which admits no copyleft license. Never copy code from copyleft projects such as Sapling and Mononoke, even where the licenses would be compatible.
- **Prior art.** When a design borrows from another project, credit it in the README's "Prior art" section or in the relevant ADR.
- **Storage backends (ADR-0002).** Ellinden's own state never lives in a backend. A backend's own API, such as Enroute's gRPC listener, is never reachable by anything except Ellinden.
- **Machine output.** API, MCP, and CLI `--json` output is never translated and never depends on locale (ADR-0004, ADR-0005).
- **Commits.** Use Conventional Commits in English (`type(scope): description`) and sign off with `git commit -s`. Branch names follow `<type>/<short-description>`.
- **Public repository.** Never commit secrets, credentials, personal data, internal URLs, pricing, customer information, or business strategy.

## 6. Reading order for every task

This file, then `.claude/judgment-overlay.md`, then the ADRs relevant to the task, then `ROADMAP.md` for scope.
