import argparse
import json
import os
import re
import time
from pathlib import Path

import oracledb
import psycopg

SCENARIO_DIR = Path("tuning/scenarios")
ARTIFACTS_DIR = Path("artifacts")
PLANS_DIR = ARTIFACTS_DIR / "plans"


def parse_scenario(path: Path) -> dict[str, str]:
    text = path.read_text(encoding="utf-8")
    sections: dict[str, list[str]] = {}
    current = None
    for line in text.splitlines():
        m = re.match(r"^\s*--\s*(baseline_pg|baseline_ora|tuned_pg|tuned_ora)\s*$", line)
        if m:
            current = m.group(1)
            sections[current] = []
        elif current:
            sections[current].append(line)
    return {k: "\n".join(v).strip() for k, v in sections.items()}


def pg_connect():
    return psycopg.connect(
        host="localhost",
        port=5432,
        dbname=os.getenv("POSTGRES_DB", "lab_db"),
        user=os.getenv("POSTGRES_USER", "lab_app"),
        password=os.getenv("POSTGRES_PASSWORD", "LabAppPwd_2026!"),
        autocommit=True,
    )


def ora_connect():
    return oracledb.connect(
        user=os.getenv("ORACLE_APP_USER", "lab_app"),
        password=os.getenv("ORACLE_APP_PWD", "LabAppPwd_2026!"),
        dsn="localhost:1521/FREEPDB1",
    )


def run_pg_explain(conn, sql: str, runs: int) -> tuple[float, str]:
    durations_ms = []
    last_plan = ""
    with conn.cursor() as cur:
        for _ in range(runs):
            t0 = time.perf_counter()
            cur.execute(sql)
            row = cur.fetchone()
            durations_ms.append((time.perf_counter() - t0) * 1000.0)
            if row:
                last_plan = json.dumps(row[0], indent=2) if not isinstance(row[0], str) else row[0]
    return sum(durations_ms) / len(durations_ms), last_plan


def apply_pg_tuned(conn, sql: str) -> None:
    statements = [s.strip().rstrip(";") for s in sql.split(";") if s.strip()]
    with conn.cursor() as cur:
        for stmt in statements:
            try:
                cur.execute(stmt)
            except oracledb.DatabaseError as exc:
                err = exc.args[0]
                if getattr(err, "code", None) == 955 and "CREATE INDEX" in stmt.upper():
                    continue
                raise


def run_ora_explain(conn, sql: str, runs: int) -> tuple[float, str]:
    durations_ms = []
    plan_text = ""
    stmt_sql = sql.strip().rstrip(";")
    stmt_id = f"LAB_{int(time.time() * 1000)}"
    if stmt_sql.upper().startswith("EXPLAIN PLAN FOR "):
        stmt_sql = f"EXPLAIN PLAN SET STATEMENT_ID = '{stmt_id}' FOR " + stmt_sql[len("EXPLAIN PLAN FOR "):]
    with conn.cursor() as cur:
        for _ in range(runs):
            t0 = time.perf_counter()
            try:
                cur.execute(stmt_sql)
            except oracledb.DatabaseError as exc:
                raise RuntimeError(f"Oracle EXPLAIN failed ({exc}) for SQL:\n{stmt_sql}") from exc
            durations_ms.append((time.perf_counter() - t0) * 1000.0)
            cur.execute(
                "SELECT plan_table_output FROM TABLE(DBMS_XPLAN.DISPLAY('PLAN_TABLE', :1, 'TYPICAL'))",
                [stmt_id],
            )
            plan_text = "\n".join(r[0] for r in cur.fetchall())
    conn.commit()
    return sum(durations_ms) / len(durations_ms), plan_text


def apply_ora_tuned(conn, sql: str) -> None:
    for raw_line in sql.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.upper().startswith("EXEC "):
            plsql = f"BEGIN {line[5:].rstrip(';')}; END;"
            with conn.cursor() as cur:
                cur.execute(plsql)
            conn.commit()
    statements = [
        s.strip().rstrip(";")
        for s in "\n".join(
            l for l in sql.splitlines() if not l.strip().upper().startswith("EXEC ")
        ).split(";")
        if s.strip()
    ]
    with conn.cursor() as cur:
        for stmt in statements:
            try:
                cur.execute(stmt)
            except oracledb.DatabaseError as exc:
                msg = str(exc)
                err_obj = exc.args[0] if exc.args else None
                code = getattr(err_obj, "code", None)
                if (code == 955 or "ORA-00955" in msg) and "CREATE INDEX" in stmt.upper():
                    continue
                raise
    conn.commit()

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--scale", default="small")
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--output", default=str(ARTIFACTS_DIR / "benchmarks.json"))
    args = parser.parse_args()

    PLANS_DIR.mkdir(parents=True, exist_ok=True)
    Path(args.output).parent.mkdir(parents=True, exist_ok=True)

    scenario_files = sorted(SCENARIO_DIR.glob("*.sql"))
    if not scenario_files:
        raise SystemExit(f"No scenario files found in {SCENARIO_DIR}")

    pg_conn = pg_connect()
    ora_conn = ora_connect()

    results = {"scale": args.scale, "runs": args.runs, "scenarios": []}

    try:
        for path in scenario_files:
            name = path.stem
            parts = parse_scenario(path)

            pg_base_ms, pg_base_plan = run_pg_explain(pg_conn, parts["baseline_pg"], args.runs)
            ora_base_ms, ora_base_plan = run_ora_explain(ora_conn, parts["baseline_ora"], args.runs)

            apply_pg_tuned(pg_conn, parts["tuned_pg"])
            apply_ora_tuned(ora_conn, parts["tuned_ora"])

            pg_tuned_ms, pg_tuned_plan = run_pg_explain(pg_conn, parts["baseline_pg"], args.runs)
            ora_tuned_ms, ora_tuned_plan = run_ora_explain(ora_conn, parts["baseline_ora"], args.runs)

            (PLANS_DIR / f"{name}_pg_base.json").write_text(pg_base_plan, encoding="utf-8")
            (PLANS_DIR / f"{name}_pg_tuned.json").write_text(pg_tuned_plan, encoding="utf-8")
            (PLANS_DIR / f"{name}_ora_base.txt").write_text(ora_base_plan, encoding="utf-8")
            (PLANS_DIR / f"{name}_ora_tuned.txt").write_text(ora_tuned_plan, encoding="utf-8")

            record = {
                "scenario": name,
                "postgres": {"baseline_ms": round(pg_base_ms, 3), "tuned_ms": round(pg_tuned_ms, 3)},
                "oracle": {"baseline_ms": round(ora_base_ms, 3), "tuned_ms": round(ora_tuned_ms, 3)},
            }
            results["scenarios"].append(record)
            print(
                f"{name:<32} "
                f"PG {pg_base_ms:7.2f} -> {pg_tuned_ms:7.2f} ms | "
                f"ORA {ora_base_ms:7.2f} -> {ora_tuned_ms:7.2f} ms"
            )
    finally:
        pg_conn.close()
        try:
            ora_conn.close()
        except oracledb.Error:
            pass

    Path(args.output).write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"Wrote {args.output}")


if __name__ == "__main__":
    main()
