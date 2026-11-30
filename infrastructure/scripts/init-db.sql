-- Bootstrap non-superuser application role for Business World Engine
DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = 'bwe_app') THEN
        CREATE ROLE bwe_app WITH LOGIN PASSWORD 'bwe_dev_password_change_me' NOSUPERUSER NOCREATEDB NOCREATEROLE;
    END IF;
END
$$;

GRANT CONNECT ON DATABASE bwe_dev TO bwe_app;
GRANT USAGE, CREATE ON SCHEMA public TO bwe_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO bwe_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT USAGE, SELECT ON SEQUENCES TO bwe_app;
