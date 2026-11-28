"""Sprite backend adapter.

The orchestrator never talks to Fly.io / Sprites directly; it goes through
the SpriteBackend protocol below. Two implementations:

- LocalBackend: simulates a Sprite with a local directory. Checkpoints are
  tar.gz snapshots of the whole workspace, restore replaces the workspace
  with the snapshot contents. This makes the full race runnable and testable
  on any machine with no Fly account.
- SpritesBackend: shells out to the real `sprite` CLI (flags verified live
  against the CLI on 2026-11-28). Guarded: constructing it without the CLI
  on PATH fails with a clear message.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import tarfile
import tempfile
from pathlib import Path
from typing import Protocol, runtime_checkable


class BackendError(RuntimeError):
    pass


@runtime_checkable
class SpriteBackend(Protocol):
    name: str

    def create_workspace(self, src_dir: Path) -> Path:
        """Copy the sample/task repo into this backend's workspace. Return its path."""
        ...

    def create_checkpoint(self, label: str) -> str:
        """Snapshot the entire workspace. Return a checkpoint id."""
        ...

    def restore_checkpoint(self, checkpoint_id: str) -> None:
        """Replace the workspace with the snapshot's contents."""
        ...

    def exec(self, argv: list[str]) -> tuple[int, str, str]:
        """Run a command inside the workspace. Return (returncode, stdout, stderr)."""
        ...

    def write_file(self, rel_path: str, content: str) -> None:
        ...

    def read_file(self, rel_path: str) -> str:
        ...

    def destroy(self) -> None:
        """Tear the workspace down (losers are destroyed, the winner is not)."""
        ...


class LocalBackend:
    """A Sprite simulated with a local directory + tar snapshots."""

    def __init__(self, name: str, root: Path):
        self.name = name
        self.root = Path(root)
        self.workspace = self.root / "workspace"
        self._checkpoints_dir = self.root / "checkpoints"
        self._checkpoints: dict[str, Path] = {}
        self.destroyed = False

    def create_workspace(self, src_dir: Path) -> Path:
        if self.workspace.exists():
            shutil.rmtree(self.workspace)
        shutil.copytree(src_dir, self.workspace,
                        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        self._checkpoints_dir.mkdir(parents=True, exist_ok=True)
        return self.workspace

    def create_checkpoint(self, label: str) -> str:
        self._checkpoints_dir.mkdir(parents=True, exist_ok=True)
        archive = self._checkpoints_dir / f"{label}.tar.gz"
        with tarfile.open(archive, "w:gz") as tar:
            tar.add(self.workspace, arcname=".")
        self._checkpoints[label] = archive
        return label

    def restore_checkpoint(self, checkpoint_id: str) -> None:
        archive = self._checkpoints.get(checkpoint_id)
        if archive is None or not archive.exists():
            raise BackendError(f"{self.name}: unknown checkpoint {checkpoint_id!r}")
        if self.workspace.exists():
            shutil.rmtree(self.workspace)
        self.workspace.mkdir(parents=True)
        with tarfile.open(archive, "r:gz") as tar:
            tar.extractall(self.workspace, filter="data")

    def exec(self, argv: list[str]) -> tuple[int, str, str]:
        proc = subprocess.run(argv, cwd=self.workspace, capture_output=True,
                              text=True, timeout=300)
        return proc.returncode, proc.stdout, proc.stderr

    def write_file(self, rel_path: str, content: str) -> None:
        target = self.workspace / rel_path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content)

    def read_file(self, rel_path: str) -> str:
        return (self.workspace / rel_path).read_text()

    def destroy(self) -> None:
        if self.workspace.exists():
            shutil.rmtree(self.workspace)
        self.destroyed = True


class SpritesBackend:
    """Real backend that shells out to the `sprite` CLI.

    Command shapes verified live (2026-11-28, org
    angga-tugas-ambo-saka-wijaya):
      sprite exec -o <org> -s <name> --no-stdin --dir <remote_dir> -- <cmd...>
      sprite checkpoint create -o <org> -s <name> --comment <label>
          -> stdout contains "Checkpoint v<N> created"; the version id is
             parsed from that line and remembered under the caller's label.
      sprite restore -o <org> -s <name> v<N>
      sprite file push -o <org> -s <name> -p <local> <remote>
      sprite destroy -o <org> -s <name> --force

    Getting the task repo onto the Sprite is a deploy step (sprite file push
    of sample_repo into remote_dir), done before the race; create_workspace
    here simply verifies the remote directory exists.
    """

    def __init__(self, name: str, org: str | None = None,
                 remote_dir: str = "/home/sprite/task"):
        cli = shutil.which("sprite")
        if cli is None:
            raise BackendError(
                "SpritesBackend needs the `sprite` CLI on PATH, but it was not "
                "found. Install the Sprites CLI (see https://fly.io/sprites) and "
                "run `sprite login` first, or use LocalBackend for local runs."
            )
        self._cli = cli
        self.name = name
        self.org = org or os.environ.get(
            "SPRITES_ORG", "angga-tugas-ambo-saka-wijaya")
        self.remote_dir = remote_dir
        self.destroyed = False
        self._checkpoints: dict[str, str] = {}  # caller label -> version id

    def _run(self, argv: list[str]) -> tuple[int, str, str]:
        proc = subprocess.run(argv, capture_output=True, text=True, timeout=600)
        return proc.returncode, proc.stdout, proc.stderr

    def _sprite(self, *args: str) -> tuple[int, str, str]:
        return self._run([self._cli, *args])

    def create_workspace(self, src_dir: Path) -> Path:
        rc, _out, err = self._sprite("exec", "-o", self.org, "-s", self.name,
                                     "--no-stdin", "--", "test", "-d", self.remote_dir)
        if rc != 0:
            raise BackendError(
                f"sprite {self.name}: remote task dir {self.remote_dir} not found. "
                f"Push the task repo onto the Sprite first. stderr: {err.strip()}"
            )
        return Path(self.remote_dir)

    def create_checkpoint(self, label: str) -> str:
        rc, out, err = self._sprite("checkpoint", "create", "-o", self.org,
                                    "-s", self.name, "--comment", label)
        if rc != 0:
            raise BackendError(f"sprite {self.name}: checkpoint create failed: {err.strip()}")
        m = re.search(r"Checkpoint\s+(v\d+)\s+created", out)
        if not m:
            raise BackendError(
                f"sprite {self.name}: could not parse checkpoint version from CLI output: {out.strip()!r}")
        version = m.group(1)
        self._checkpoints[label] = version
        return version

    def restore_checkpoint(self, checkpoint_id: str) -> None:
        version = self._checkpoints.get(checkpoint_id, checkpoint_id)
        if not re.fullmatch(r"v\d+", version):
            raise BackendError(
                f"sprite {self.name}: unknown checkpoint {checkpoint_id!r} "
                f"(known: {sorted(self._checkpoints)})")
        rc, _out, err = self._sprite("restore", "-o", self.org, "-s", self.name, version)
        if rc != 0:
            raise BackendError(f"sprite {self.name}: restore {version} failed: {err.strip()}")

    def exec(self, argv: list[str]) -> tuple[int, str, str]:
        return self._sprite("exec", "-o", self.org, "-s", self.name,
                            "--no-stdin", "--dir", self.remote_dir, "--", *argv)

    def write_file(self, rel_path: str, content: str) -> None:
        remote = f"{self.remote_dir}/{rel_path}"
        with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as tf:
            tf.write(content)
            tmp = tf.name
        try:
            rc, _out, err = self._sprite("file", "push", "-o", self.org, "-s",
                                         self.name, "-p", tmp, remote)
        finally:
            os.unlink(tmp)
        if rc != 0:
            raise BackendError(f"sprite {self.name}: write {rel_path} failed: {err.strip()}")

    def read_file(self, rel_path: str) -> str:
        rc, out, err = self.exec(["cat", f"{self.remote_dir}/{rel_path}"])
        if rc != 0:
            raise BackendError(f"sprite {self.name}: read {rel_path} failed: {err.strip()}")
        return out

    def destroy(self) -> None:
        # A Sprite is disposable: destroying it deletes the whole machine.
        rc, _out, err = self._sprite("destroy", "-o", self.org, "-s", self.name, "--force")
        if rc != 0:
            raise BackendError(f"sprite {self.name}: destroy failed: {err.strip()}")
        self.destroyed = True
