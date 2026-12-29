"""OpenTelemetry for the service: one TracerProvider, one MeterProvider, logs, and automatic HTTP spans.

    FastAPI request span ─┐                       ┌─ OTLP ──► Grafana stack (Tempo, Prometheus, Loki)
    agent-run, model and  ├─► TracerProvider ─────┤
    tool observations  ───┘                       └─ Langfuse processor (core/langfuse.py): agent spans only

Both backends receive spans of the same provider, so a run has one trace_id everywhere.
Without OTEL_EXPORTER_OTLP_ENDPOINT nothing leaves for Grafana; trace ids still exist and appear in the logs.
https://opentelemetry.io/docs/languages/python/instrumentation/
"""
import logging
from importlib.metadata import version

from fastapi import FastAPI
from opentelemetry import metrics, trace
from opentelemetry.exporter.otlp.proto.http._log_exporter import OTLPLogExporter
from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.instrumentation.logging.handler import LoggingHandler
from opentelemetry.sdk._logs import LoggerProvider
from opentelemetry.sdk._logs.export import BatchLogRecordProcessor
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.sdk.trace.sampling import ALWAYS_ON

from research_assistant.core.config import Settings


def setup_telemetry(app: FastAPI, settings: Settings) -> logging.Handler | None:
    """Call once, before the first request. Returns the log handler for setup_logging (None without an endpoint)."""
    endpoint = settings.otel_exporter_otlp_endpoint.rstrip("/")
    resource = Resource.create({"service.name": "research-assistant", "service.version": version("research-assistant"),
                                "deployment.environment.name": settings.langfuse_tracing_environment})
    # ALWAYS_ON: Cloud Run sends a `traceparent` header and marks most requests "not sampled" (at most 0.1 per second
    # per instance is). The default sampler obeys the header: most runs would then be missing in Langfuse too.
    tracer_provider = TracerProvider(resource=resource, sampler=ALWAYS_ON)
    readers, handler = [], None
    if endpoint:
        tracer_provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=f"{endpoint}/v1/traces")))
        readers = [PeriodicExportingMetricReader(OTLPMetricExporter(endpoint=f"{endpoint}/v1/metrics"),
                                                 export_interval_millis=10_000)]  # default 60 s: too slow for a class
        logger_provider = LoggerProvider(resource=resource)
        logger_provider.add_log_record_processor(
            BatchLogRecordProcessor(OTLPLogExporter(endpoint=f"{endpoint}/v1/logs")))
        handler = LoggingHandler(logger_provider=logger_provider)
    trace.set_tracer_provider(tracer_provider)  # init_langfuse() finds it and adds its own processor
    metrics.set_meter_provider(MeterProvider(resource=resource, metric_readers=readers))
    # One span per HTTP request. Probes are excluded; "send"/"receive" would add one span per streamed event.
    FastAPIInstrumentor.instrument_app(app, excluded_urls="health,ready,version,ui", exclude_spans=["send", "receive"])
    return handler
