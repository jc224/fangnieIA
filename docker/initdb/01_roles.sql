-- Idempotent. Run as a PostgreSQL superuser on the "fangni" database.
\set owner_password change_me
\set app_password change_me
\set platform_password change_me
\getenv owner_password FANGNI_OWNER_PASSWORD
\getenv app_password FANGNI_APP_PASSWORD
\getenv platform_password FANGNI_PLATFORM_PASSWORD

SELECT format('CREATE ROLE %I LOGIN', role_name)
FROM unnest(ARRAY['fangni_owner', 'fangni_app', 'fangni_platform']) AS role_name
WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = role_name)
\gexec

ALTER ROLE fangni_owner NOSUPERUSER NOBYPASSRLS PASSWORD :'owner_password';
ALTER ROLE fangni_app NOSUPERUSER NOBYPASSRLS PASSWORD :'app_password';
ALTER ROLE fangni_platform NOSUPERUSER BYPASSRLS PASSWORD :'platform_password';

SELECT 'CREATE DATABASE fangni_test'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'fangni_test')
\gexec

ALTER DATABASE fangni OWNER TO fangni_owner;
ALTER DATABASE fangni_test OWNER TO fangni_owner;
