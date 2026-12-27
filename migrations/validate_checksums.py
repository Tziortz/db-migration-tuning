import hashlib
import os
import oracledb
import psycopg


def sha256_rows(rows):
    h = hashlib.sha256()
    for r in rows:
        h.update(("|".join("" if v is None else str(v) for v in r) + "\n").encode("utf-8"))
    return h.hexdigest()


def fetch_pg_checks():
    conn = psycopg.connect(
        host="localhost",
        port=5432,
        dbname=os.getenv("POSTGRES_DB", "lab_db"),
        user=os.getenv("POSTGRES_USER", "lab_app"),
        password=os.getenv("POSTGRES_PASSWORD", "LabAppPwd_2026!"),
    )
    checks = {}
    with conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT external_order_id, warehouse_code, wave_code, status, priority
                FROM orders
                ORDER BY external_order_id
                """
            )
            checks["orders"] = sha256_rows(cur.fetchall())

            cur.execute(
                """
                SELECT event_uuid::text, warehouse_code, sku, event_type, qty_delta
                FROM inventory_events
                ORDER BY event_uuid
                """
            )
            checks["inventory_events"] = sha256_rows(cur.fetchall())

            cur.execute(
                """
                SELECT o.external_order_id, l.sku, l.qty_requested, l.qty_picked, l.line_status
                FROM order_lines l
                JOIN orders o ON o.order_id = l.order_id
                ORDER BY o.external_order_id, l.sku, l.qty_requested, l.qty_picked, l.line_status
                """
            )
            checks["order_lines"] = sha256_rows(cur.fetchall())
    conn.close()
    return checks


def fetch_ora_checks():
    conn = oracledb.connect(
        user=os.getenv("ORACLE_APP_USER", "lab_app"),
        password=os.getenv("ORACLE_APP_PWD", "LabAppPwd_2026!"),
        dsn="localhost:1521/FREEPDB1",
    )
    checks = {}
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT external_order_id, warehouse_code, wave_code, status, priority
                FROM orders
                ORDER BY external_order_id
                """
            )
            checks["orders"] = sha256_rows(cur.fetchall())

            cur.execute(
                """
                SELECT event_uuid, warehouse_code, sku, event_type, qty_delta
                FROM inventory_events
                ORDER BY event_uuid
                """
            )
            checks["inventory_events"] = sha256_rows(cur.fetchall())

            cur.execute(
                """
                SELECT o.external_order_id, l.sku, l.qty_requested, l.qty_picked, l.line_status
                FROM order_lines l
                JOIN orders o ON o.order_id = l.order_id
                ORDER BY o.external_order_id, l.sku, l.qty_requested, l.qty_picked, l.line_status
                """
            )
            checks["order_lines"] = sha256_rows(cur.fetchall())
    finally:
        try:
            conn.close()
        except oracledb.Error:
            pass
    return checks


def main():
    pg = fetch_pg_checks()
    ora = fetch_ora_checks()

    mismatches = []
    for key in pg:
        match = pg[key] == ora[key]
        print(f"{key:<18} {'MATCH' if match else 'DIFF'}  pg={pg[key][:12]}  ora={ora[key][:12]}")
        if not match:
            mismatches.append(key)

    if mismatches:
        raise SystemExit(f"Checksum mismatch on: {', '.join(mismatches)}")


if __name__ == "__main__":
    main()
