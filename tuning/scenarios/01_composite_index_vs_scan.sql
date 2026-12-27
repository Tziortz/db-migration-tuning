-- scenario: composite_index_vs_scan
-- baseline_pg
EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON)
SELECT order_id, external_order_id, wave_code, updated_at
FROM orders
WHERE warehouse_code = 'WH-IT-01'
  AND status = 'PICKING'
ORDER BY updated_at DESC
LIMIT 200;

-- baseline_ora
EXPLAIN PLAN FOR
SELECT order_id, external_order_id, wave_code, updated_at
FROM orders
WHERE warehouse_code = 'WH-IT-01'
  AND status = 'PICKING'
ORDER BY updated_at DESC
FETCH FIRST 200 ROWS ONLY;

-- tuned_pg
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_orders_wh_status_updated
    ON orders (warehouse_code, status, updated_at DESC)
    INCLUDE (external_order_id);
ANALYZE orders;

-- tuned_ora
CREATE INDEX idx_orders_wh_status_updated
    ON orders (warehouse_code, status, updated_at DESC);
EXEC DBMS_STATS.GATHER_TABLE_STATS(USER, 'ORDERS', METHOD_OPT => 'FOR ALL COLUMNS SIZE AUTO');
