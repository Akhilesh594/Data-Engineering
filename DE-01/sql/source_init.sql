-- Synthetic learning fixture, NOT real customer data or a Northwind extract.
CREATE TABLE IF NOT EXISTS public.accounts (
    account_id integer PRIMARY KEY,
    plan text NOT NULL CHECK (plan IN ('free', 'pro')),
    updated_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP
);
INSERT INTO public.accounts(account_id, plan)
SELECT n, CASE WHEN n % 2 = 0 THEN 'pro' ELSE 'free' END
FROM generate_series(1, 10) n
ON CONFLICT (account_id) DO NOTHING;
