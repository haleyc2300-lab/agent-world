"""
OpenTelemetry logging setup for PostHog Logs.
Sends Python log records to PostHog via OTLP HTTP exporter.
"""
import logging
import os

logger = logging.getLogger("agentworld.otel")

_initialized = False


def setup_otel_logging():
    """
    Initialize OpenTelemetry log export to PostHog.
    Requires POSTHOG_API_KEY in env. No-ops if not configured.
    """
    global _initialized
    if _initialized:
        return
    _initialized = True

    api_key = os.environ.get("POSTHOG_API_KEY", "")
    if not api_key:
        logger.info("OTel logging not configured (set POSTHOG_API_KEY to enable)")
        return

    try:
        from opentelemetry.sdk._logs import LoggerProvider, LoggingHandler
        from opentelemetry.sdk._logs.export import BatchLogRecordProcessor
        from opentelemetry.exporter.otlp.proto.http._log_exporter import OTLPLogExporter
        from opentelemetry.sdk.resources import Resource

        resource = Resource.create({
            "service.name": "agent-world",
        })

        exporter = OTLPLogExporter(
            endpoint="https://us.i.posthog.com/v1/logs",
            headers={
                "Authorization": f"Bearer {api_key}",
            },
        )

        provider = LoggerProvider(resource=resource)
        provider.add_log_record_processor(BatchLogRecordProcessor(exporter))

        # Attach OTel handler to the root logger so all Python logs get exported
        otel_handler = LoggingHandler(
            level=logging.INFO,
            logger_provider=provider,
        )

        root_logger = logging.getLogger()
        root_logger.addHandler(otel_handler)

        logger.info("PostHog OTel logging initialized")

    except ImportError:
        logger.warning("OpenTelemetry packages not installed — log export disabled")
    except Exception as e:
        logger.error("OTel logging setup failed: %s", e)
