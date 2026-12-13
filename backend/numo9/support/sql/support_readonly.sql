-- Group role of the just-in-time production read access (T-05H-T07, Agreement §14).
-- Applied (idempotent) by `manage.py data_access grant` before each grant, and once by hand at
-- server set-up with the admin role:  psql "$ADMIN_DATABASE_URL" -f support_readonly.sql
--
-- numo9_support_ro: NOLOGIN, read-only (SELECT only, no sequences, no functions with side
-- effects), NOT BYPASSRLS — organisation tables stay behind row-level security, so a session
-- sees an organisation's rows only with app.current_org set to it (each JIT role gets the
-- granted organisation as its default). Members are the jit_* login roles, each VALID UNTIL
-- at most 4 hours after the grant.
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'numo9_support_ro') THEN
    CREATE ROLE numo9_support_ro NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;
  END IF;
END
$$;
GRANT USAGE ON SCHEMA public TO numo9_support_ro;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO numo9_support_ro;
-- Credentials and secrets are never readable, even with authorisation.
DO $$
DECLARE t text;
BEGIN
  FOR t IN SELECT tablename FROM pg_tables WHERE schemaname = 'public' AND (
    tablename IN ('accounts_user', 'django_session', 'socialaccount_socialtoken')
    OR tablename LIKE 'oauth2_provider_%' OR tablename LIKE 'mfa_%'
    OR tablename LIKE 'otp_%' OR tablename LIKE '%token%' OR tablename LIKE '%secret%')
  LOOP
    EXECUTE format('REVOKE ALL ON TABLE public.%I FROM numo9_support_ro', t);
  END LOOP;
END
$$;
