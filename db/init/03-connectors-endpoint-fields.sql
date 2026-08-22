-- =====================================================================
-- Eval Platform - connectors endpoint fields migration
-- Hỗ trợ form "New endpoint" của connector:
-- method, request body template, tab auth, tab headers và test call.
--
-- Lưu ý: các file trong db/init chỉ tự chạy khi Postgres volume rỗng
-- (lần init đầu). Với database đã tồn tại, chạy tay file này:
--
--   docker exec -i eval-postgres psql -U eval -d evaldb < db/init/03-connectors-endpoint-fields.sql
-- =====================================================================

ALTER TABLE connectors
    ADD COLUMN IF NOT EXISTS method TEXT NOT NULL DEFAULT 'POST',
    ADD COLUMN IF NOT EXISTS body_template TEXT,
    ADD COLUMN IF NOT EXISTS auth_type TEXT NOT NULL DEFAULT 'none',
    ADD COLUMN IF NOT EXISTS auth_config JSONB NOT NULL DEFAULT '{}',
    ADD COLUMN IF NOT EXISTS headers JSONB NOT NULL DEFAULT '{}',
    ADD COLUMN IF NOT EXISTS output_path TEXT;

COMMENT ON COLUMN connectors.method IS 'HTTP method for the connector endpoint: GET, POST, PUT, PATCH, DELETE.';
COMMENT ON COLUMN connectors.body_template IS 'Request JSON/text template. Supports variables such as {{input}}, {{threadId}}, {{messages}}.';
COMMENT ON COLUMN connectors.auth_type IS 'Authentication type selected in the endpoint form: none, bearer, api_key, basic.';
COMMENT ON COLUMN connectors.auth_config IS 'Authentication config JSON. Sensitive values should be masked by clients after creation.';
COMMENT ON COLUMN connectors.headers IS 'Extra HTTP headers JSON object sent when testing/calling the connector.';
COMMENT ON COLUMN connectors.output_path IS 'JSONPath used to extract text from connector responses, e.g. $.choices[0].message.content.';

ALTER TABLE tags
    ADD COLUMN IF NOT EXISTS description TEXT,
    ADD COLUMN IF NOT EXISTS created_at TIMESTAMPTZ NOT NULL DEFAULT now();

COMMENT ON COLUMN tags.description IS 'Optional label description shown in workspace tag management.';
