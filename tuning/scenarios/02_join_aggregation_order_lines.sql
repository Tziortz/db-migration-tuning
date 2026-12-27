-- scenario: join_aggregation_order_lines
-- baseline_pg
EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON)
SELECT o.warehouse_code, l.sku, SUM(l.qty_requested) AS total_req, SUM(l.qty_picked) AS total_picked
FROM orders o
JOIN order_lines l ON l.order_id = o.order_id
WHERE o.status IN ('ALLOCATED', 'PICKING')
  AND l.line_status = 'OPEN'
GROUP BY o.warehouse_code, l.sku
ORDER BY total_req DESC
LIMIT 100;

-- baseline_ora
EXPLAIN PLAN FOR
SELECT o.warehouse_code, l.sku, SUM(l.qty_requested) AS total_req, SUM(l.qty_picked) AS total_picked
FROM orders o
JOIN order_lines l ON l.order_id = o.order_id
WHERE o.status IN ('ALLOCATED', 'PICKING')
  AND l.line_status = 'OPEN'
GROUP BY o.warehouse_code, l.sku
ORDER BY total_req DESC
FETCH FIRST 100 ROWS ONLY;

-- tuned_pg
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_order_lines_status_order
    ON order_lines (line_status, order_id)
    INCLUDE (sku, qty_requested, qty_picked);
ANALYZE order_lines;

-- tuned_ora
CREATE INDEX idx_order_lines_status_order
    ON order_lines (line_status, order_id, sku, qty_requested, qty_picked);
EXEC DBMS_STATS.GATHER_TABLE_STATS(USER, 'ORDER_LINES', METHOD_OPT => 'FOR ALL COLUMNS SIZE AUTO');
