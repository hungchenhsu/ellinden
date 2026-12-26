"""Test the compose backup script's safety checks without Docker."""

import importlib.util
import io
import json
from pathlib import Path
import subprocess
import tarfile
import tempfile
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location(
    "compose_backup", ROOT / "scripts" / "compose_backup.py",
)
assert SPEC is not None and SPEC.loader is not None
BACKUP = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(BACKUP)

COMPLETE = {
    "ellinden": {
        "state/metadata.sqlite": b"metadata",
        "state/responses.key": b"key",
        "state/hook-signing.pem": b"private",
        "state/hook-public.pem": b"public",
        "state/ellinden.toml": b"config",
    },
    "enroute": {"node/state": b"node", "objects/layer": b"layer"},
}


CONFIG = '[bucket]\nuri = "file:///var/lib/enroute/objects"\n'
BUCKET = '[bucket]\nuri = "s3://private-name/prefix?region=us-east-1"\n'


def archive(files: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w") as output:
        for name, data in files.items():
            info = tarfile.TarInfo(f"./{name}")
            info.size = len(data)
            output.addfile(info, io.BytesIO(data))
    return buffer.getvalue()


class FakeDocker:
    """A compose project with per-service volume contents.

    `archive` streams a real archive of the service's volume; `extract`
    records which bytes were extracted into which service and mount point.
    `config` is the file in the enroute container.
    """

    def __init__(
        self, volumes=None, containers="abc123\n", nonempty=(), probe_failure=None, config=CONFIG,
        cleanup_code=0,
    ):
        self.cleanup_code = cleanup_code
        self.config = config
        self.volumes = COMPLETE if volumes is None else volumes
        self.containers = containers
        self.nonempty = set(nonempty)
        self.probe_failure = probe_failure
        self.calls: list[list[str]] = []
        self.events: list[tuple] = []

    def __call__(self, command, cwd=None, check=False, text=False, stdin=None, stdout=None):
        self.calls.append(command)
        args = command[2:]
        if args[:3] == ["ps", "--all", "--quiet"]:
            return subprocess.CompletedProcess(command, 0, stdout=self.containers)
        if args[:1] == ["cp"]:
            assert args[1:] == ["--follow-link", "enroute:/etc/enroute.toml", "-"]
            return subprocess.CompletedProcess(
                command, 0, stdout=archive({"enroute.toml": self.config.encode()}),
            )
        if args[:1] == ["run"]:
            index = args.index("--entrypoint")
            program, service, rest = args[index + 1], args[index + 2], args[index + 3:]
            assert program == "ellinden-container"
            if rest[0] == "archive":
                stdout.write(archive(self.volumes[service]))
                self.events.append(("archive", service, rest[1]))
            elif rest[0] == "extract":
                data = stdin.read()
                assert rest[2] == str(len(data))
                self.events.append(("extract", service, rest[1], data))
            elif rest[0] == "is-empty":
                if self.probe_failure is not None:
                    raise subprocess.CalledProcessError(self.probe_failure, command)
                if service in self.nonempty:
                    raise subprocess.CalledProcessError(3, command)
            else:
                kind = {"begin-restore": "create", "finish-restore": "remove"}[rest[0]]
                self.events.append((f"sentinel-{kind}", service))
            return subprocess.CompletedProcess(command, 0)
        self.events.append(("compose", *args))
        if args[0] == "rm" and self.cleanup_code:
            if check:
                raise subprocess.CalledProcessError(self.cleanup_code, command)
            return subprocess.CompletedProcess(command, self.cleanup_code)
        return subprocess.CompletedProcess(command, 0, stdout="")


class ComposeBackupTests(unittest.TestCase):
    def setUp(self) -> None:
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.backup = Path(self.directory.name) / "backup"

    def run_backup(self, docker: FakeDocker, restart: bool = True) -> None:
        with patch.object(BACKUP.subprocess, "run", docker), patch("builtins.print"):
            BACKUP.backup(self.backup, restart=restart)

    def run_restore(self, docker: FakeDocker) -> None:
        with patch.object(BACKUP.subprocess, "run", docker), patch("builtins.print"):
            BACKUP.restore(self.backup)

    def test_backup_stops_both_services_archives_each_volume_and_restarts(self) -> None:
        docker = FakeDocker()
        self.run_backup(docker)
        compose = [event for event in docker.events if event[0] == "compose"]
        self.assertEqual(compose[0], ("compose", "stop", "ellinden", "enroute"))
        self.assertEqual(compose[-1], ("compose", "up", "-d", "--wait"))
        self.assertEqual(
            [event for event in docker.events if event[0] == "archive"],
            [("archive", "ellinden", "/var/lib/ellinden"), ("archive", "enroute", "/var/lib/enroute")],
        )
        self.assertEqual((self.backup / "metadata.tar").read_bytes(), archive(COMPLETE["ellinden"]))
        self.assertEqual((self.backup / "enroute-data.tar").read_bytes(), archive(COMPLETE["enroute"]))
        manifest = json.loads((self.backup / "manifest.json").read_text())
        self.assertEqual(set(manifest["archives"]), {"metadata", "enroute-data"})
        for path in self.backup.iterdir():
            self.assertEqual(path.stat().st_mode & 0o777, 0o600, path)
        self.assertEqual(self.backup.stat().st_mode & 0o777, 0o700)

    def test_no_restart_leaves_the_services_stopped(self) -> None:
        docker = FakeDocker()
        self.run_backup(docker, restart=False)
        self.assertNotIn(("compose", "up", "-d", "--wait"), docker.events)

    def test_backup_refuses_a_missing_deployment_before_stopping_anything(self) -> None:
        docker = FakeDocker(containers="")
        with self.assertRaises(SystemExit):
            self.run_backup(docker)
        self.assertEqual(docker.events, [])

    def test_backup_of_empty_volumes_fails_and_still_restarts(self) -> None:
        docker = FakeDocker(volumes={"ellinden": {}, "enroute": {}})
        with self.assertRaises(SystemExit):
            self.run_backup(docker)
        self.assertEqual(docker.events[-1], ("compose", "up", "-d", "--wait"))
        self.assertFalse((self.backup / "manifest.json").exists())

    def test_backup_refuses_objects_outside_the_volume_before_any_change(self) -> None:
        for uri in (
            "s3://private-name/prefix?region=us-east-1", "gs://private-name", "memory:///",
            "file:///srv/private-name", "file:///var/lib/enroute",
            "file:///var/lib/enroute/../private-name", "file:///var/lib/enroute-private-name",
            "/srv/private-name", "${BUCKET}/private-name", "",
            "file:///var/lib/enroute/${PRIVATE}/private-name",
            "file:///var/lib/enroute/%2e%2e/private-name",
            "${BUCKET}/private-name?endpoint=https://private-name",
        ):
            with self.subTest(uri):
                docker = FakeDocker(config=f'[bucket]\nuri = "{uri}"\n')
                with self.assertRaisesRegex(SystemExit, "not a plain file:// path inside /var/lib/enroute") as refusal:
                    self.run_backup(docker)
                self.assertNotIn("private-name", str(refusal.exception))
                self.assertEqual(docker.events, [])
                self.assertFalse(self.backup.exists())

    def test_backup_refuses_a_configuration_it_cannot_read(self) -> None:
        for config in ("", "[bucket]\n", "[bucket]\nuri = 1\n", "bucket = 1\n", "not toml"):
            with self.subTest(config):
                docker = FakeDocker(config=config)
                with self.assertRaisesRegex(SystemExit, "Cannot read bucket.uri"):
                    self.run_backup(docker)
                self.assertEqual(docker.events, [])

    def test_backup_requires_the_objects_directory_that_enroute_uses(self) -> None:
        moved = '[bucket]\nuri = "file:///var/lib/enroute/other/place"\n'
        docker = FakeDocker(config=moved)
        with self.assertRaisesRegex(SystemExit, "lacks other/place"):
            self.run_backup(docker)
        self.assertEqual(docker.events[-1], ("compose", "up", "-d", "--wait"))
        self.assertFalse((self.backup / "manifest.json").exists())

    def test_backup_refuses_a_nonempty_directory(self) -> None:
        self.backup.mkdir()
        (self.backup / "old").write_text("x")
        docker = FakeDocker()
        with self.assertRaises(SystemExit):
            self.run_backup(docker)
        self.assertFalse(any(event[0] == "compose" for event in docker.events))

    def test_restore_puts_each_archive_into_its_own_volume_behind_a_sentinel(self) -> None:
        self.run_backup(FakeDocker())
        docker = FakeDocker(containers="")
        self.run_restore(docker)
        steps = [event[:3] if event[0] == "extract" else event for event in docker.events]
        self.assertEqual(
            steps,
            [
                ("compose", "create"),
                ("sentinel-create", "ellinden"),
                ("extract", "ellinden", "/var/lib/ellinden"),
                ("extract", "enroute", "/var/lib/enroute"),
                ("sentinel-remove", "ellinden"),
                ("compose", "up", "-d", "--wait"),
            ],
        )
        payloads = {event[1]: event[3] for event in docker.events if event[0] == "extract"}
        self.assertEqual(payloads["ellinden"], archive(COMPLETE["ellinden"]))
        self.assertEqual(payloads["enroute"], archive(COMPLETE["enroute"]))

    def test_restore_refuses_an_existing_deployment_before_any_change(self) -> None:
        self.run_backup(FakeDocker())
        docker = FakeDocker(containers="0123abcd\n")
        with self.assertRaises(SystemExit):
            self.run_restore(docker)
        self.assertEqual(docker.events, [])

    def test_restore_refuses_nonempty_volumes_before_extracting(self) -> None:
        self.run_backup(FakeDocker())
        docker = FakeDocker(containers="", nonempty={"enroute"})
        with self.assertRaises(SystemExit):
            self.run_restore(docker)
        self.assertEqual(docker.events, [("compose", "create"), ("compose", "rm", "--force")])

    def test_restore_into_a_deployment_with_a_bucket_is_refused_before_extracting(self) -> None:
        self.run_backup(FakeDocker())
        docker = FakeDocker(containers="", config=BUCKET)
        with self.assertRaisesRegex(SystemExit, "not a plain file:// path inside /var/lib/enroute"):
            self.run_restore(docker)
        self.assertEqual(docker.events, [("compose", "create"), ("compose", "rm", "--force")])

    def test_a_failed_cleanup_does_not_hide_why_the_restore_was_refused(self) -> None:
        self.run_backup(FakeDocker())
        docker = FakeDocker(containers="", config=BUCKET, cleanup_code=1)
        with self.assertRaisesRegex(SystemExit, "not a plain file:// path"):
            self.run_restore(docker)

    def test_restore_refuses_an_old_backup_that_lacks_the_objects(self) -> None:
        self.run_backup(FakeDocker())
        path = self.backup / "enroute-data.tar"
        path.write_bytes(archive({"node/state": b"node"}))
        manifest_path = self.backup / "manifest.json"
        manifest = json.loads(manifest_path.read_text())
        manifest["archives"]["enroute-data"] = BACKUP.sha256(path)
        manifest_path.write_text(json.dumps(manifest))
        docker = FakeDocker(containers="")
        with self.assertRaisesRegex(SystemExit, "lacks objects"):
            self.run_restore(docker)
        self.assertEqual(docker.events, [("compose", "create"), ("compose", "rm", "--force")])

    def test_a_failed_emptiness_probe_is_not_reported_as_a_nonempty_volume(self) -> None:
        self.run_backup(FakeDocker())
        docker = FakeDocker(containers="", probe_failure=125)
        with self.assertRaises(subprocess.CalledProcessError):
            self.run_restore(docker)

    def test_restore_rejects_modified_incomplete_or_unknown_backups(self) -> None:
        for damage in ("tampered", "incomplete", "format"):
            with self.subTest(damage):
                self.setUp()
                self.run_backup(FakeDocker())
                manifest_path = self.backup / "manifest.json"
                manifest = json.loads(manifest_path.read_text())
                if damage == "tampered":
                    (self.backup / "metadata.tar").write_bytes(b"tampered")
                elif damage == "incomplete":
                    partial = archive({"state/metadata.sqlite": b"metadata"})
                    (self.backup / "metadata.tar").write_bytes(partial)
                    manifest["archives"]["metadata"] = BACKUP.sha256(self.backup / "metadata.tar")
                else:
                    manifest["format"] = 2
                manifest_path.write_text(json.dumps(manifest))
                docker = FakeDocker(containers="")
                with self.assertRaises(SystemExit):
                    self.run_restore(docker)
                self.assertEqual(docker.calls, [])


if __name__ == "__main__":
    unittest.main()
