from __future__ import annotations

import tempfile
import unittest
import sys
from pathlib import Path

from nonlinear_agent.execution_backends import (
    DockerExecutionBackend,
    ExecutionRequest,
    LocalProcessBackend,
    SandboxPolicy,
)
from nonlinear_agent.process_registry import ProcessRegistry


class TestExecutionBackends(unittest.TestCase):
    def test_local_backend_declares_trusted_only_policy(self):
        backend = LocalProcessBackend()

        self.assertEqual(backend.name, "trusted_local")
        self.assertFalse(backend.security_boundary)

    def test_docker_command_enforces_declared_policy(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            output = root / "outputs" / "run-1"
            output.mkdir(parents=True)
            request = ExecutionRequest(
                run_id="run-1",
                command=("python", "-m", "candidate.runner"),
                workspace=root,
                output_dir=output,
                timeout_seconds=12.0,
                environment={"SAFE_FLAG": "1"},
            )
            backend = DockerExecutionBackend(
                image="nnagent-sandbox:test",
                policy=SandboxPolicy(
                    memory="512m", cpus=1.5, pids_limit=64, user="65532:65532"
                ),
            )

            command = backend.build_command(request, container_name="nnagent-run-1")

        rendered = " ".join(command)
        self.assertIn("--network none", rendered)
        self.assertIn("--read-only", command)
        self.assertIn("--cap-drop ALL", rendered)
        self.assertIn("--security-opt no-new-privileges", rendered)
        self.assertIn("--memory 512m", rendered)
        self.assertIn("--cpus 1.5", rendered)
        self.assertIn("--pids-limit 64", rendered)
        self.assertIn("--user 65532:65532", rendered)
        self.assertIn("--tmpfs /tmp:rw,noexec,nosuid,size=64m", rendered)
        self.assertIn("SAFE_FLAG=1", rendered)
        self.assertTrue(any(part.endswith(":/workspace:ro") for part in command))
        self.assertTrue(
            any(part.endswith(":/workspace/outputs/run-1:rw") for part in command)
        )

    def test_research_mode_cannot_use_local_backend(self):
        backend = LocalProcessBackend()

        with self.assertRaisesRegex(RuntimeError, "research_sandbox"):
            backend.validate_freedom_level("research_sandbox")

    def test_local_backend_runs_and_cleans_process_owner(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            output = root / "output"
            output.mkdir()
            registry = ProcessRegistry()
            request = ExecutionRequest(
                run_id="local-run",
                command=(sys.executable, "-c", "print('backend-ok')"),
                workspace=root,
                output_dir=output,
                timeout_seconds=10,
            )

            result = LocalProcessBackend(process_registry=registry).run(request)

        self.assertEqual(result.returncode, 0)
        self.assertIn("backend-ok", result.stdout)
        self.assertEqual(result.backend, "trusted_local")
        self.assertFalse(result.security_boundary)
        self.assertIsNone(registry.get("local-run"))

    def test_docker_rejects_output_outside_workspace(self):
        with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as other:
            request = ExecutionRequest(
                run_id="run-1",
                command=("python", "train.py"),
                workspace=Path(tmp),
                output_dir=Path(other),
                timeout_seconds=10,
            )

            with self.assertRaisesRegex(ValueError, "output_dir"):
                DockerExecutionBackend("image:test").build_command(request)


if __name__ == "__main__":
    unittest.main()
