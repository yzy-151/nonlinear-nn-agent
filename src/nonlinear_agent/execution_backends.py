"""Execution backends for trusted local runs and isolated Docker runs."""

from __future__ import annotations

import re
import os
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Mapping

from nonlinear_agent.process_registry import ProcessRegistry


_ENV_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


@dataclass(frozen=True)
class ExecutionRequest:
    run_id: str
    command: tuple[str, ...]
    workspace: Path
    output_dir: Path
    timeout_seconds: float
    environment: Mapping[str, str] = field(default_factory=dict)
    writable_paths: tuple[Path, ...] = ()
    container_command: tuple[str, ...] | None = None

    def __post_init__(self) -> None:
        if not self.run_id.strip():
            raise ValueError("run_id must not be blank")
        if not self.command or any(not str(part) for part in self.command):
            raise ValueError("command must contain non-blank arguments")
        if self.timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive")


@dataclass(frozen=True)
class SandboxPolicy:
    memory: str = "1g"
    cpus: float = 1.0
    pids_limit: int = 128
    user: str = "65532:65532"
    tmpfs_size: str = "64m"

    def __post_init__(self) -> None:
        if not self.memory.strip() or not self.user.strip() or not self.tmpfs_size.strip():
            raise ValueError("sandbox memory, user and tmpfs size must not be blank")
        if self.cpus <= 0 or self.pids_limit < 1:
            raise ValueError("sandbox CPU and PID limits must be positive")


@dataclass(frozen=True)
class ExecutionResult:
    returncode: int
    stdout: str
    stderr: str
    elapsed_seconds: float
    backend: str
    security_boundary: bool
    policy: dict[str, object]


class LocalProcessBackend:
    name = "trusted_local"
    security_boundary = False

    def __init__(self, process_registry: ProcessRegistry | None = None) -> None:
        self.process_registry = process_registry or ProcessRegistry()

    def validate_freedom_level(self, freedom_level: str) -> None:
        if freedom_level == "research_sandbox":
            raise RuntimeError(
                "research_sandbox requires an isolated container backend; "
                "trusted local execution cannot be used"
            )

    def run(self, request: ExecutionRequest) -> ExecutionResult:
        self.validate_freedom_level("model_plugin")
        environment = (
            {str(key): str(value) for key, value in request.environment.items()}
            if request.environment
            else os.environ.copy()
        )
        creationflags = 0
        if os.name == "nt":
            creationflags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        started = time.perf_counter()
        process = subprocess.Popen(
            list(request.command),
            cwd=request.workspace.resolve(),
            env=environment,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            creationflags=creationflags,
        )
        owner = _LocalProcessOwner(process)
        self.process_registry.register(request.run_id, owner)
        try:
            try:
                stdout, stderr = process.communicate(timeout=request.timeout_seconds)
            except subprocess.TimeoutExpired:
                owner.terminate(1.0)
                stdout, stderr = process.communicate()
                raise subprocess.TimeoutExpired(
                    request.command,
                    request.timeout_seconds,
                    output=stdout,
                    stderr=stderr,
                )
        finally:
            self.process_registry.unregister(request.run_id, owner)
        return ExecutionResult(
            returncode=int(process.returncode),
            stdout=stdout,
            stderr=stderr,
            elapsed_seconds=time.perf_counter() - started,
            backend=self.name,
            security_boundary=self.security_boundary,
            policy={"trusted_input_only": True, "network_isolated": False},
        )


class DockerExecutionBackend:
    name = "docker_sandbox"
    security_boundary = True

    def __init__(
        self,
        image: str,
        policy: SandboxPolicy | None = None,
        process_registry: ProcessRegistry | None = None,
    ) -> None:
        if not str(image).strip():
            raise ValueError("sandbox image must not be blank")
        self.image = str(image).strip()
        self.policy = policy or SandboxPolicy()
        self.process_registry = process_registry or ProcessRegistry()

    def validate_freedom_level(self, freedom_level: str) -> None:
        if freedom_level not in {"controlled", "model_plugin", "research_sandbox"}:
            raise ValueError(f"unknown freedom level: {freedom_level}")

    def build_command(
        self,
        request: ExecutionRequest,
        *,
        container_name: str | None = None,
    ) -> list[str]:
        workspace = request.workspace.resolve()
        output = request.output_dir.resolve()
        if not workspace.is_dir():
            raise ValueError("workspace must be an existing directory")
        try:
            output.relative_to(workspace)
        except ValueError as exc:
            raise ValueError("output_dir must remain inside workspace") from exc

        name = container_name or _container_name(request.run_id)
        policy = self.policy
        command = [
            "docker",
            "run",
            "--rm",
            "--name",
            name,
            "--network",
            "none",
            "--read-only",
            "--cap-drop",
            "ALL",
            "--security-opt",
            "no-new-privileges",
            "--memory",
            policy.memory,
            "--cpus",
            str(policy.cpus),
            "--pids-limit",
            str(policy.pids_limit),
            "--user",
            policy.user,
            "--tmpfs",
            f"/tmp:rw,noexec,nosuid,size={policy.tmpfs_size}",
            "-v",
            f"{workspace}:/workspace:ro",
            "-w",
            "/workspace",
        ]
        writable_paths = request.writable_paths or (output,)
        for writable in writable_paths:
            resolved = Path(writable).resolve()
            try:
                relative = resolved.relative_to(workspace)
            except ValueError as exc:
                raise ValueError("writable path must remain inside workspace") from exc
            resolved.mkdir(parents=True, exist_ok=True)
            command.extend(("-v", f"{resolved}:/workspace/{relative.as_posix()}:rw"))
        for key, value in sorted(request.environment.items()):
            if not _ENV_NAME.fullmatch(str(key)):
                raise ValueError(f"invalid environment variable name: {key}")
            command.extend(("-e", f"{key}={value}"))
        command.append(self.image)
        command.extend(str(part) for part in (request.container_command or request.command))
        return command

    def run(self, request: ExecutionRequest) -> ExecutionResult:
        container_name = _container_name(request.run_id)
        command = self.build_command(request, container_name=container_name)
        started = time.perf_counter()
        process = subprocess.Popen(
            command,
            cwd=request.workspace.resolve(),
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        owner = _DockerContainerOwner(container_name, process)
        self.process_registry.register(request.run_id, owner)
        try:
            try:
                stdout, stderr = process.communicate(timeout=request.timeout_seconds)
            except subprocess.TimeoutExpired:
                owner.terminate(1.0)
                stdout, stderr = process.communicate()
                raise subprocess.TimeoutExpired(
                    command,
                    request.timeout_seconds,
                    output=stdout,
                    stderr=stderr,
                )
        finally:
            self.process_registry.unregister(request.run_id, owner)
        return ExecutionResult(
            returncode=int(process.returncode),
            stdout=stdout,
            stderr=stderr,
            elapsed_seconds=time.perf_counter() - started,
            backend=self.name,
            security_boundary=self.security_boundary,
            policy={
                "network": "none",
                "read_only_root": True,
                "capabilities": "none",
                "memory": self.policy.memory,
                "cpus": self.policy.cpus,
                "pids_limit": self.policy.pids_limit,
                "user": self.policy.user,
            },
        )


def _container_name(run_id: str) -> str:
    safe = re.sub(r"[^a-zA-Z0-9_.-]+", "-", run_id).strip("-.").lower()
    if not safe:
        raise ValueError("run_id cannot form a Docker container name")
    return f"nnagent-{safe}"[:63]


class _LocalProcessOwner:
    def __init__(self, process: subprocess.Popen[str]) -> None:
        self.process = process

    def terminate(self, grace_seconds: float) -> dict[str, object]:
        if self.process.poll() is not None:
            return {"terminated": True, "forced": False, "pid": self.process.pid}
        forced = False
        if os.name == "nt":
            result = subprocess.run(
                ["taskkill", "/PID", str(self.process.pid), "/T", "/F"],
                capture_output=True,
                text=True,
                check=False,
            )
            forced = True
            if result.returncode != 0 and self.process.poll() is None:
                self.process.kill()
        else:
            self.process.terminate()
            try:
                self.process.wait(timeout=max(0.0, grace_seconds))
            except subprocess.TimeoutExpired:
                forced = True
                self.process.kill()
        try:
            self.process.wait(timeout=max(0.1, grace_seconds))
        except subprocess.TimeoutExpired:
            forced = True
            self.process.kill()
            self.process.wait()
        return {
            "terminated": self.process.poll() is not None,
            "forced": forced,
            "pid": self.process.pid,
        }


class _DockerContainerOwner:
    def __init__(self, container_name: str, process: subprocess.Popen[str]) -> None:
        self.container_name = container_name
        self.process = process

    def terminate(self, grace_seconds: float) -> dict[str, object]:
        timeout = max(1, int(grace_seconds))
        stopped = subprocess.run(
            ["docker", "stop", "--time", str(timeout), self.container_name],
            capture_output=True,
            text=True,
            check=False,
        )
        forced = stopped.returncode != 0
        if forced:
            subprocess.run(
                ["docker", "kill", self.container_name],
                capture_output=True,
                text=True,
                check=False,
            )
        try:
            self.process.wait(timeout=max(0.1, grace_seconds))
        except subprocess.TimeoutExpired:
            forced = True
            self.process.kill()
            self.process.wait()
        return {
            "terminated": self.process.poll() is not None,
            "forced": forced,
            "container_name": self.container_name,
        }
