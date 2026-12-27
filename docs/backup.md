# Backup and restore

Ellinden's state has two parts that must be backed up **together**: the metadata
store and the storage backend. The metadata store maps tenant and repository
names to backend repository IDs and generations ([ADR-0010](adr/0010-metadata-store.md)),
and the deployment keys are kept beside it. A backup of one part without the other
cannot be restored.

This procedure takes a **cold** backup of the local compose deployment
([quickstart](quickstart.md)). Both services stop while their volumes are
archived, so the archives are consistent with each other. Online backup is not
supported yet. A deployment that keeps Enroute's objects in a bucket is not
covered, and the script refuses it
([object storage](object-storage.md#backup)). **The script in `v0.1.0-pre-alpha.1` does
not refuse:** do not use that one with a bucket. The compose deployment uses SQLite; a deployment that keeps its
metadata in Postgres must back up that database with Postgres tools, stopped at
the same point as the backend, together with the whole deployment directory:
its keys, `ellinden.toml` and `postgres-url`.

## What is backed up

| Volume | Contents |
| --- | --- |
| `metadata` | SQLite metadata store (including its WAL), `responses.key`, the hook signing key pair, and `ellinden.toml` |
| `enroute-data` | Enroute's node state and object storage |

The `hook-key` volume is not archived. Initialization republishes it from the
restored metadata.

The archives contain every repository's source code and the deployment's private
keys. Store them encrypted, with access limited like the deployment itself.

## Back up

If the deployment runs a [published preview](quickstart.md#use-a-published-preview), set
`COMPOSE_FILE` in the shell first, here and for a restore. Without it, the script starts
the services again from `compose.yaml`, with images built from source.

```sh
python3 scripts/compose_backup.py backup ~/ellinden-backups/2026-11-10
```

The script refuses to run unless both services' containers exist, so it never
archives fresh empty volumes by mistake. It also refuses unless `bucket.uri` in the
`enroute` container's configuration is a plain `file:///` path, without variables or
escapes, inside the `enroute-data` volume. It stops `ellinden` and `enroute` and
streams each volume as a tar archive from a one-off container that uses the
deployment's own image and mount points. It checks that each archive holds a
complete state (the metadata database and keys, and Enroute's node state and
objects), writes `manifest.json` with each archive's SHA-256, and starts the services
again, also when the backup fails. Add `--no-restart` to leave them stopped.
The target directory must be new or empty.

`ellinden` stops on SIGINT. Enroute receives Docker's default stop signal and is
killed if it does not exit in time. Either way both services have stopped
before archiving begins, so the two archives describe the same moment.

## Restore

Restore with the same Ellinden and Enroute versions that made the backup, and note them
with it: the manifest does not record them. Enroute refuses to start on data in another
version's storage format ([ADR-0034](adr/0034-enroute-0-4-2.md)).

A restore writes only into empty volumes, so it never mixes a backup into
existing state. To replace a deployment, remove it deliberately first. This
erases its current data:

```sh
docker compose down --volumes
python3 scripts/compose_backup.py restore ~/ellinden-backups/2026-11-10
```

The script checks the archives against the manifest and for a complete state. It
refuses to continue while any container of the deployment exists. It then creates the
containers and volumes, and refuses in three more cases:

- `bucket.uri` does not pass the check above.
- The archives lack the objects directory that it names.
- A volume is not empty.

In these cases it removes the containers it created and leaves every volume as it was.
Otherwise it extracts each archive with its permissions preserved; the files belong to
the containers' unprivileged user. It then starts the deployment.

While it extracts, a marker in the metadata volume makes initialization refuse
to start. If a restore fails part way, the deployment therefore cannot be
started on partial state: run `docker compose down --volumes` and restore again. Startup recovers any
lifecycle operation that was interrupted when the backup was taken.

A restore returns every token, identity, and revocation to its state at backup
time. A token revoked **after** the backup is valid again until it expires.
Revoke or disable affected identities again right after restoring.

## Crash recovery

The metadata store runs SQLite in WAL mode with `synchronous = FULL`. On restart,
Ellinden marks interrupted operations retryable; a retry with the same
idempotency key returns the stored result, or `ref_conflict` when the commit
landed but its result was never recorded ([ADR-0012](adr/0012-api-transport-and-errors.md)).
Interrupted repository creation, deletion, and compaction resume at startup
([branch lifecycle](branch-lifecycle.md)).

Ellinden does not itself guarantee the backend's durability. The tests below kill
both processes after acknowledged writes and require every write to be present
after restart. They are evidence for the pinned versions, not a guarantee for
other storage configurations.

## Evidence

The [compose workflow](../.github/workflows/compose.yml) runs the agent loop,
then:

1. kills both services with `SIGKILL`, starts them, and repeats the isolation
   and content checks;
2. backs up with this script, removes the deployment and its volumes, restores
   into fresh volumes, and repeats the same checks with the credential and
   repository created before the backup.

The [durability test](../crates/ellinden-server/tests/durability.rs) runs in the
[patch workflow](../.github/workflows/enroute.yml) against the pinned Enroute,
with every layer in the object bucket. It kills Enroute with `SIGKILL` after
acknowledged writes and restarts it on the same directory. It then copies the
stopped metadata and Enroute directories, starts a deployment on the copy with
new ports, and requires the same file contents, idempotent replays, and
provenance, plus new writes that leave the original untouched. When this test
was written, leaving Enroute's node state or its object bucket out of the copy
made it fail; that negative check was run by hand, not in CI.

The compose checks after a crash or restore read the repository, list the tree
of the commit the agent loop wrote, and check tenant isolation and the active
generation's storage.
