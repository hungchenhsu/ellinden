# Ellinden

> **Pre-alpha.** The agent layer works end to end: HTTP/MCP, signed Git authorization, idempotent writes, provenance, and ephemeral branches whose unreachable storage is reclaimed, with SQLite or Postgres metadata. Try the [latest preview](https://github.com/hungchenhsu/ellinden/releases) with the [local container quickstart](docs/quickstart.md). Do not keep data in it that you cannot recreate: a deployment cannot yet be moved to a newer storage format ([roadmap](ROADMAP.md)).

[繁體中文](README.zh-TW.md)

Ellinden is an open-source, agent-first layer for git repositories. Agents get an API and an MCP server to create repositories, write changes without a checkout, and use short-lived branches that clean up after themselves. Stock git keeps working. Storage is handled by pluggable open-source git storage engines, starting with [Enroute](https://github.com/enroute-sh/enroute).

## Try it locally

With Docker Engine 28+ and Compose v2:

```sh
curl -fLO https://github.com/hungchenhsu/ellinden/releases/download/v0.1.0-pre-alpha.1/ellinden-0.1.0-pre-alpha.1-compose.yaml
export COMPOSE_FILE=ellinden-0.1.0-pre-alpha.1-compose.yaml
docker compose up -d --wait
docker compose exec ellinden ellinden admin connect
```

The last command prints a token and the line that adds Ellinden to Claude Code or
Codex. Then ask your agent to create a repository and commit to it. No account and
no checkout are needed, and stock git can clone the result. The
[quickstart](docs/quickstart.md) covers other clients, existing repositories, and
branches that clean up after themselves. Only API and Git ports are published, on
loopback.
The Compose file names the published images by digest; the
[release notes](https://github.com/hungchenhsu/ellinden/releases) say how to verify them.
You can also [build from source](docs/quickstart.md#build-from-source).

Already running a forge? See how to [hand agent commits to Gitea for human review](docs/gitea-handoff.md).

## What agents can do

- **Connect with one command.** An agent sees only the tools that its token may call.
- **Change part of a file.** Send the lines to replace, not the whole file. The answer gives the file sizes before and after, so a file that was cut short stands out.
- **Merge without a checkout.** Conflicts come back as data that the agent can resolve in its next call. A dry run shows the result first.
- **Recover from a bad push.** Agents cannot rewrite or delete the default branch. When a push rewrites or deletes another branch, the old commit is kept for up to seven days and can be restored.
- **Read the history.** List commits, also for one file or directory, without a clone.
- **Retry safely.** A repeated write with the same key does not land twice.
- **Experiment and leave nothing behind.** Short-lived branches expire, and their storage is reclaimed.

Every operation is described in the [API contract](docs/api/operations.md).

## Why Ellinden

AI coding agents create repositories, branches, and commits faster than git hosting was built to handle. Two kinds of open-source servers exist today, and each covers part of what agent fleets need:

- **Forges** such as Gitea, Forgejo, and GitLab offer commit APIs and authentication. Gitea and GitLab also offer MCP servers, and GitLab offers service accounts. All of them keep each repository as git on server disks.
- **Object-storage engines** such as Enroute and walgit scale better. They leave authentication, tenancy, and policy to the application built on them.

Early agent-focused projects add some of the missing pieces, such as agent accounts or expiring repositories. Each is tied to a single storage design.

Ellinden is that application layer for agent fleets, over storage engines you can swap:

- tenant isolation
- separate identities for humans and agents
- ephemeral branches whose storage is reclaimed
- an agent API and MCP server
- provenance
- merge policy

Server-side history built on derived data comes in Phase 2, after merge policy. Mononoke and gitai already publish that capability, each tied to its own storage design; Mononoke describes itself as still in development.

[docs/comparison.md](docs/comparison.md) has the details and sources, as of December 2026.

## Goals

- **Agent-first API.** Create repositories, write changes, and read history through an API and MCP, without a checkout.
- **Git-compatible.** Stock `git` can `clone`, `fetch`, and `push`. With Enroute as the backend, this requires Git 2.50 or later.
- **Safe for agent fleets:**
  - tenant isolation and scoped, short-lived tokens
  - separate human and agent identities
  - ephemeral branches with a TTL and cleanup
  - idempotent writes and structured errors
  - machine output that does not depend on locale
- **Pluggable storage.** Storage engines sit behind one interface, and the first is Enroute.
- **Self-hostable.** The same software runs as a multi-tenant hosted service or as a single-tenant deployment you operate yourself.

## Roadmap

1. **Agent layer.** Tenants and tokens, an API and MCP server, changesets without a checkout, ephemeral branches, and git access, all over Enroute (Phase 1a, done). Production basics (Phase 1b) are nearly done; the [roadmap](ROADMAP.md) lists what is open.
2. **Review and merge policy (Phase 3).** Separate human and agent identities, approvals bound to commits, risk tiers, and policy hooks for external review tools.
3. **History and scale (Phase 2).** A derived-data index for log, path history, blame, and search, event streams, and a second storage backend.

The list is in the order of work. Phase numbers are kept from the original plan ([ADR-0025](docs/adr/0025-order-of-work.md)).

The full checklist is in [ROADMAP.md](ROADMAP.md). All design decisions: [docs/adr](docs/adr/README.md).

To build and verify the workspace, see [Development](docs/development.md).

## Prior art

Ellinden builds on ideas from these projects:

- Meta's [Sapling](https://github.com/facebook/sapling) and its server, [Mononoke](https://github.com/facebook/sapling/blob/main/eden/mononoke/README.md), especially the Bonsai changeset data model and derived data.
- Google's Piper.
- Anthropic's Scion, described in [Redesigning source control](https://www.anthropic.com/engineering/redesigning-source-control) (2026).
- [Jujutsu](https://github.com/jj-vcs/jj), especially first-class conflicts.

Ellinden does not contain code from any of these projects.

## License

Everything in this repository is Apache-2.0 ([LICENSE-APACHE](LICENSE-APACHE)): every crate and the documentation, except third-party files that carry their own notice. See [ADR-0024](docs/adr/0024-apache-only-licensing.md).

## Contributing

Contributions are welcome, including ones written with AI coding agents. Every commit needs a [DCO](https://developercertificate.org/) sign-off (`git commit -s`). See [CONTRIBUTING.md](CONTRIBUTING.md). Report security issues privately as described in [SECURITY.md](SECURITY.md).
