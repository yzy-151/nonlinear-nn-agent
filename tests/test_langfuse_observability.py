from __future__ import annotations

from contextlib import nullcontext
import asyncio
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))


class FakeObservation:
    def __init__(self, calls: list[dict], start: dict):
        self.calls = calls
        self.start = start

    def __enter__(self):
        self.calls.append({"action": "enter", **self.start})
        return self

    def __exit__(self, exc_type, exc, tb):
        self.calls.append({"action": "exit", "error": str(exc) if exc else None})

    def update(self, **kwargs):
        self.calls.append({"action": "update", **kwargs})


class FakeClient:
    def __init__(self):
        self.calls: list[dict] = []
        self.flushed = False

    def start_as_current_observation(self, **kwargs):
        return FakeObservation(self.calls, kwargs)

    def flush(self):
        self.flushed = True


class TestLangfuseTelemetry(unittest.TestCase):
    def test_redacts_secrets_recursively_and_marks_truncation(self):
        from nonlinear_agent.observability import sanitize_payload

        result = sanitize_payload(
            {
                "api_key": "sk-private",
                "nested": {"Authorization": "Bearer secret", "text": "x" * 80},
            },
            max_string_length=24,
        )

        self.assertEqual(result["api_key"], "[REDACTED]")
        self.assertEqual(result["nested"]["Authorization"], "[REDACTED]")
        self.assertIn("[TRUNCATED", result["nested"]["text"])

    def test_disabled_telemetry_is_a_noop(self):
        from nonlinear_agent.observability import LangfuseTelemetry

        telemetry = LangfuseTelemetry(enabled=False)
        with telemetry.trace("run", session_id="s", input={"goal": "g"}) as obs:
            obs.update(output={"status": "completed"})
        telemetry.flush()

    def test_environment_credentials_require_explicit_project_enable_flag(self):
        from nonlinear_agent.observability import LangfuseTelemetry

        with mock.patch.dict(
            "os.environ",
            {
                "LANGFUSE_PUBLIC_KEY": "pk-test",
                "LANGFUSE_SECRET_KEY": "sk-test",
            },
            clear=True,
        ):
            telemetry = LangfuseTelemetry(
                client=FakeClient(),
                propagate_attributes=lambda **_: nullcontext(),
            )

        self.assertFalse(telemetry.enabled)

    def test_project_env_can_override_wrong_process_langfuse_credentials(self):
        from nonlinear_agent.server import _load_dotenv

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / ".env.local").write_text(
                "LANGFUSE_PUBLIC_KEY=project-public\n"
                "LANGFUSE_SECRET_KEY=project-secret\n",
                encoding="utf-8",
            )
            with mock.patch.dict(
                "os.environ",
                {
                    "LANGFUSE_PUBLIC_KEY": "wrong-global-public",
                    "LANGFUSE_SECRET_KEY": "wrong-global-secret",
                },
                clear=True,
            ):
                _load_dotenv(root, override=True)
                self.assertEqual(os.environ["LANGFUSE_PUBLIC_KEY"], "project-public")
                self.assertEqual(os.environ["LANGFUSE_SECRET_KEY"], "project-secret")

    def test_trace_propagates_session_and_nested_observation(self):
        from nonlinear_agent.observability import LangfuseTelemetry

        client = FakeClient()
        propagated: list[dict] = []

        def attributes(**kwargs):
            propagated.append(kwargs)
            return nullcontext()

        telemetry = LangfuseTelemetry(
            enabled=True,
            client=client,
            propagate_attributes=attributes,
        )
        with telemetry.trace(
            "multi-agent-nonlinear-modeling",
            session_id="run-123",
            input={"goal": "fit"},
            metadata={"domain": "nonlinear-modeling"},
            tags=["multi-agent", "real-api"],
        ) as root:
            with telemetry.observation(
                "idea_plan", as_type="agent", input={"round": 1}
            ) as child:
                child.update(output={"plan_id": "p1"})
            root.update(output={"status": "completed"})
        telemetry.flush()

        entered = [item for item in client.calls if item["action"] == "enter"]
        self.assertEqual(entered[0]["name"], "multi-agent-nonlinear-modeling")
        self.assertEqual(entered[0]["as_type"], "agent")
        self.assertEqual(entered[1]["name"], "idea_plan")
        self.assertEqual(propagated[0]["session_id"], "run-123")
        self.assertIn("multi-agent", propagated[0]["tags"])
        self.assertTrue(client.flushed)

    def test_worker_wrapper_records_structured_handoff(self):
        from nonlinear_agent.observability import LangfuseTelemetry, instrument_workers
        from nonlinear_agent.supervisor_graph import MultiAgentWorkers

        client = FakeClient()
        telemetry = LangfuseTelemetry(
            enabled=True,
            client=client,
            propagate_attributes=lambda **_: nullcontext(),
        )
        workers = MultiAgentWorkers(
            idea_plan=lambda request: {"plan_id": "p1", "goal": request["goal"]},
            coding=lambda request: {"passed": True},
            execution=lambda request: {"status": "completed", "metrics": {"nmse_db": -40}},
            writing=lambda request: {"pdf_path": "report.pdf"},
        )

        wrapped = instrument_workers(workers, telemetry=telemetry)
        result = wrapped.idea_plan({"run_id": "r1", "goal": "fit"})

        self.assertEqual(result["plan_id"], "p1")
        entered = [item for item in client.calls if item["action"] == "enter"]
        self.assertEqual(entered[-1]["name"], "agent.idea_plan")
        updates = [item for item in client.calls if item["action"] == "update"]
        self.assertEqual(updates[-1]["output"]["plan_id"], "p1")

    def test_business_exception_is_recorded_and_propagated_once(self):
        from nonlinear_agent.observability import LangfuseTelemetry

        client = FakeClient()
        telemetry = LangfuseTelemetry(
            enabled=True,
            client=client,
            propagate_attributes=lambda **_: nullcontext(),
        )

        with self.assertRaisesRegex(ValueError, "bad candidate"):
            with telemetry.observation("coding", as_type="agent"):
                raise ValueError("bad candidate")

        updates = [item for item in client.calls if item["action"] == "update"]
        self.assertEqual(updates[-1]["level"], "ERROR")
        self.assertIn("bad candidate", updates[-1]["status_message"])

    def test_multi_agent_stream_records_root_timeline_and_terminal(self):
        from nonlinear_agent.observability import LangfuseTelemetry
        from nonlinear_agent.server import stream_multi_agent_events

        client = FakeClient()
        telemetry = LangfuseTelemetry(
            enabled=True,
            client=client,
            propagate_attributes=lambda **_: nullcontext(),
        )
        emitted: list[tuple[str, dict]] = []
        telemetry.event = lambda name, payload: emitted.append((name, payload))

        class Graph:
            def stream(self, *_args, **_kwargs):
                yield {
                    "idea_plan": {
                        "timeline": [
                            {"role": "idea_plan", "status": "completed", "round_index": 1}
                        ]
                    }
                }
                yield {"terminal": {"terminal": {"status": "completed"}}}

        async def collect():
            return [
                item
                async for item in stream_multi_agent_events(
                    Graph(),
                    "trace-run-1",
                    "fit nonlinear system",
                    run_metadata={"domain": "nonlinear-modeling", "rounds": 3},
                    telemetry=telemetry,
                )
            ]

        chunks = asyncio.run(collect())

        self.assertEqual(len(chunks), 2)
        self.assertEqual(emitted[0][0], "timeline.idea_plan")
        entered = [item for item in client.calls if item["action"] == "enter"]
        self.assertEqual(entered[0]["name"], "multi-agent-nonlinear-modeling")
        updates = [item for item in client.calls if item["action"] == "update"]
        self.assertEqual(updates[-1]["output"]["status"], "completed")

    def test_domain_draft_endpoint_records_analysis_trace(self):
        from nonlinear_agent.observability import LangfuseTelemetry
        from nonlinear_agent.server import create_app
        from fastapi.testclient import TestClient

        client = FakeClient()
        telemetry = LangfuseTelemetry(
            enabled=True,
            client=client,
            propagate_attributes=lambda **_: nullcontext(),
        )
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            baseline = root / "baseline"
            baseline.mkdir()
            (baseline / "train.py").write_text("print('ok')\n", encoding="utf-8")
            with mock.patch(
                "nonlinear_agent.observability.get_telemetry", return_value=telemetry
            ), mock.patch(
                "nonlinear_agent.memory.langgraph_store.LangGraphMemoryBackend",
                return_value=mock.Mock(),
            ):
                response = TestClient(create_app(root)).post(
                    "/domains/drafts",
                    json={
                        "baseline_root": "baseline",
                        "baseline_command": "python train.py",
                        "primary_metric": "nmse_db",
                        "direction": "minimize",
                        "target": -40,
                    },
                )

        self.assertEqual(response.status_code, 200)
        entered = [item for item in client.calls if item["action"] == "enter"]
        self.assertEqual(entered[0]["name"], "domain-decomposition")
        self.assertEqual(entered[1]["name"], "domain.static-analysis")

    def test_domain_confirm_and_verify_record_package_and_evidence(self):
        from nonlinear_agent.observability import LangfuseTelemetry
        from nonlinear_agent.server import create_app
        from fastapi.testclient import TestClient

        client = FakeClient()
        telemetry = LangfuseTelemetry(
            enabled=True,
            client=client,
            propagate_attributes=lambda **_: nullcontext(),
        )
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            baseline = root / "compact-demo"
            baseline.mkdir()
            (baseline / "train.py").write_text(
                "import json\nfrom pathlib import Path\n"
                "Path('outputs').mkdir(exist_ok=True)\n"
                "Path('outputs/metrics.json').write_text(json.dumps({'nmse_db': -40.5}))\n"
                "Path('outputs/report.md').write_text('# report')\n",
                encoding="utf-8",
            )
            payload = {
                "baseline_root": "compact-demo",
                "baseline_command": f"{sys.executable} train.py",
                "primary_metric": "nmse_db",
                "direction": "minimize",
                "target": -40,
                "confirmed_by": "test",
                "run_id": "domain-observe-test",
            }
            with mock.patch(
                "nonlinear_agent.observability.get_telemetry", return_value=telemetry
            ), mock.patch(
                "nonlinear_agent.memory.langgraph_store.LangGraphMemoryBackend",
                return_value=mock.Mock(),
            ):
                api = TestClient(create_app(root))
                confirmed = api.post("/domains/drafts/confirm", json=payload)
                verified = api.post("/domains/drafts/verify", json=payload)

        self.assertEqual(confirmed.status_code, 200)
        self.assertEqual(verified.status_code, 200)
        entered_names = [
            item["name"] for item in client.calls if item["action"] == "enter"
        ]
        self.assertIn("domain.package-persistence", entered_names)
        self.assertIn("domain.baseline-verification", entered_names)


if __name__ == "__main__":
    unittest.main()
