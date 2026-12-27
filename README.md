# Oracle–PostgreSQL Migration & Parity Lab

A reproducible local lab comparing **Oracle Database Free** and **PostgreSQL 17** on a warehouse order-wave schema, built with Docker Compose, deterministic Python seeding, and automated migration-parity checks.

## What's Inside
- **Dual-engine environment (`docker-compose.yml`, `schema/`):** Side-by-side Oracle Free and PostgreSQL instances modeling `orders`, `order_lines`, `inventory_events`, and `audit_log`.
- **Deterministic seeder (`generator/seed_data.py`):** Generates identical, skewed synthetic datasets across both engines (`small` scale, `seed=42`: `5,000` orders, `12,456` order lines, `20,000` inventory events, `1,666` audit entries).
- **Parity validation (`migrations/`):**
  - `validate_rowcounts.py` — verifies table-level row-count alignment.
  - `validate_checksums.py` — computes SHA-256 checksums using natural keys (`external_order_id`, `event_uuid`) to avoid false diffs from surrogate ID sequences.
  - `type_mapping_matrix.md` — documents Oracle-to-PostgreSQL type and behavior trade-offs.
- **Query-tuning scenarios (`tuning/scenarios/`):** Four baseline vs. indexed SQL workloads (composite selectivity, join aggregation, time-range filtering, and `NOT EXISTS` anti-joins).

## Quick Start
```bash
cp .env.example .env
docker compose up -d
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
set -a && source .env && set +a
python generator/seed_data.py --scale small --seed 42
python migrations/validate_rowcounts.py
python migrations/validate_checksums.py
