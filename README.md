# Database Migration & Query-Tuning Lab

Docker Compose lab comparing Oracle Database Free and PostgreSQL with deterministic seeding and parity checks.

## Run
1. cp .env.example .env && docker compose up -d
2. source .venv/bin/activate && set -a && source .env && set +a
3. python generator/seed_data.py --scale small --seed 42
4. python migrations/validate_rowcounts.py && python migrations/validate_checksums.py
