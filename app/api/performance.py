"""Write one JSON Lines performance record per query or upload."""

import asyncio
import json
import logging
from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler
from pathlib import Path
from uuid import uuid4

from starlette.requests import ClientDisconnect
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.performance import RequestPerformance, current_performance, elapsed_ms

OPERATIONS = {
    "/api/v1/query": "query",
    "/api/v1/query/stream": "query_stream",
    "/api/v1/documents/upload": "upload",
}
logger = logging.getLogger(__name__)


class PerformanceMiddleware:
    def __init__(self, app: ASGIApp, path: str) -> None:
        self.app = app
        self.writer = logging.Logger("rag.performance", level=logging.INFO)
        try:
            destination = Path(path)
            destination.parent.mkdir(parents=True, exist_ok=True)
            handler = RotatingFileHandler(
                destination, maxBytes=5 * 1024 * 1024, backupCount=3, encoding="utf-8"
            )
        except OSError as exc:
            logger.warning("Performance log unavailable (%s)", type(exc).__name__)
        else:
            self.writer.addHandler(handler)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        operation = OPERATIONS.get(scope.get("path", "").rstrip("/"))
        if operation is None or scope.get("method") != "POST" or not self.writer.handlers:
            await self.app(scope, receive, send)
            return

        request = RequestPerformance()
        request_id = uuid4().hex
        timestamp = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
        context_token = current_performance.set(request)
        http_status = None
        response_finished = disconnected = failed = False
        response_ms = None

        async def observe_receive() -> Message:
            nonlocal disconnected
            message = await receive()
            if message["type"] == "http.disconnect":
                disconnected = True
            return message

        async def observe_send(message: Message) -> None:
            nonlocal disconnected, http_status, response_finished, response_ms
            try:
                await send(message)
            except OSError:
                disconnected = True
                raise
            if message["type"] == "http.response.start":
                http_status = message["status"]
            elif message["type"] == "http.response.body" and not message.get("more_body"):
                response_finished = True
                response_ms = elapsed_ms(request.started)

        try:
            await self.app(scope, observe_receive, observe_send)
        except ClientDisconnect:
            disconnected = True
            raise
        except asyncio.CancelledError:
            disconnected = True
            raise
        except Exception as exc:
            failed = True
            request.metrics["error_type"] = type(exc).__name__
            raise
        finally:
            current_performance.reset(context_token)
            stream_outcome = request.metrics.get("stream_outcome")
            if failed or (http_status is not None and http_status >= 400) or stream_outcome == "error":
                outcome = "error"
            elif not response_finished:
                outcome = "disconnected" if disconnected else "incomplete"
            else:
                outcome = "ok"
            record = {
                "timestamp": timestamp,
                "request_id": request_id,
                "operation": operation,
                "outcome": outcome,
                "http_status": http_status,
                "duration_ms": elapsed_ms(request.started),
                "response_ms": response_ms,
                "metrics": request.metrics.copy(),
                "stages": [stage.copy() for stage in request.stages],
            }
            self.writer.info("%s", json.dumps(record, allow_nan=False))
