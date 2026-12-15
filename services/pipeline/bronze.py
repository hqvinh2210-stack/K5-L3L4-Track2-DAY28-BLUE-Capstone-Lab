import json
import os
import re
import time
from typing import NamedTuple

import pyarrow as pa
from confluent_kafka import Consumer, KafkaException, TopicPartition

from services.pipeline.storage import Lake

TOPICS = {"vin.crm.accounts": "C", "vin.erp.orders": "O", "vin.erp.credit_requests": "R"}
SCHEMA = pa.schema(
    [
        ("topic", pa.string()),
        ("partition_id", pa.int32()),
        ("offset_id", pa.int64()),
        ("key_id", pa.string()),
        ("op", pa.string()),
        ("after_json", pa.string()),
        ("source_ms", pa.int64()),
    ]
)
OFFSETS = "state/kafka_offsets.json"
METADATA = "bronze/cdc"


class BronzeResult(NamedTuple):
    changed: bool
    rows: int


def event_row(
    topic: str,
    partition: int,
    offset: int,
    key_bytes: bytes | None,
    value: bytes,
) -> dict[str, object]:
    key = json.loads(key_bytes or b"null")
    envelope = json.loads(value)
    if not isinstance(key, dict) or not isinstance(envelope, dict):
        raise TypeError("expected JSON key and envelope")
    key_id, op = key.get("id"), envelope.get("op")
    if not isinstance(key_id, str) or not re.fullmatch(TOPICS[topic] + r"-[0-9]+", key_id):
        raise ValueError("invalid key")
    after = envelope.get("after")
    if op not in ("c", "r", "u", "d") or (
        op != "d" and (not isinstance(after, dict) or after.get("id") != key_id)
    ):
        raise ValueError("invalid operation or after payload")
    source = envelope.get("source")
    source_ms = source.get("ts_ms") if isinstance(source, dict) else None
    source_ms = source_ms or envelope.get("ts_ms")
    if type(source_ms) is not int or source_ms <= 0:
        raise ValueError("invalid source timestamp")
    return {
        "topic": topic,
        "partition_id": partition,
        "offset_id": offset,
        "key_id": key_id,
        "op": op,
        "after_json": json.dumps(after, ensure_ascii=False),
        "source_ms": source_ms,
    }


def consume(lake: Lake) -> BronzeResult:
    consumer = Consumer(
        {
            "bootstrap.servers": os.getenv("KAFKA_URL", "kafka:9092"),
            "group.id": "day28-bronze",
            "enable.auto.commit": False,
            "auto.offset.reset": "error",
        }
    )
    loaded = lake.get(OFFSETS) or {}
    offsets = {key: int(str(value)) for key, value in loaded.items()}
    bronze = lake.delta(METADATA)
    if bronze is not None:
        for row in bronze.to_pyarrow_table(
            columns=["topic", "partition_id", "offset_id"]
        ).to_pylist():
            key = f"{row['topic']}:{row['partition_id']}"
            offsets[key] = max(offsets.get(key, -1), row["offset_id"])
    targets: dict[str, int] = {}
    starts = []
    rows: list[dict[str, object]] = []
    try:
        cluster = consumer.list_topics(timeout=8)
        for topic in TOPICS:
            metadata = cluster.topics.get(topic)
            if metadata is None or metadata.error:
                continue
            for partition in metadata.partitions:
                cursor = TopicPartition(topic, partition)
                low, high = consumer.get_watermark_offsets(cursor, timeout=5)
                key = f"{topic}:{partition}"
                requested = offsets[key] + 1 if key in offsets else low
                if not low <= requested <= high:
                    raise RuntimeError(f"Saved Kafka offset out of range: {key}")
                if requested < high:
                    targets[key] = high
                    starts.append(TopicPartition(topic, partition, requested))
        if starts:
            consumer.assign(starts)
        deadline = time.monotonic() + 10
        while targets and len(rows) < 20_000 and time.monotonic() < deadline:
            message = consumer.poll(0.5)
            if message is None:
                continue
            if message.error():
                raise KafkaException(message.error())
            message_topic, message_partition, offset = (
                message.topic(),
                message.partition(),
                message.offset(),
            )
            if message_topic is None or message_partition is None or offset is None:
                raise RuntimeError("Kafka message lacked topic, partition or offset")
            topic, partition = message_topic, message_partition
            key = f"{topic}:{partition}"
            if key not in targets or offset >= targets[key]:
                continue
            value = message.value()
            if value is not None:
                try:
                    rows.append(event_row(topic, partition, offset, message.key(), value))
                except (ValueError, TypeError):
                    lake.put(
                        f"quarantine/cdc/{topic}/{partition}/{offset}.json",
                        {
                            "topic": topic,
                            "partition": partition,
                            "offset": offset,
                            "reason": "invalid Debezium envelope",
                        },
                    )
            offsets[key] = offset
            if offset + 1 >= targets[key]:
                del targets[key]
        if rows:
            lake.write(METADATA, pa.Table.from_pylist(rows, schema=SCHEMA), append=True)
        if offsets != loaded:
            lake.put(OFFSETS, offsets)
        current = lake.delta(METADATA)
        if current is None:
            return BronzeResult(False, 0)
        publication = lake.get("manifests/latest.json") or {}
        blocked = lake.get("state/blocked.json") or {}
        completed = {publication.get("bronze_version"), blocked.get("bronze_version")}
        return BronzeResult(current.version() not in completed, len(rows))
    finally:
        consumer.close()
