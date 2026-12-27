# Oracle-to-PostgreSQL Type Mapping Matrix

| Domain | Oracle 23 Free | PostgreSQL 17 | Notes |
| --- | --- | --- | --- |
| IDs | NUMBER(19) IDENTITY | BIGINT IDENTITY | Reset identity/sequences after bulk loads |
| Codes | VARCHAR2(64) | VARCHAR(64) | Check UTF-8 byte vs char limits |
| UUID | VARCHAR2(36) | UUID | Normalize casing before checksums |
| Timestamps | TIMESTAMP(6) WITH TIME ZONE | TIMESTAMPTZ | Keep UTC consistent |
