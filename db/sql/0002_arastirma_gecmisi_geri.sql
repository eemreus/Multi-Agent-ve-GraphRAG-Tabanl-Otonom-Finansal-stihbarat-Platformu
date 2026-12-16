DROP INDEX IF EXISTS ix_research_sessions_user_ts;
ALTER TABLE research_sessions
    DROP COLUMN IF EXISTS latency_ms,
    DROP COLUMN IF EXISTS result,
    DROP COLUMN IF EXISTS depth,
    DROP COLUMN IF EXISTS method,
    DROP COLUMN IF EXISTS note,
    DROP COLUMN IF EXISTS title;
