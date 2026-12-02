-- Hafta 5: araştırma geçmişi (CRUD). Soru, cevap ve kullanıcı notu research_sessions satırında saklanır.
-- Atıfların kaynak sayfa kimlikleri (12 hane) uuid olmadığı için sources/citations tablolarına değil,
-- cevabın kendisiyle birlikte result (jsonb) alanına yazılır.

ALTER TABLE research_sessions
    ADD COLUMN title      text,
    ADD COLUMN note       text,
    ADD COLUMN method     varchar(10) NOT NULL DEFAULT 'graphrag' CHECK (method IN ('graphrag', 'vektor')),
    ADD COLUMN depth      integer CHECK (depth BETWEEN 1 AND 3),
    ADD COLUMN result     jsonb,
    ADD COLUMN latency_ms integer;

CREATE INDEX ix_research_sessions_user_ts ON research_sessions (user_id, started_at DESC);
