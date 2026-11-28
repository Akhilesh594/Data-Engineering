-- Each check must return zero bad rows. The Python runner fails otherwise.
SELECT 'duplicate_accounts' AS check_name, COUNT(*) AS bad_rows
FROM (SELECT account_id FROM raw.accounts GROUP BY account_id HAVING COUNT(*) > 1) x
UNION ALL
SELECT 'duplicate_api_users', COUNT(*)
FROM (SELECT user_id FROM raw.api_users GROUP BY user_id HAVING COUNT(*) > 1) x
UNION ALL
SELECT 'duplicate_regions', COUNT(*)
FROM (SELECT account_id FROM raw.account_regions GROUP BY account_id HAVING COUNT(*) > 1) x
UNION ALL
SELECT 'invalid_accounts', COUNT(*) FROM raw.accounts
WHERE account_id IS NULL OR account_id <= 0 OR plan IS NULL
   OR plan NOT IN ('free', 'pro') OR updated_at IS NULL
UNION ALL
SELECT 'invalid_api_users', COUNT(*) FROM raw.api_users
WHERE user_id IS NULL OR user_id <= 0 OR payload IS NULL
   OR NULLIF(TRIM(payload->>'name'), '') IS NULL
UNION ALL
SELECT 'invalid_regions', COUNT(*) FROM raw.account_regions
WHERE account_id IS NULL OR account_id <= 0 OR region IS NULL
   OR region NOT IN ('South', 'North', 'West', 'East')
UNION ALL
SELECT 'accounts_missing_api_user', COUNT(*) FROM raw.accounts a
LEFT JOIN raw.api_users u ON a.account_id = u.user_id WHERE u.user_id IS NULL
UNION ALL
SELECT 'accounts_missing_region', COUNT(*) FROM raw.accounts a
LEFT JOIN raw.account_regions r ON a.account_id = r.account_id WHERE r.account_id IS NULL
UNION ALL
SELECT 'regions_missing_account', COUNT(*) FROM raw.account_regions r
LEFT JOIN raw.accounts a ON r.account_id = a.account_id WHERE a.account_id IS NULL;
