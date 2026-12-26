# Local container quickstart

This pre-alpha demo runs Ellinden and the pinned patched Enroute on your own
machine. It binds the API to `127.0.0.1:8080` and Git to `127.0.0.1:8083`.
Docker Engine 28+ and Docker Compose v2 are required. Stock git access needs
Git 2.50+, and the scripted demo needs Python 3.11+.

The walkthrough takes about five minutes with a published preview. Building from
source takes additional time and disk space.

## Start Ellinden

### Use a published preview

Download the Compose file of a release on the
[releases page](https://github.com/hungchenhsu/ellinden/releases) and select it for every
command on this page. It names both images by digest, and the release notes say how to
verify them. Connecting an agent needs nothing else. For example, for `0.1.0-pre-alpha.1`:

```sh
curl -fLO https://github.com/hungchenhsu/ellinden/releases/download/v0.1.0-pre-alpha.1/ellinden-0.1.0-pre-alpha.1-compose.yaml
export COMPOSE_FILE=ellinden-0.1.0-pre-alpha.1-compose.yaml
```

The [scripted demo](#run-the-scripted-demo) and the [backup script](backup.md) also need
the repository. Clone it, check out the release's tag, and put the Compose file into the
repository root.

Set `COMPOSE_FILE` again in every new shell: in a clone without it, `docker compose up`
builds from source and uses the same volumes. Where another guide names `compose.yaml`,
use the release's file instead.

### Build from source

Instead of the steps above, from the root of a clone, in a shell where `COMPOSE_FILE` is
not set:

```sh
docker compose build
```

The first build downloads Rust and compiles both services.

### Start the services

```sh
docker compose up -d --wait
```

The one-shot initializer creates private keys and SQLite metadata. Repeating
`up` preserves them, and an interrupted first initialization can be retried.
The images run as UID 10001 with a read-only root filesystem.
Metadata, Enroute storage, and the shared hook key use separate named volumes.
Enroute can read only the hook signing key, not Ellinden's database or response key.

Only the two authenticated public listeners have host port mappings. Backend gRPC
and signed hooks stay on a dedicated Docker bridge, and Enroute's internal
listener binds to container loopback. Keep these ports private. This configuration
is for a trusted local machine; remote hosting needs TLS and operational controls.
The Docker host and anyone allowed to attach a container to this network remain
trusted. The bridge uses Docker's default NAT/filtering rules; do not disable
them or enable unprotected routing. See Docker's [bridge isolation](https://docs.docker.com/engine/network/drivers/bridge/)
and [localhost port publishing](https://docs.docker.com/engine/network/port-publishing/)
contracts.

## Connect your agent

```sh
docker compose exec ellinden ellinden admin connect
```

This creates an agent identity and its token, and prints:

1. an `export ELLINDEN_TOKEN=...` line for the shell that starts your agent;
2. the command that adds Ellinden to Claude Code or Codex;
3. two `git config` lines, so that stock git can use the same token.

The client configuration refers to `ELLINDEN_TOKEN` and does not contain the token.
Then start the agent from that shell and ask it, for example:

> Create an Ellinden repository named hello, commit a README to it, and show me
> the commit.

The token lasts seven days in this local deployment. Run the command again for a new
one; earlier tokens stay valid until they expire. The end of the output shows how to
revoke the token or disable the agent. The `export` line can end up in your shell's
history file, so protect that file as you would the token.

Give a second agent its own identity with `--agent-name reviewer`, and limit what an
agent may do with `--scope repo:write` or `--scope repo:read`. The default,
`repo:admin`, can also create and delete repositories.

### Other clients

Cursor, in `~/.cursor/mcp.json` or the project's `.cursor/mcp.json`:

```json
{"mcpServers": {"ellinden": {"url": "http://127.0.0.1:8080/mcp", "headers": {"Authorization": "Bearer ${env:ELLINDEN_TOKEN}"}}}}
```

A project's `.mcp.json`, which Claude Code and GitHub Copilot read:

```json
{"mcpServers": {"ellinden": {"type": "http", "url": "http://127.0.0.1:8080/mcp", "headers": {"Authorization": "Bearer ${ELLINDEN_TOKEN}"}}}}
```

Any other client needs Streamable HTTP at `http://127.0.0.1:8080/mcp` and the header
`Authorization: Bearer <token>`. Clients that only support OAuth, such as hosted web
connectors, cannot connect. Only the Claude Code and Codex commands have been
tried here; the other two follow those clients' documentation.

### If it does not connect

| What you see | Cause |
| --- | --- |
| Connection refused | The services are not running: `docker compose ps` |
| `unauthenticated`, or HTTP 401 | The token expired, or `ELLINDEN_TOKEN` is not set where the agent runs. Applications started from the desktop do not see variables that a shell exports |
| Some tools are missing | The token's scope does not allow them |

### Bring an existing repository

Create the repository with the same default branch, then push to the `git_url` that
`create_repository` returns. You can ask the agent to do it, or run it yourself:

```sh
git remote add ellinden http://127.0.0.1:8083/local/project.git
git push ellinden --all
git push ellinden --tags
```

Ellinden does not touch the repository's hooks or its other remotes, and does not
keep the two copies in step afterwards.

## Run the scripted demo

The scripted agent shows the whole branch lifecycle and checks each step. It needs
Python and its own tenant and human credential. The credential file is ignored by
Git; keep it private.

```sh
python3 -m venv .venv-demo
.venv-demo/bin/python -m pip install -r examples/requirements.txt
umask 077
docker compose exec -T ellinden ellinden --json admin bootstrap \
  --tenant-slug demo --human-name Operator > .ellinden-bootstrap.json
.venv-demo/bin/python examples/agent-loop.py \
  --credential-file .ellinden-bootstrap.json
```

Run bootstrap once per tenant. For another demonstration, rerun only the example
script: it creates a unique repository. If the one-hour human token expires,
issue a replacement with the host admin commands in
[local development](local-development.md).

The example creates a separate agent identity and a five-minute, repo-scoped
write token. Through the official MCP Python client it creates a commit, checks
idempotent replay, reads the file, creates a five-second scratch branch, writes
an experiment, waits for expiry and compaction, and confirms the discarded commit
is absent from the new generation. It then clones the surviving commit with
stock Git and prints a JSON result. The checkout is under `.ellinden-demo/` and
contains `hello.txt`. It does not store the agent token in Git configuration.

Every operation and its request schema are listed in the
[HTTP/MCP contract](api/operations.md).

## Observe the lifecycle

The compose demo deliberately uses fast timings: a one-second maintenance tick,
a five-second automatic compaction delay or one pending expiry, a one-second
drain, and Enroute's one-second sweep with three-second retention. It stores
layers as files so reclamation can be inspected. These are demonstration settings,
not the [service defaults](branch-lifecycle.md#recovery-and-timing).

`get_reclamation` reports the active generation, pending expiries, stage, and
conflict/rescue refs. A completed compaction means Ellinden deleted the old backend
generation; Enroute's physical file sweep follows asynchronously. Retained refs
and rescue refs intentionally keep the objects they reach.

```sh
docker compose logs --tail 30 ellinden enroute
docker compose exec -T enroute ellinden-container list /var/lib/enroute/objects/data/repos \
  | grep '\.layer$'
```

For an automated check of container port mappings, credentials, key separation,
and physical old-generation cleanup, run the [compose verification script](../scripts/verify_compose.py)
after saving the example's JSON result:

```sh
.venv-demo/bin/python examples/agent-loop.py \
  --credential-file .ellinden-bootstrap.json > /tmp/ellinden-demo-result.json
python3 scripts/verify_compose.py --credential-file .ellinden-bootstrap.json \
  --result-file /tmp/ellinden-demo-result.json
```

## Stop and restart

```sh
docker compose down
docker compose up -d --wait
```

`down` keeps all data volumes. Startup recovers interrupted lifecycle operations.
To keep a copy first, follow [backup and restore](backup.md).
To deliberately erase this disposable deployment, `docker compose down --volumes`
removes its database, keys, and every repository. Do not use that command on data
you intend to retain.

Use [object storage](object-storage.md) to keep Enroute's objects in an
S3-compatible bucket. Use [local development](local-development.md) for
running the binaries directly,
and [branch lifecycle](branch-lifecycle.md) for recovery and timing details.
