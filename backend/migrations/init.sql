-- CodeSentinel AI — PostgreSQL initialization
-- This file runs once when the Postgres container is first created.
-- Alembic handles the actual schema; we only need to ensure the
-- database and extensions exist before Alembic runs.

-- Enable UUID generation (used as primary keys)
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- Enable pg_trgm for fast text search (optional, for future full-text search)
CREATE EXTENSION IF NOT EXISTS "pg_trgm";

-- Set timezone
SET timezone = 'UTC';
