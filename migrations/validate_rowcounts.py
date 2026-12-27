import os
import oracledb
import psycopg

TABLES = ["orders", "order_lines", "inventory_events", "audit_log"]


def get_pg_counts():
    conn = psycopg.connect(
        host="localhost",
        port=5432,
        dbname=os.getenv("POSTGRES_DB", "lab_db"),
        user=os.getenv("POSTGRES_USER", "lab_app"),
        password=os.getenv("POSTGRES_PASSWORD", "LabAppPwd_2026!"),
    )
    counts = {}
    with conn:
        with conn.cursor() as cur:
            for tbl in TABLES:
                cur.execute(f"SELECT COUNT(*) FROM {tbl}")
                counts[tbl] = cur.fetchone()[0]
    conn.close()
    return counts


def get_ora_counts():
    conn = oracledb.connect(
        user=os.getenv("ORACLE_APP_USER", "lab_app"),
        password=os.getenv("ORACLE_APP_PWD", "LabAppPwd_2026!"),
        dsn="localhost:1521/FREEPDB1",
    )
    counts = {}
    try:
        with conn.cursor() as cur:
            for tbl in TABLES:
                cur.execute(f"SELECT COUNT(*) FROM {tbl.upper()}")
                counts[tbl] = cur.fetchone()[0]
    finally:
        try:
            conn.close()
        except oracledb.Error:
            pass
    return counts


def main():
    pg = get_pg_counts()
    ora = get_ora_counts()

    mismatches = []
    print(f"{'TABLE':<20} {'POSTGRES':>10} {'ORACLE':>10} {'STATUS':>10}")
    print("-" * 54)
    for tbl in TABLES:
        ok = pg[tbl] == ora[tbl]
        status = "OK" if ok else "MISMATCH"
        if not ok:
            mismatches.append(tbl)
        print(f"{tbl:<20} {pg[tbl]:>10} {ora[tbl]:>10} {status:>10}")

    if mismatches:
        raise SystemExit(f"Row-count mismatch on: {', '.join(mismatches)}")


if __name__ == "__main__":
    main()
