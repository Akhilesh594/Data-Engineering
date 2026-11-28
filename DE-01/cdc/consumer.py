"""Continuous raw JSONB mirror with PostgreSQL-backed replay protection.

Kafka commits follow the transaction that applies a row, event and offset.
This is at-least-once delivery with idempotent application, not end-to-end
exactly-once delivery. Row/date values retain Debezium's raw encoding.
"""
import json
import logging
import os
import signal

import psycopg2
from psycopg2 import sql
from psycopg2.extras import Json
from confluent_kafka import Consumer, KafkaException, TopicPartition

KEYS = {'customers': ('customer_id',), 'products': ('product_id',),
        'orders': ('order_id',), 'order_details': ('order_id', 'product_id')}
TOPICS = {f'northwind_cdc.public.{name}': name for name in KEYS}


def decode_event(topic, key_bytes, value_bytes):
    if topic not in TOPICS:
        raise ValueError(f'Unexpected topic: {topic}')
    table = TOPICS[topic]
    key = json.loads(key_bytes) if key_bytes else None
    if not isinstance(key, dict) or set(key) != set(KEYS[table]) or any(v is None for v in key.values()):
        raise ValueError(f'{table}: missing or changed primary-key schema')
    if value_bytes is None:
        return table, key, 'tombstone', None, None
    event = json.loads(value_bytes)
    if not isinstance(event, dict):
        raise ValueError('Expected schema-free Debezium envelope')
    op = event.get('op')
    if op not in {'r', 'c', 'u', 'd'}:
        raise ValueError(f'Unsupported operation {op}; not acknowledged')
    source = event.get('source') or {}
    if source.get('db') != 'northwind' or source.get('schema') != 'public' or source.get('table') != table:
        raise ValueError('Event source does not match the configured Northwind table')
    after = event.get('after')
    if op in {'r', 'c', 'u'}:
        if not isinstance(after, dict) or any(after.get(k) != v for k, v in key.items()):
            raise ValueError(f'{table}: row and event key do not agree')
    return table, key, op, after, event


def initialize(conn):
    with conn, conn.cursor() as cur:
        cur.execute('''CREATE SCHEMA IF NOT EXISTS cdc_northwind;
            CREATE SCHEMA IF NOT EXISTS audit;
            CREATE TABLE IF NOT EXISTS cdc_northwind.current_rows (
                source_table text NOT NULL, row_key jsonb NOT NULL, row_data jsonb NOT NULL,
                topic text NOT NULL, partition_id integer NOT NULL, kafka_offset bigint NOT NULL,
                applied_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY(source_table, row_key));
            CREATE TABLE IF NOT EXISTS audit.cdc_offsets (
                topic text NOT NULL, partition_id integer NOT NULL, last_offset bigint NOT NULL,
                PRIMARY KEY(topic, partition_id));
            CREATE TABLE IF NOT EXISTS audit.cdc_events (
                topic text NOT NULL, partition_id integer NOT NULL, kafka_offset bigint NOT NULL,
                source_table text NOT NULL, operation text NOT NULL, row_key jsonb NOT NULL,
                envelope jsonb, applied_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY(topic, partition_id, kafka_offset));''')
        for table in KEYS:
            cur.execute(sql.SQL('''CREATE OR REPLACE VIEW {} AS
                SELECT row_key, row_data, kafka_offset, applied_at
                FROM cdc_northwind.current_rows WHERE source_table = %s''').format(
                    sql.Identifier('cdc_northwind', table)), (table,))


def apply_message(conn, message):
    table, key, op, after, envelope = decode_event(message.topic(), message.key(), message.value())
    location = (message.topic(), message.partition())
    with conn, conn.cursor() as cur:
        cur.execute('''INSERT INTO audit.cdc_offsets(topic, partition_id, last_offset)
            VALUES (%s,%s,-1) ON CONFLICT DO NOTHING''', location)
        cur.execute('''SELECT last_offset FROM audit.cdc_offsets
            WHERE topic = %s AND partition_id = %s FOR UPDATE''', location)
        if message.offset() <= cur.fetchone()[0]:
            return 'replay_skipped'
        if op == 'd':
            cur.execute('DELETE FROM cdc_northwind.current_rows WHERE source_table = %s AND row_key = %s',
                        (table, Json(key)))
        elif op in {'r', 'c', 'u'}:
            cur.execute('''INSERT INTO cdc_northwind.current_rows
                (source_table,row_key,row_data,topic,partition_id,kafka_offset)
                VALUES (%s,%s,%s,%s,%s,%s)
                ON CONFLICT(source_table,row_key) DO UPDATE SET row_data = EXCLUDED.row_data,
                topic = EXCLUDED.topic, partition_id = EXCLUDED.partition_id,
                kafka_offset = EXCLUDED.kafka_offset, applied_at = CURRENT_TIMESTAMP''',
                (table, Json(key), Json(after), *location, message.offset()))
        # Delete tombstones are recorded but never interpreted as new row data.
        cur.execute('''INSERT INTO audit.cdc_events
            (topic,partition_id,kafka_offset,source_table,operation,row_key,envelope)
            VALUES (%s,%s,%s,%s,%s,%s,%s)''',
            (*location, message.offset(), table, op, Json(key), Json(envelope)))
        cur.execute('''UPDATE audit.cdc_offsets SET last_offset = %s
            WHERE topic = %s AND partition_id = %s''', (message.offset(), *location))
    return op


def main():
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')
    consumer = Consumer({'bootstrap.servers': os.environ['KAFKA_BOOTSTRAP'],
        'group.id': 'de01-northwind-warehouse-v1', 'auto.offset.reset': 'error',
        'enable.auto.commit': False, 'enable.auto.offset.store': False,
        'allow.auto.create.topics': False})
    conn = psycopg2.connect(os.environ['WAREHOUSE_DSN'], connect_timeout=15)
    running = True

    def stop(*_):
        nonlocal running
        running = False

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    try:
        initialize(conn)
        def assign_from_warehouse(client, partitions):
            assignments = []
            for partition in partitions:
                with conn, conn.cursor() as cur:
                    cur.execute('SELECT last_offset FROM audit.cdc_offsets WHERE topic = %s AND partition_id = %s',
                                (partition.topic, partition.partition))
                    saved = cur.fetchone()
                next_offset = saved[0] + 1 if saved else 0
                low, high = client.get_watermark_offsets(partition, timeout=15)
                if next_offset < low or next_offset > high:
                    raise ValueError('Broker retention or restore has broken offset continuity; coordinated re-bootstrap required')
                assignments.append(TopicPartition(partition.topic, partition.partition, next_offset))
            client.assign(assignments)

        consumer.subscribe(list(TOPICS), on_assign=assign_from_warehouse)
        logging.info('CDC consumer started; waiting for Northwind topics')
        while running:
            message = consumer.poll(1.0)
            if message is None:
                continue
            if message.error():
                # Topics may not exist until the initial connector snapshot.
                if message.error().name() in {'UNKNOWN_TOPIC_OR_PART', '_UNKNOWN_TOPIC'}:
                    continue
                raise KafkaException(message.error())
            result = apply_message(conn, message)
            # The warehouse transaction has committed before acknowledging Kafka.
            consumer.commit(message=message, asynchronous=False)
            if result not in {'r', 'tombstone', 'replay_skipped'}:
                logging.info('Applied %s %s partition=%s offset=%s', result,
                             message.topic(), message.partition(), message.offset())
    finally:
        consumer.close()
        conn.close()


if __name__ == '__main__':
    main()
