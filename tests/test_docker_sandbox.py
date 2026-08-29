from __future__ import annotations

import os
import shutil
import tempfile
import unittest
from pathlib import Path

from nonlinear_agent.execution_backends import DockerExecutionBackend, ExecutionRequest


class DockerSandboxIntegrationTest(unittest.TestCase):
    def test_real_container_runs_with_declared_security_policy(self):
        if os.environ.get("NNAGENT_RUN_DOCKER_TESTS") != "1":
            self.skipTest("set NNAGENT_RUN_DOCKER_TESTS=1 to run Docker integration")
        if shutil.which("docker") is None:
            self.skipTest("Docker CLI is unavailable")
        image = os.environ.get("NNAGENT_SANDBOX_IMAGE", "nnagent-sandbox:latest")
        with tempfile.TemporaryDirectory() as tmp:
            workspace = Path(tmp).resolve()
            output = workspace / "output"
            output.mkdir()
            result = DockerExecutionBackend(image).run(
                ExecutionRequest(
                    run_id="docker-integration",
                    command=("python", "-c", "print('sandbox-ok')"),
                    container_command=("python", "-c", "print('sandbox-ok')"),
                    workspace=workspace,
                    output_dir=output,
                    timeout_seconds=30,
                )
            )

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("sandbox-ok", result.stdout)
        self.assertTrue(result.security_boundary)
        self.assertEqual(result.policy["network"], "none")
        self.assertTrue(result.policy["read_only_root"])
        self.assertEqual(result.policy["capabilities"], "none")


if __name__ == "__main__":
    unittest.main()
