-- scenario: events_range_filter
-- baseline_pg
EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON)
SELECT warehouse_code, event_type, COUNT(*) AS cnt, SUM(qty_delta) AS net_delta
FROM inventory_events
WHERE warehouse_code = 'WH-NL-02'
  AND event_ts >= NOW() - INTERVAL '30 days'
GROUP BY warehouse_code, event_type;

-- baseline_ora
EXPLAIN PLAN FOR
SELECT warehouse_code, event_type, COUNT(*) AS cnt, SUM(qty_delta) AS net_delta
FROM inventory_events
WHERE warehouse_code = 'WH-NL-02'
  AND event_ts >= SYSTIMESTAMP - INTERVAL '30' DAY
GROUP BY warehouse_code, event_type;

-- tuned_pg
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_inv_events_wh_ts
    ON inventory_events (warehouse_code, event_ts)
    INCLUDE (event_type, qty_delta);
ANALYZE inventory_events;

-- tuned_ora
CREATE INDEX idx_inv_events_wh_ts
    ON inventory_events (warehouse_code, event_ts, event_type, qty_delta);
EXEC DBMS_STATS.GATHER_TABLE_STATS(USER, 'INVENTORY_EVENTS', METHOD_OPT => 'FOR ALL COLUMNS SIZE AUTO');
