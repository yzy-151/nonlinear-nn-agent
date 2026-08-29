from __future__ import annotations

import tempfile
import threading
import time
import unittest
from pathlib import Path


class PersistentApprovalTest(unittest.TestCase):
    def test_pending_review_is_visible_after_controller_restart(self):
        from nonlinear_agent.approval import ApprovalController
        from nonlinear_agent.control_plane import RuntimeControlPlane

        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "runtime.db"
            first_store = RuntimeControlPlane(db_path)
            first = ApprovalController(
                "restart-run",
                mode="review",
                timeout_seconds=2,
                control_plane=first_store,
            )
            decisions = []
            payload = {"risk": "writes candidate plugin", "input": {"model": "lut"}}
            worker = threading.Thread(
                target=lambda: decisions.append(
                    first.review("coding", "output", payload)
                )
            )
            worker.start()
            for _ in range(100):
                if first.pending():
                    break
                time.sleep(0.01)

            restarted_store = RuntimeControlPlane(db_path)
            restarted = ApprovalController(
                "restart-run",
                mode="review",
                timeout_seconds=2,
                control_plane=restarted_store,
            )
            recovered = restarted.pending()
            self.assertEqual(len(recovered), 1)
            self.assertEqual(recovered[0]["role"], "coding")

            restarted.decide(
                recovered[0]["approval_id"],
                approved=True,
                reason="reviewed after restart",
            )
            worker.join(timeout=1)

            self.assertFalse(worker.is_alive())
            self.assertTrue(decisions[0].approved)
            self.assertEqual(decisions[0].reason, "reviewed after restart")
            self.assertEqual(restarted.pending(), [])
            self.assertEqual(
                restarted_store.get_approval(recovered[0]["approval_id"])["status"],
                "consumed",
            )

            replay = restarted.review("coding", "output", payload)
            self.assertEqual(replay.approval_id, recovered[0]["approval_id"])
            self.assertTrue(replay.approved)
            first_store.close()
            restarted_store.close()

    def test_only_one_concurrent_decision_can_transition_pending_row(self):
        from nonlinear_agent.control_plane import RuntimeControlPlane

        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "runtime.db"
            first = RuntimeControlPlane(db_path)
            second = RuntimeControlPlane(db_path)
            first.create_approval(
                approval_id="approval-atomic",
                run_id="atomic-run",
                role="execution",
                phase="input",
                payload={"risk": "starts training"},
            )
            barrier = threading.Barrier(2)
            outcomes = []

            def decide(store, approved):
                barrier.wait()
                try:
                    outcomes.append(
                        store.decide_approval(
                            "approval-atomic", approved=approved, reason="atomic"
                        )["status"]
                    )
                except RuntimeError:
                    outcomes.append("conflict")

            threads = [
                threading.Thread(target=decide, args=(first, True)),
                threading.Thread(target=decide, args=(second, False)),
            ]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(timeout=1)

            self.assertEqual(outcomes.count("conflict"), 1)
            self.assertEqual(
                len([status for status in outcomes if status in {"approved", "rejected"}]),
                1,
            )
            row = first.get_approval("approval-atomic")
            self.assertIn(row["status"], {"approved", "rejected"})
            first.close()
            second.close()

    def test_persisted_payload_is_bounded_and_secret_filtered(self):
        from nonlinear_agent.approval import ApprovalController
        from nonlinear_agent.control_plane import RuntimeControlPlane

        with tempfile.TemporaryDirectory() as tmp:
            store = RuntimeControlPlane(Path(tmp) / "runtime.db")
            controller = ApprovalController(
                "safe-run", mode="review", timeout_seconds=1, control_plane=store
            )
            worker = threading.Thread(
                target=lambda: controller.review(
                    "coding",
                    "input",
                    {"input": {"api_key": "sk-private", "text": "x" * 50000}},
                )
            )
            worker.start()
            for _ in range(100):
                pending = controller.pending()
                if pending:
                    break
                time.sleep(0.01)

            encoded = str(pending[0]["payload"])
            self.assertNotIn("sk-private", encoded)
            self.assertLess(len(encoded), 20000)
            controller.decide(pending[0]["approval_id"], approved=False)
            worker.join(timeout=1)
            store.close()


if __name__ == "__main__":
    unittest.main()
