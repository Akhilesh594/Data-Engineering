-- Learning preview only. dbt staging/intermediate/marts come in milestone 2.
-- Grain: one row per source account. Quality checks enforce one-to-one joins.
CREATE OR REPLACE VIEW preview.account_directory AS
SELECT
    a.account_id,
    u.payload->>'name' AS display_name,
    a.plan,
    r.region
FROM raw.accounts a
JOIN raw.api_users u ON a.account_id = u.user_id
JOIN raw.account_regions r ON a.account_id = r.account_id;
