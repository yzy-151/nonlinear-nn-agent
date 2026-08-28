from __future__ import annotations

import unittest

from nonlinear_agent.process_registry import ProcessRegistry


class _Owner:
    def __init__(self) -> None:
        self.terminate_calls: list[float] = []

    def terminate(self, grace_seconds: float) -> dict[str, object]:
        self.terminate_calls.append(grace_seconds)
        return {"terminated": True, "forced": False}


class TestProcessRegistry(unittest.TestCase):
    def test_cancel_terminates_only_the_requested_run(self):
        registry = ProcessRegistry()
        first = _Owner()
        second = _Owner()
        registry.register("run-a", first)
        registry.register("run-b", second)

        result = registry.cancel("run-a", grace_seconds=0.25)

        self.assertEqual(first.terminate_calls, [0.25])
        self.assertEqual(second.terminate_calls, [])
        self.assertEqual(result["status"], "terminated")
        self.assertIsNone(registry.get("run-a"))
        self.assertIs(registry.get("run-b"), second)

    def test_duplicate_live_owner_is_rejected(self):
        registry = ProcessRegistry()
        registry.register("run-a", _Owner())

        with self.assertRaisesRegex(ValueError, "already owns"):
            registry.register("run-a", _Owner())

    def test_unregister_is_identity_safe(self):
        registry = ProcessRegistry()
        owner = _Owner()
        replacement = _Owner()
        registry.register("run-a", owner)

        self.assertFalse(registry.unregister("run-a", replacement))
        self.assertIs(registry.get("run-a"), owner)
        self.assertTrue(registry.unregister("run-a", owner))
        self.assertIsNone(registry.get("run-a"))

    def test_unknown_run_returns_not_running(self):
        registry = ProcessRegistry()

        self.assertEqual(
            registry.cancel("missing"),
            {"run_id": "missing", "status": "not_running"},
        )


if __name__ == "__main__":
    unittest.main()
