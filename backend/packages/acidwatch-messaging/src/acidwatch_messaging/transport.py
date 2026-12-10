from __future__ import annotations

import json
import asyncio
from collections.abc import Awaitable, Callable
from types import TracebackType
from typing import Any, Protocol, Self

import aio_pika
from azure.servicebus import ServiceBusMessage
from azure.servicebus.aio import AutoLockRenewer, ServiceBusClient
from opentelemetry.instrumentation.aio_pika import AioPikaInstrumentor
from pamqp.common import FieldTable
from pydantic import BaseModel

from acidwatch_messaging.queues import DEAD_LETTER_QUEUE, RESULTS_QUEUE

AioPikaInstrumentor().instrument()

MESSAGE_LOCK_RENEWAL_SECONDS = 7200
Payload = BaseModel | dict[str, Any]


def _payload_json(payload: Payload) -> str:
    if isinstance(payload, BaseModel):
        return payload.model_dump_json()
    return json.dumps(payload)


class Message(Protocol):
    body: dict[str, Any]

    async def ack(self) -> None: ...

    async def reject(self) -> None: ...


Handler = Callable[[Message], Awaitable[None]]


class Transport(Protocol):
    async def publish(self, queue_name: str, payload: Payload) -> None: ...

    async def consume(self, queue_name: str, handler: Handler) -> None: ...


class RabbitMQMessage:
    def __init__(self, message: aio_pika.abc.AbstractIncomingMessage):
        self._message = message
        self.body: dict[str, Any] = json.loads(message.body)

    async def ack(self) -> None:
        await self._message.ack()

    async def reject(self) -> None:
        await self._message.reject(requeue=False)


class RabbitMQTransport:
    def __init__(self, broker_url: str, queue_names: list[str]):
        self._broker_url = broker_url
        self._queue_names = list(dict.fromkeys(queue_names))
        self._declared: set[str] = set()
        self._connection: aio_pika.abc.AbstractRobustConnection | None = None
        self._publish_channel: aio_pika.abc.AbstractChannel | None = None

    async def __aenter__(self) -> Self:
        self._connection = await aio_pika.connect_robust(self._broker_url)
        self._publish_channel = await self._connection.channel(publisher_confirms=True)
        await self._declare_queues(self._publish_channel)
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        if self._connection is not None:
            await self._connection.close()

    async def _declare_queues(self, channel: aio_pika.abc.AbstractChannel) -> None:
        if RESULTS_QUEUE in self._queue_names:
            await channel.declare_queue(DEAD_LETTER_QUEUE, durable=True)

        for queue_name in self._queue_names:
            await self._declare_queue(channel, queue_name)

    async def _declare_queue(
        self, channel: aio_pika.abc.AbstractChannel, queue_name: str
    ) -> None:
        if queue_name != DEAD_LETTER_QUEUE:
            arguments: FieldTable | None = None
            if queue_name == RESULTS_QUEUE:
                arguments = {
                    "x-dead-letter-exchange": "",
                    "x-dead-letter-routing-key": DEAD_LETTER_QUEUE,
                }
            await channel.declare_queue(
                queue_name,
                durable=True,
                arguments=arguments,
            )
        self._declared.add(queue_name)

    async def publish(self, queue_name: str, payload: Payload) -> None:
        if self._publish_channel is None:
            raise RuntimeError("Transport is not open")
        # Queues that were not known when the transport was opened, such as
        # the job queue of a model that was announced later.
        if queue_name not in self._declared:
            await self._declare_queue(self._publish_channel, queue_name)
        await self._publish_channel.default_exchange.publish(
            aio_pika.Message(
                body=_payload_json(payload).encode(),
                delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
                content_type="application/json",
            ),
            routing_key=queue_name,
            mandatory=True,
        )

    async def consume(self, queue_name: str, handler: Handler) -> None:
        if self._connection is None:
            raise RuntimeError("Transport is not open")

        channel = await self._connection.channel()
        await channel.set_qos(prefetch_count=1)
        failure: asyncio.Future[None] = asyncio.get_running_loop().create_future()

        async def on_message(message: aio_pika.abc.AbstractIncomingMessage) -> None:
            try:
                await handler(RabbitMQMessage(message))
            except Exception as error:
                if not failure.done():
                    failure.set_exception(error)

        try:
            queue = await channel.declare_queue(queue_name, passive=True)
            await queue.consume(on_message)
            await failure
        finally:
            await channel.close()


class AzureServiceBusMessage:
    def __init__(self, message: Any, receiver: Any):
        self._message = message
        self._receiver = receiver
        self.body: dict[str, Any] = json.loads(b"".join(message.body))

    async def ack(self) -> None:
        await self._receiver.complete_message(self._message)

    async def reject(self) -> None:
        await self._receiver.dead_letter_message(self._message)


class AzureServiceBusTransport:
    def __init__(self, connection_string: str, queue_names: list[str]):
        self._connection_string = connection_string
        self._client: ServiceBusClient | None = None
        self._senders: dict[str, Any] = {}
        self._sender_locks: dict[str, asyncio.Lock] = {}

    async def __aenter__(self) -> Self:
        self._client = ServiceBusClient.from_connection_string(self._connection_string)
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        if self._client is not None:
            for sender in self._senders.values():
                await sender.close()
            self._senders.clear()
            self._sender_locks.clear()
            await self._client.close()

    async def publish(self, queue_name: str, payload: Payload) -> None:
        if self._client is None:
            raise RuntimeError("Transport is not open")
        sender = self._senders.get(queue_name)
        if sender is None:
            sender = self._client.get_queue_sender(queue_name)
            self._senders[queue_name] = sender
            self._sender_locks[queue_name] = asyncio.Lock()
        async with self._sender_locks[queue_name]:
            await sender.send_messages(
                ServiceBusMessage(
                    _payload_json(payload),
                    content_type="application/json",
                )
            )

    async def consume(self, queue_name: str, handler: Handler) -> None:
        if self._client is None:
            raise RuntimeError("Transport is not open")
        receiver = self._client.get_queue_receiver(
            queue_name,
            prefetch_count=1,
        )
        async with (
            receiver,
            AutoLockRenewer(
                max_lock_renewal_duration=MESSAGE_LOCK_RENEWAL_SECONDS
            ) as renewer,
        ):
            async for message in receiver:
                renewer.register(receiver, message)
                await handler(AzureServiceBusMessage(message, receiver))


def create_transport(
    broker_url: str,
    queue_names: list[str],
    backend: str = "",
) -> RabbitMQTransport | AzureServiceBusTransport:
    selected = backend.strip().lower()
    if selected in {"azure_service_bus", "servicebus"} or (
        not selected and broker_url.startswith("Endpoint=")
    ):
        return AzureServiceBusTransport(broker_url, queue_names)
    return RabbitMQTransport(broker_url, queue_names)
