"""
Structured logging for Andaaz Se with optional Amazon CloudWatch Logs integration.
"""

from __future__ import annotations

import json
import logging
import sys
import time
import uuid
from typing import Any, Dict

from app.config import check_aws_credentials_available, get_settings


class CloudWatchLogsHandler(logging.Handler):
    """Lightweight Boto3 CloudWatch Logs handler active only when configured in AWS mode."""

    def __init__(self, log_group: str, region_name: str) -> None:
        super().__init__()
        import boto3

        self.log_group = log_group
        self.stream_name = f"backend-{time.strftime('%Y-%m-%d')}-{uuid.uuid4().hex[:8]}"
        self.client = boto3.client("logs", region_name=region_name)
        self._sequence_token: str | None = None
        self._initialized = False

    def _ensure_stream(self) -> None:
        if self._initialized:
            return
        try:
            self.client.create_log_group(logGroupName=self.log_group)
        except self.client.exceptions.ResourceAlreadyExistsException:
            pass
        try:
            self.client.create_log_stream(
                logGroupName=self.log_group, logStreamName=self.stream_name
            )
        except self.client.exceptions.ResourceAlreadyExistsException:
            pass
        self._initialized = True

    def emit(self, record: logging.LogRecord) -> None:  # pragma: no cover - requires AWS
        try:
            self._ensure_stream()
            kwargs: Dict[str, Any] = {
                "logGroupName": self.log_group,
                "logStreamName": self.stream_name,
                "logEvents": [
                    {
                        "timestamp": int(record.created * 1000),
                        "message": self.format(record),
                    }
                ],
            }
            if self._sequence_token:
                kwargs["sequenceToken"] = self._sequence_token
            resp = self.client.put_log_events(**kwargs)
            self._sequence_token = resp.get("nextSequenceToken")
        except Exception:
            # Never crash application logic because of log shipping failures
            pass


class JsonFormatter(logging.Formatter):
    """Produces single-line structured JSON logs friendly to CloudWatch Logs Insights."""

    def format(self, record: logging.LogRecord) -> str:
        payload: Dict[str, Any] = {
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(record.created)),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False)


def get_logger(name: str) -> logging.Logger:
    """Return a configured logger with stdout JSON formatting and optional CloudWatch handler."""
    logger = logging.getLogger(name)
    if logger.handlers:
        return logger

    logger.setLevel(logging.INFO)
    stdout_handler = logging.StreamHandler(sys.stdout)
    stdout_handler.setFormatter(JsonFormatter())
    logger.addHandler(stdout_handler)

    settings = get_settings()
    if settings.is_aws_mode and settings.enable_cloudwatch_logs:
        creds = check_aws_credentials_available()
        if creds.get("available"):
            try:
                cw_handler = CloudWatchLogsHandler(
                    log_group=settings.cloudwatch_log_group,
                    region_name=settings.aws_region,
                )
                cw_handler.setFormatter(JsonFormatter())
                logger.addHandler(cw_handler)
            except Exception:
                pass

    logger.propagate = False
    return logger
