# Object storage for Enroute (S3-compatible)

By default the local setups keep Enroute's objects in a directory
(`file://`). This guide moves them to an S3-compatible bucket. Only Enroute's
configuration changes. Ellinden's own configuration, its metadata store, and
its API stay the same, because Ellinden never reads the bucket
([ADR-0002](adr/0002-git-compatible-edge.md)).

Read [what was tested](#what-was-tested) before relying on this for data you
cannot lose.

## What goes where

| Place | Holds | With an S3 bucket |
| --- | --- | --- |
| Bucket | Repository layers, small records for cleaning them up, and the list of members that nodes use to find each other | In the object store |
| `node.data_dir` | Enroute's replicated log and node state | Still on a local disk that must persist |
| Ellinden metadata store | Tenants, tokens, repository and generation mapping, keys | Unchanged |

Moving to a bucket does not make the node disk disposable. Enroute's own
[storage documentation](https://github.com/enroute-sh/enroute/blob/b21941e7664c0c88ff97c6aeb989d13c132f32f9/docs/operate/storage-backends.md)
says a node that loses `data_dir` starts again as a new node and does not
recover its old identity. Ellinden has not tested recovering a deployment from
the bucket alone, so keep the node disk on persistent storage and back it up.

## Bucket requirements

- Use one bucket, or one prefix in a bucket, for one deployment. Never point
  two deployments at the same prefix.
- Keep the bucket private. Configure access control and encryption at rest in
  the storage provider; Enroute provides neither.
- Give the credentials read, write, list, and delete on that prefix. Enroute
  deletes layer objects when it reclaims storage.
- The service must honour conditional writes (`If-Match` and `If-None-Match`
  on PUT). Enroute changes repository state by compare-and-swap, so a service
  that ignores these headers can lose updates without an error.
  [CI checks](#what-was-tested) the tested service, one request at a time.
- Add a lifecycle rule that aborts incomplete multipart uploads after one day
  (`AbortIncompleteMultipartUpload`). Enroute's documentation asks for it:
  an interrupted large upload leaves parts that no listing shows.
- Do not add lifecycle rules that expire or move the objects themselves.
  Enroute decides when an object is no longer needed.

## Configure Enroute

Replace the `[bucket]` table. Backend options go in the URI query.
Credentials in the URI query are rejected.

```toml
[bucket]
uri = "s3://my-bucket/ellinden?region=us-east-1"

[bucket.credentials]
access_key_id = "${AWS_ACCESS_KEY_ID}"
secret_access_key = "${AWS_SECRET_ACCESS_KEY}"
```

For an S3-compatible service that is not AWS, add its endpoint:

```toml
[bucket]
uri = "s3://my-bucket/ellinden?endpoint=https://s3.example.net&region=us-east-1"
```

- `${NAME}` expands an environment variable when Enroute loads the file. A
  missing variable stops loading. Keep the secret out of the file and out of
  command-line arguments.
- `[bucket.credentials]` is optional. Without it, Enroute's object store
  client reads every `AWS_*` variable in its environment: static keys first,
  then web identity, ECS task, or EKS Pod Identity credentials, and finally
  the instance metadata service. Only environment keys and the metadata
  service fallback were observed in the test. Enroute's documentation prefers
  workload credentials, such as an instance role, over explicit keys.
- Keep unrelated `AWS_*` variables out of Enroute's environment. One such as
  `AWS_ENDPOINT_URL_S3` changes where requests go.
- `allow_http=true` permits a plain HTTP endpoint. Use it only for a store on
  loopback or a private network. Without TLS, the credentials' signatures and
  all repository contents cross the network unencrypted.
- Leave the rest of the file as it is: all four hooks enabled and
  `git.create_on_push = false`
  ([local development](local-development.md#start-both-processes)).

### Native processes

Start from [examples/enroute-local.toml](../examples/enroute-local.toml) and
change `[bucket]` as above. Export `AWS_ACCESS_KEY_ID` and
`AWS_SECRET_ACCESS_KEY` from your secret store, not by typing the values into
a command, then start Enroute as in
[local development](local-development.md#start-both-processes):

```sh
ELLINDEN_DATA_DIR="$PWD/.ellinden" \
ENROUTE_HOOK_SIGNING_KEY="$(cat .ellinden/hook-signing.pem)" \
  target/enroute/target/debug/enroute \
  --config "file://$PWD/enroute-s3.toml" serve
```

### Compose

The image contains [deploy/enroute.toml](../deploy/enroute.toml). Copy it,
change `[bucket]`, and mount the copy over it with an override file:

```yaml
# compose.s3.yaml
services:
  enroute:
    environment:
      AWS_ACCESS_KEY_ID: ${AWS_ACCESS_KEY_ID:?set AWS_ACCESS_KEY_ID}
      AWS_SECRET_ACCESS_KEY: ${AWS_SECRET_ACCESS_KEY:?set AWS_SECRET_ACCESS_KEY}
    volumes:
      - ./enroute-s3.toml:/etc/enroute.toml:ro
```

```sh
export COMPOSE_FILE=compose.yaml:compose.s3.yaml
docker compose up -d --wait
```

Keep `COMPOSE_FILE` set for every later `docker compose` command. A command
that reads only `compose.yaml` recreates the `enroute` container from the
image's `file://` configuration, on top of node state that belongs to the
bucket. The test passed both files with `-f`; `COMPOSE_FILE` is Compose's
documented equivalent.

The mounted file must be readable by UID 10001, which the container runs as.

`deploy/enroute.toml` also has a `[layers]` table for the quickstart: every
push is uploaded as a layer (`inline_layer = 0`), with a one-second sweep and
three-second retention. Removing the table from your copy restores Enroute's
defaults, which this guide's test did not use.

The `enroute-data` volume still holds the node state. Use this for a new
deployment only. Changing the URI of an existing deployment does not move its
repositories, and removing its volumes deletes them.

## Check the connection

```sh
enroute diagnose --config "file://$PWD/enroute-s3.toml"
```

The line `ok    object store: reachable` means Enroute can reach the store and
read the prefix with these credentials. It does not check write or delete
permission; the agent loop below does.
The command needs the same environment variables as `serve`. Before the node
runs, its `/status` check fails; that is expected. Typical failures:

| Output | Cause |
| --- | --- |
| `403 Forbidden` with `SignatureDoesNotMatch` (observed), or another 403 such as `InvalidAccessKeyId` | Wrong key or secret |
| A long wait, then an error naming `169.254.169.254` | No credentials found, so Enroute tried the instance metadata service |

Then run the agent loop from the [quickstart](quickstart.md). It writes,
expires a branch, waits for reclamation, and clones with stock Git.

## Reclamation in a bucket

When Ellinden compacts a repository it deletes the old backend generation
([branch lifecycle](branch-lifecycle.md)). Enroute's sweep then deletes that
generation's layer objects from the bucket. With Enroute's defaults the sweep
runs every hour and keeps an unnamed layer for six hours, so storage is
returned hours after compaction, not at once.

After the sweep, a marker of the old generation remains under `data/trash/`. If
Enroute had replaced layers in that generation, a small `sweep` record remains
under `data/repos/` too.

## Backup

[Backup and restore](backup.md) covers the `file://` deployment only.
`scripts/compose_backup.py` archives the two volumes, which do not hold the bucket's
objects, so it reads the configuration in the `enroute` container and refuses an S3
deployment before it stops anything.

**Earlier versions of the script do not refuse.** They archive the metadata and the node
state, report success, and leave every repository layer out. Such a backup cannot be
restored on its own. The current script refuses to restore one that has no objects
directory.

There is no tested procedure for an operator yet. Back up an S3 deployment by hand: stop
`ellinden` and `enroute`, then copy the metadata store, the node disk, and the
bucket prefix at that same stopped point, and keep the three together. The integration
tests restore from such a copy, made [inside one bucket](#what-was-tested). It has not been
tried with your storage provider's tools.

## What was tested

**In CI, with the pinned Enroute 0.4.2.** The
[patch workflow](../.github/workflows/enroute.yml) runs Ellinden's Enroute integration
suites with one Enroute node and SeaweedFS 4.57 on loopback, over plain HTTP with an
enforced access key. They use a debug build of Enroute, not the released image, and SQLite
metadata. Every layer goes to the bucket (`inline_layer = 0`), and the
workflow fails if a suite stored none there. The suites cover:

- the storage adapter and the [conformance suite](development.md#backend-conformance-suite);
- the shared operations, HTTP, MCP, and signed Git authorization;
- branch expiry, and an old generation's layers disappearing from the bucket after
  compaction, with a sweep every 100 ms;
- `SIGKILL` of Enroute and a restart on the same bucket;
- a cold copy: with everything stopped, the metadata, the node state and the bucket prefix
  are copied, the prefix to another one in the same bucket. A deployment on the copies
  serves the same data and stores its new layers under its own prefix, and no object is
  added to the original prefix or removed from it.

The workflow first checks that the store refuses a wrong secret, a second creation with
`If-None-Match: *`, and an `If-Match` update with an old ETag. It makes these requests one
after another, not concurrently.

**By hand, on 2026-12-11, with Enroute 0.3.0** and the same SeaweedFS version, once each:

- The quickstart's agent loop passed with native processes, and with the compose deployment
  through `host.docker.internal` on Docker Desktop for macOS.
- `enroute diagnose` passed with credentials in `[bucket.credentials]` and with credentials
  only in the environment, and failed as described above with a wrong secret and with none.

On 2026-12-23 the Enroute image, still with 0.3.0, reached AWS S3 over TLS with its own root
certificates, and S3 refused the made-up access key.

Not tested:

- With the pinned Enroute 0.4.2: the compose deployment with a bucket, `enroute diagnose`,
  credentials only in the environment, and the image reaching a store over TLS.
- The compose deployment with a bucket on a Linux Docker host.
- Postgres metadata together with a bucket.
- Reading and writing AWS S3, any other provider, or any endpoint over TLS, and
  workload credentials.
- Conditional writes that arrive at the same time.
- The `gs://` and `az://` stores that Enroute also accepts.
- More than one Enroute node.
- Loss of the node disk, and a restore from another bucket or from a downloaded copy.
- Enroute's default `inline_layer` and sweep timings with a bucket, and performance.
- `scripts/verify_compose.py`, which inspects the `file://` layout.
