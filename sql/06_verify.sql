-- ZeroDefect AI: Verification Queries for Neon SQL Editor
SELECT 'workspaces' AS table_name, COUNT(*) AS row_count FROM workspaces
UNION ALL SELECT 'products', COUNT(*) FROM products
UNION ALL SELECT 'customers', COUNT(*) FROM customers
UNION ALL SELECT 'batches_total', COUNT(*) FROM batches
UNION ALL SELECT 'batches_positive', COUNT(*) FROM batches WHERE complaint_within_30d = 1
UNION ALL SELECT 'batches_negative', COUNT(*) FROM batches WHERE complaint_within_30d = 0
UNION ALL SELECT 'complaints', COUNT(*) FROM complaints
UNION ALL SELECT 'model_runs_active', COUNT(*) FROM model_runs WHERE status = 'active'
UNION ALL SELECT 'alerts', COUNT(*) FROM alerts
UNION ALL SELECT 'actions', COUNT(*) FROM actions;
