"""Optional Langfuse observability without changing runtime semantics."""

from __future__ import annotations

from contextlib import contextmanager, nullcontext
import os
import threading
from typing import Any, Callable, Iterator


_SECRET_PARTS = ("api_key", "apikey", "authorization", "token", "secret", "password")
_SAFE_TOKEN_COUNTERS = {
    "prompt_tokens",
    "completion_tokens",
    "input_tokens",
    "output_tokens",
    "total_tokens",
    "token_budget",
}


def sanitize_payload(value: Any, *, max_string_length: int = 20_000) -> Any:
    """Return a JSON-friendly, secret-redacted and bounded payload."""
    if isinstance(value, dict):
        result: dict[str, Any] = {}
        for raw_key, item in value.items():
            key = str(raw_key)
            normalized = key.lower().replace("-", "_")
            if normalized in _SAFE_TOKEN_COUNTERS and isinstance(item, (int, float)):
                result[key] = item
            elif any(part in normalized for part in _SECRET_PARTS):
                result[key] = "[REDACTED]"
            else:
                result[key] = sanitize_payload(
                    item, max_string_length=max_string_length
                )
        return result
    if isinstance(value, (list, tuple, set)):
        return [
            sanitize_payload(item, max_string_length=max_string_length)
            for item in value
        ]
    if isinstance(value, str):
        if len(value) <= max_string_length:
            return value
        omitted = len(value) - max_string_length
        return f"{value[:max_string_length]}\n[TRUNCATED {omitted} chars]"
    if value is None or isinstance(value, (bool, int, float)):
        return value
    return sanitize_payload(str(value), max_string_length=max_string_length)


class _NoOpObservation:
    def update(self, **_: Any) -> None:
        return None


class _SafeObservation:
    def __init__(self, observation: Any, max_string_length: int):
        self._observation = observation
        self._max_string_length = max_string_length

    def update(self, **kwargs: Any) -> None:
        try:
            self._observation.update(
                **{
                    key: sanitize_payload(value, max_string_length=self._max_string_length)
                    for key, value in kwargs.items()
                }
            )
        except Exception:
            return None


class LangfuseTelemetry:
    """Small project-owned boundary around the optional Langfuse SDK."""

    def __init__(
        self,
        *,
        enabled: bool | None = None,
        client: Any | None = None,
        propagate_attributes: Callable[..., Any] | None = None,
        max_string_length: int = 20_000,
    ):
        os.environ.setdefault(
            "OTEL_SERVICE_NAME", os.environ.get("NNAGENT_SERVICE_NAME", "nnagent")
        )
        credentials_present = bool(
            os.environ.get("LANGFUSE_PUBLIC_KEY")
            and os.environ.get("LANGFUSE_SECRET_KEY")
        )
        configured = str(
            os.environ.get(
                "NNAGENT_LANGFUSE_ENABLED",
                os.environ.get("LANGFUSE_TRACING_ENABLED", "false"),
            )
        ).strip().lower() in {"1", "true", "yes", "on"}
        self.enabled = (
            credentials_present and configured
            if enabled is None
            else bool(enabled)
        )
        self.max_string_length = max(512, int(max_string_length))
        self._client = client
        self._propagate = propagate_attributes
        if self.enabled and self._client is None:
            try:
                from langfuse import get_client, propagate_attributes as propagate

                self._client = get_client()
                self._propagate = propagate
            except Exception:
                self.enabled = False
                self._client = None
        if self._propagate is None:
            self._propagate = lambda **_: nullcontext()

    @contextmanager
    def trace(
        self,
        name: str,
        *,
        session_id: str,
        input: Any = None,
        metadata: dict[str, Any] | None = None,
        tags: list[str] | None = None,
        user_id: str = "nnagent-local-user",
    ) -> Iterator[Any]:
        if not self.enabled or self._client is None:
            yield _NoOpObservation()
            return
        try:
            cm = self._client.start_as_current_observation(
                as_type="agent",
                name=str(name),
                input=sanitize_payload(input, max_string_length=self.max_string_length),
            )
        except Exception:
            yield _NoOpObservation()
            return
        yielded = False
        body_error: BaseException | None = None
        try:
            with cm as raw:
                safe = _SafeObservation(raw, self.max_string_length)
                attributes = {
                    "trace_name": str(name),
                    "session_id": str(session_id)[:200],
                    "user_id": str(user_id)[:200],
                    "metadata": {
                        str(key): str(value)[:200]
                        for key, value in (metadata or {}).items()
                    },
                    "tags": [str(tag)[:200] for tag in (tags or [])],
                    "environment": os.environ.get(
                        "LANGFUSE_TRACING_ENVIRONMENT", "development"
                    ),
                }
                with self._propagate(**attributes):
                    yielded = True
                    try:
                        yield safe
                    except BaseException as exc:
                        body_error = exc
                        safe.update(level="ERROR", status_message=str(exc))
                        raise
        except BaseException:
            if body_error is not None:
                raise
            if yielded:
                return
            yield _NoOpObservation()

    @contextmanager
    def observation(
        self,
        name: str,
        *,
        as_type: str = "span",
        input: Any = None,
        metadata: dict[str, Any] | None = None,
        model: str | None = None,
    ) -> Iterator[Any]:
        if not self.enabled or self._client is None:
            yield _NoOpObservation()
            return
        kwargs: dict[str, Any] = {
            "as_type": str(as_type),
            "name": str(name),
            "input": sanitize_payload(input, max_string_length=self.max_string_length),
            "metadata": sanitize_payload(
                metadata or {}, max_string_length=self.max_string_length
            ),
        }
        if model:
            kwargs["model"] = str(model)
        try:
            cm = self._client.start_as_current_observation(**kwargs)
        except Exception:
            yield _NoOpObservation()
            return
        yielded = False
        body_error: BaseException | None = None
        try:
            with cm as raw:
                safe = _SafeObservation(raw, self.max_string_length)
                yielded = True
                try:
                    yield safe
                except BaseException as exc:
                    body_error = exc
                    safe.update(level="ERROR", status_message=str(exc))
                    raise
        except BaseException:
            if body_error is not None:
                raise
            if yielded:
                return
            yield _NoOpObservation()

    def span_event(
        self,
        name: str,
        payload: dict[str, Any],
        *,
        event_kind: str = "timeline",
    ) -> None:
        """Record a point-in-time event using a supported Langfuse span type."""
        status = str(payload.get("status") or "").lower()
        metadata = {
            "event_kind": str(event_kind),
            "role": str(payload.get("role") or ""),
            "status": status,
            "round_index": int(payload.get("round_index") or 1),
        }
        with self.observation(
            name,
            as_type="span",
            input=payload,
            metadata=metadata,
        ) as event:
            update: dict[str, Any] = {"output": {"recorded": True}}
            if status in {"failed", "error", "invalid_plan", "cancelled"}:
                update.update(
                    level="ERROR",
                    status_message=str(
                        payload.get("error")
                        or dict(payload.get("failure_facts") or {}).get("error")
                        or status
                    ),
                )
            event.update(**update)

    def event(self, name: str, payload: dict[str, Any]) -> None:
        """Compatibility alias for callers written before span_event existed."""
        self.span_event(name, payload)

    def score_trace(
        self,
        name: str,
        value: float | bool | str,
        *,
        data_type: str | None = None,
        comment: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        if not self.enabled or self._client is None:
            return
        kwargs: dict[str, Any] = {
            "name": str(name),
            "value": value,
            "metadata": sanitize_payload(
                metadata or {}, max_string_length=self.max_string_length
            ),
        }
        if data_type:
            kwargs["data_type"] = str(data_type)
        if comment:
            kwargs["comment"] = str(comment)[:1000]
        try:
            self._client.score_current_trace(**kwargs)
        except Exception:
            return

    def flush(self) -> None:
        if not self.enabled or self._client is None:
            return
        try:
            self._client.flush()
        except Exception:
            return


_telemetry: LangfuseTelemetry | None = None
_telemetry_lock = threading.Lock()


def get_telemetry() -> LangfuseTelemetry:
    global _telemetry
    with _telemetry_lock:
        if _telemetry is None:
            _telemetry = LangfuseTelemetry()
        return _telemetry


def set_telemetry_for_testing(telemetry: LangfuseTelemetry | None) -> None:
    global _telemetry
    with _telemetry_lock:
        _telemetry = telemetry


def instrument_workers(workers: Any, *, telemetry: LangfuseTelemetry | None = None) -> Any:
    """Wrap MultiAgent worker ports while preserving their exact contract."""
    from nonlinear_agent.supervisor_graph import MultiAgentWorkers

    sink = telemetry or get_telemetry()

    def wrap(role: str, worker: Callable[[dict[str, Any]], dict[str, Any]]):
        def observed(request: dict[str, Any]) -> dict[str, Any]:
            with sink.observation(
                f"agent.{role}",
                as_type="agent" if role != "execution" else "tool",
                input=request,
                metadata={
                    "role": role,
                    "run_id": request.get("run_id", ""),
                    "round_index": request.get("round_index", ""),
                },
            ) as observation:
                result = worker(request)
                observation.update(output=result)
                return result

        return observed

    return MultiAgentWorkers(
        idea_plan=wrap("idea_plan", workers.idea_plan),
        coding=wrap("coding", workers.coding),
        execution=wrap("execution", workers.execution),
        writing=wrap("writing", workers.writing),
    )
