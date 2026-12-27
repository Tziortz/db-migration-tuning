-- scenario: anti_join_unlogged_orders
-- baseline_pg
EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON)
SELECT o.order_id, o.external_order_id, o.status
FROM orders o
WHERE NOT EXISTS (
    SELECT 1
    FROM audit_log a
    WHERE a.entity_type = 'ORDER'
      AND a.entity_id = o.order_id
);

-- baseline_ora
EXPLAIN PLAN FOR
SELECT o.order_id, o.external_order_id, o.status
FROM orders o
WHERE NOT EXISTS (
    SELECT 1
    FROM audit_log a
    WHERE a.entity_type = 'ORDER'
      AND a.entity_id = o.order_id
);

-- tuned_pg
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_audit_entity_lookup
    ON audit_log (entity_type, entity_id);
ANALYZE audit_log;

-- tuned_ora
CREATE INDEX idx_audit_entity_lookup
    ON audit_log (entity_type, entity_id);
EXEC DBMS_STATS.GATHER_TABLE_STATS(USER, 'AUDIT_LOG', METHOD_OPT => 'FOR ALL COLUMNS SIZE AUTO');
