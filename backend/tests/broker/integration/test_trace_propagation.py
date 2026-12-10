from __future__ import annotations

import pytest
from opentelemetry import trace
from opentelemetry.trace import NonRecordingSpan, SpanContext, TraceFlags

from acidwatch_messaging import HEARTBEATS_QUEUE
from tests.broker.integration.conftest import consume_messages, requires_docker

pytestmark = [requires_docker, pytest.mark.asyncio]


async def test_message_is_consumed_within_the_trace_it_was_published_in(transport):
    published = SpanContext(
        trace_id=0x0AF7651916CD43DD8448EB211C80319C,
        span_id=0xB7AD6B7169203331,
        is_remote=False,
        trace_flags=TraceFlags(TraceFlags.SAMPLED),
    )
    with trace.use_span(NonRecordingSpan(published)):
        await transport.publish(HEARTBEATS_QUEUE, {})

    consumed = []

    async def handle(message):
        consumed.append(trace.get_current_span().get_span_context().trace_id)
        await message.ack()

    await consume_messages(transport, HEARTBEATS_QUEUE, 1, handle)

    assert consumed == [published.trace_id]
