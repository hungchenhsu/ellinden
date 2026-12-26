"""Back up or restore the local compose deployment's state volumes.

Ellinden's metadata and Enroute's storage must be backed up together, because
the metadata store maps names to backend repository IDs (ADR-0010). This script
takes a cold backup: it stops both services, archives each volume through the
deployment's own images and mount points, and starts the services again.

  python3 scripts/compose_backup.py backup  BACKUP_DIR
  python3 scripts/compose_backup.py restore BACKUP_DIR

`restore` writes only into empty volumes. To restore over an existing
deployment, first remove it deliberately with `docker compose down --volumes`.
If a restore fails part way, initialization refuses to start the partial state;
remove it with `docker compose down --volumes` and restore again.
Both commands refuse a deployment whose Enroute keeps its objects anywhere but
in its own volume, such as an S3 bucket: the archives would lack them.
The hook-key volume is not archived: initialization republishes it from the
restored metadata. See docs/backup.md.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import posixpath
import re
import subprocess
import tarfile
import tomllib


ROOT = Path(__file__).resolve().parents[1]
MANIFEST = "manifest.json"
FORMAT = 1
ENROUTE_VOLUME = "/var/lib/enroute"
# The file that the image's entry point passes to Enroute.
ENROUTE_CONFIG = "/etc/enroute.toml"
# Archive name, the compose service whose image and mounts are used, the
# volume's mount point in that service, and entries a complete archive holds.
VOLUMES = (
    (
        "metadata", "ellinden", "/var/lib/ellinden",
        (
            "state/metadata.sqlite", "state/responses.key",
            "state/hook-signing.pem", "state/hook-public.pem",
            "state/ellinden.toml",
        ),
    ),
    ("enroute-data", "enroute", ENROUTE_VOLUME, ("node",)),
)
# Written into the metadata volume before extraction and removed only after
# every archive is in place. Initialization refuses to start while it exists,
# so a failed restore cannot be started by accident.
BEGIN, FINISH = "begin-restore", "finish-restore"
# The images' own helper, crates/ellinden-container, and its answer "no".
HELPER = "ellinden-container"
NO = 3


def compose(*args: str, stdin=None, stdout=None) -> None:
    subprocess.run(
        ["docker", "compose", *args], cwd=ROOT, check=True, stdin=stdin, stdout=stdout
    )


def containers(*services: str) -> str:
    return subprocess.run(
        ["docker", "compose", "ps", "--all", "--quiet", *services],
        cwd=ROOT, check=True, text=True, stdout=subprocess.PIPE,
    ).stdout.strip()


def in_volume(service: str, *command: str, stdin=None, stdout=None) -> None:
    """Run a helper command in a one-off container of the service.

    Archives stream over stdin and stdout, so the host directory needs no
    permissions for the containers' unprivileged user.
    """
    compose(
        "run", "--rm", "--no-deps", "-T", "--entrypoint", HELPER,
        service, *command, stdin=stdin, stdout=stdout,
    )


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def objects_directory() -> str:
    """Where Enroute keeps repository layers, relative to its archived volume.

    Refuses a deployment that keeps them anywhere else. The configuration comes
    from the existing container and not from the compose files, because this
    command may have been given other files than the ones that created it.
    """
    stream = subprocess.run(
        ["docker", "compose", "cp", "--follow-link", f"enroute:{ENROUTE_CONFIG}", "-"],
        cwd=ROOT, check=True, stdout=subprocess.PIPE,
    ).stdout
    try:
        with tarfile.open(fileobj=io.BytesIO(stream)) as archive:
            contents = next(
                archive.extractfile(member).read() for member in archive if member.isfile()
            )
        uri = tomllib.loads(contents.decode())["bucket"]["uri"]
        # Enroute expands variables and decodes escapes, which this script does not.
        plain = re.fullmatch(r"file://(/[^$%?#]+)", uri)
    except (tarfile.TarError, StopIteration, ValueError, LookupError, TypeError):
        raise SystemExit(
            f"Cannot read bucket.uri from {ENROUTE_CONFIG} in the enroute container"
        ) from None
    directory = posixpath.normpath(plain[1]) if plain else ""
    if not directory.startswith(f"{ENROUTE_VOLUME}/"):
        # The message leaves out the URI, which may name a private bucket or endpoint.
        raise SystemExit(
            f"bucket.uri in the enroute container is not a plain file:// path inside "
            f"{ENROUTE_VOLUME}, so this script cannot back up or restore Enroute's objects; "
            "see docs/object-storage.md#backup"
        )
    return posixpath.relpath(directory, ENROUTE_VOLUME)


def check_archive(path: Path, required: tuple[str, ...]) -> None:
    """Refuse an archive that does not hold a complete deployment's state."""
    try:
        with tarfile.open(path) as archive:
            names = {name.removeprefix("./").rstrip("/") for name in archive.getnames()}
    except tarfile.TarError:
        raise SystemExit(f"{path.name} is not a readable tar archive") from None
    missing = [
        name for name in required
        if name not in names and not any(entry.startswith(f"{name}/") for entry in names)
    ]
    if missing:
        raise SystemExit(f"{path.name} lacks {', '.join(missing)}; it is not a complete backup")


def backup(directory: Path, restart: bool) -> None:
    # Without both services' containers, `run` would back up fresh empty volumes.
    for service in ("ellinden", "enroute"):
        if not containers(service):
            raise SystemExit(
                f"No {service} container exists in this compose project; nothing to back up"
            )
    objects = objects_directory()
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    if any(directory.iterdir()):
        raise SystemExit(f"{directory} is not empty; choose a new directory")
    directory.chmod(0o700)
    compose("stop", "ellinden", "enroute")
    try:
        archives = {}
        for name, service, mount, required in VOLUMES:
            path = directory / f"{name}.tar"
            with path.open("xb") as output:
                path.chmod(0o600)
                in_volume(service, "archive", mount, stdout=output)
                output.flush()
                os.fsync(output.fileno())
            check_archive(path, required + ((objects,) if service == "enroute" else ()))
            archives[name] = sha256(path)
        manifest = {"format": FORMAT, "archives": archives}
        with (directory / MANIFEST).open("x") as output:
            os.chmod(output.fileno(), 0o600)
            output.write(json.dumps(manifest, sort_keys=True) + "\n")
            output.flush()
            os.fsync(output.fileno())
    finally:
        # A failed backup must not leave the deployment stopped.
        if restart:
            compose("up", "-d", "--wait")
    print(json.dumps({"backup": str(directory), **manifest}, sort_keys=True))


def restore(directory: Path) -> None:
    manifest = json.loads((directory / MANIFEST).read_text())
    if manifest.get("format") != FORMAT:
        raise SystemExit("Unknown backup format")
    if set(manifest["archives"]) != {name for name, *_ in VOLUMES}:
        raise SystemExit("The backup does not contain every state volume")
    for name, *_, required in VOLUMES:
        path = directory / f"{name}.tar"
        if sha256(path) != manifest["archives"][name]:
            raise SystemExit(f"{name}.tar does not match the manifest")
        check_archive(path, required)
    # Refuse before touching anything while any container of the project exists.
    if containers():
        raise SystemExit(
            "The deployment still exists; remove it with `docker compose down --volumes` first"
        )
    compose("create")
    try:
        # An archive without the directory that this deployment reads was made
        # from one with a bucket, before the backup refused it.
        check_archive(directory / "enroute-data.tar", (objects_directory(),))
        for name, service, mount, _ in VOLUMES:
            # Refuse to mix a backup into existing state.
            try:
                in_volume(service, "is-empty", mount)
            except subprocess.CalledProcessError as error:
                if error.returncode == NO:
                    raise SystemExit(
                        f"The {name} volume is not empty; remove the deployment first"
                    ) from None
                raise
    except BaseException:
        # Only this command's new containers exist. Without them, the next try is
        # not told to delete volumes, which may have held state before. A failure
        # here must not hide the refusal, so its result is not checked.
        subprocess.run(["docker", "compose", "rm", "--force"], cwd=ROOT)
        raise
    in_volume("ellinden", BEGIN)
    for name, service, mount, _ in VOLUMES:
        with (directory / f"{name}.tar").open("rb") as source:
            size = str(os.fstat(source.fileno()).st_size)
            in_volume(service, "extract", mount, size, stdin=source)
    in_volume("ellinden", FINISH)
    compose("up", "-d", "--wait")
    print(json.dumps({"restored": str(directory)}, sort_keys=True))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("backup", help="stop, archive, and restart")
    create.add_argument("directory", type=Path)
    create.add_argument(
        "--no-restart", action="store_true", help="leave the services stopped"
    )
    load = commands.add_parser("restore", help="restore into empty volumes and start")
    load.add_argument("directory", type=Path)
    args = parser.parse_args()
    directory = args.directory.resolve()
    if args.command == "backup":
        backup(directory, restart=not args.no_restart)
    else:
        restore(directory)


if __name__ == "__main__":
    main()
