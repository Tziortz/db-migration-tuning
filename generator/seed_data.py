import argparse
import os
import random
import uuid
from datetime import datetime, timedelta, timezone

import oracledb
import psycopg

SCALES = {
    "small": {"orders": 5000, "events": 20000},
    "medium": {"orders": 50000, "events": 250000},
}

STATUS_WEIGHTS = [
    ("SHIPPED", 0.55),
    ("PACKED", 0.15),
    ("PICKING", 0.12),
    ("ALLOCATED", 0.10),
    ("NEW", 0.06),
    ("CANCELLED", 0.02),
]

WAREHOUSES = ["WH-IT-01", "WH-NL-02", "WH-CH-03", "WH-GR-04"]
EVENT_TYPES = ["PICK", "PACK", "PUTAWAY", "ADJUST", "RECOUNT"]


def weighted_choice(rng: random.Random, choices):
    r = rng.random()
    acc = 0.0
    for val, w in choices:
        acc += w
        if r <= acc:
            return val
    return choices[-1][0]


def generate_rows(scale: str, seed: int):
    rng = random.Random(seed)
    cfg = SCALES[scale]
    now = datetime.now(timezone.utc)

    orders = []
    order_lines = []
    audit_rows = []

    for i in range(1, cfg["orders"] + 1):
        wh = rng.choice(WAREHOUSES)
        wave = f"WAVE-{wh}-{(i % 200) + 1:03d}"
        status = weighted_choice(rng, STATUS_WEIGHTS)
        priority = 1 if rng.random() < 0.1 else rng.choice([2, 3, 4, 5])
        created = now - timedelta(days=rng.randint(0, 90), minutes=rng.randint(0, 1440))
        updated = created + timedelta(minutes=rng.randint(5, 1800))
        ext_id = f"EXT-{seed}-{i:08d}"

        orders.append((ext_id, wh, wave, status, priority, created, updated))

        line_count = rng.randint(1, 4)
        for _ in range(line_count):
            sku = f"SKU-{rng.randint(1, 1500):05d}"
            qty_req = rng.randint(1, 25)
            qty_picked = qty_req if status in ("PACKED", "SHIPPED") else rng.randint(0, qty_req)
            line_status = "DONE" if qty_picked == qty_req else "OPEN"
            order_lines.append((ext_id, sku, qty_req, qty_picked, line_status))

        if i % 3 == 0:
            audit_rows.append(("ORDER", i, f"STATUS_{status}", f"Seeded {wave}", updated))

    events = []
    for i in range(cfg["events"]):
        wh = rng.choice(WAREHOUSES)
        sku = f"SKU-{rng.randint(1, 1500):05d}"
        etype = rng.choice(EVENT_TYPES)
        delta = rng.randint(-20, 50) if etype in ("ADJUST", "PUTAWAY") else -rng.randint(1, 15)
        ts = now - timedelta(days=rng.randint(0, 180), seconds=rng.randint(0, 86400))
        events.append((str(uuid.UUID(int=rng.getrandbits(128))), wh, sku, etype, delta, ts))

    return orders, order_lines, events, audit_rows


def load_postgres(orders, order_lines, events, audit_rows):
    conn = psycopg.connect(
        host="localhost",
        port=5432,
        dbname=os.getenv("POSTGRES_DB", "lab_db"),
        user=os.getenv("POSTGRES_USER", "lab_app"),
        password=os.getenv("POSTGRES_PASSWORD", "LabAppPwd_2026!"),
    )
    with conn:
        with conn.cursor() as cur:
            cur.execute("TRUNCATE audit_log, inventory_events, order_lines, orders RESTART IDENTITY CASCADE")
            cur.executemany(
                """
                INSERT INTO orders (external_order_id, warehouse_code, wave_code, status, priority, created_at, updated_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                """,
                orders,
            )
            cur.execute("SELECT external_order_id, order_id FROM orders")
            order_map = dict(cur.fetchall())

            lines_payload = [
                (order_map[ext_id], sku, qty_req, qty_picked, line_status)
                for ext_id, sku, qty_req, qty_picked, line_status in order_lines
            ]
            cur.executemany(
                """
                INSERT INTO order_lines (order_id, sku, qty_requested, qty_picked, line_status)
                VALUES (%s, %s, %s, %s, %s)
                """,
                lines_payload,
            )
            cur.executemany(
                """
                INSERT INTO inventory_events (event_uuid, warehouse_code, sku, event_type, qty_delta, event_ts)
                VALUES (%s::uuid, %s, %s, %s, %s, %s)
                """,
                events,
            )
            cur.executemany(
                """
                INSERT INTO audit_log (entity_type, entity_id, action, payload_note, logged_at)
                VALUES (%s, %s, %s, %s, %s)
                """,
                audit_rows,
            )
    conn.close()


def load_oracle(orders, order_lines, events, audit_rows):
    conn = oracledb.connect(
        user=os.getenv("ORACLE_APP_USER", "lab_app"),
        password=os.getenv("ORACLE_APP_PWD", "LabAppPwd_2026!"),
        dsn="localhost:1521/FREEPDB1",
    )
    try:
        with conn.cursor() as cur:
            for tbl in ("AUDIT_LOG", "INVENTORY_EVENTS", "ORDER_LINES", "ORDERS"):
                cur.execute(f"DELETE FROM {tbl}")

            cur.executemany(
                """
                INSERT INTO orders (external_order_id, warehouse_code, wave_code, status, priority, created_at, updated_at)
                VALUES (:1, :2, :3, :4, :5, :6, :7)
                """,
                orders,
            )
            cur.execute("SELECT external_order_id, order_id FROM orders")
            order_map = dict(cur.fetchall())

            lines_payload = [
                (order_map[ext_id], sku, qty_req, qty_picked, line_status)
                for ext_id, sku, qty_req, qty_picked, line_status in order_lines
            ]
            cur.executemany(
                """
                INSERT INTO order_lines (order_id, sku, qty_requested, qty_picked, line_status)
                VALUES (:1, :2, :3, :4, :5)
                """,
                lines_payload,
            )
            cur.executemany(
                """
                INSERT INTO inventory_events (event_uuid, warehouse_code, sku, event_type, qty_delta, event_ts)
                VALUES (:1, :2, :3, :4, :5, :6)
                """,
                events,
            )
            cur.executemany(
                """
                INSERT INTO audit_log (entity_type, entity_id, action, payload_note, logged_at)
                VALUES (:1, :2, :3, :4, :5)
                """,
                audit_rows,
            )
        conn.commit()
    finally:
        try:
            conn.close()
        except oracledb.Error:
            pass


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--scale", choices=SCALES.keys(), default="small")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    orders, order_lines, events, audit_rows = generate_rows(args.scale, args.seed)
    load_postgres(orders, order_lines, events, audit_rows)
    load_oracle(orders, order_lines, events, audit_rows)
    print(f"Seeded scale={args.scale} seed={args.seed}: orders={len(orders)}, lines={len(order_lines)}, events={len(events)}, audit={len(audit_rows)}")


if __name__ == "__main__":
    main()
