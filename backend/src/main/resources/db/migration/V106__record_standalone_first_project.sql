CREATE TABLE standalone_first_project (
    singleton BOOLEAN PRIMARY KEY DEFAULT true CHECK (singleton),
    operation_id UUID,
    installation_id TEXT,
    issuer TEXT,
    subject_id VARCHAR(255),
    project_name VARCHAR(100),
    project_id UUID,
    membership_id UUID,
    completed_at TIMESTAMPTZ,
    CHECK (num_nonnulls(operation_id, installation_id, issuer, subject_id, project_name,
                       project_id, membership_id, completed_at) IN (0, 8))
);

-- Deliberately no project or membership foreign key: deletion cannot reopen setup.
-- An ordinary creation on standalone also closes eligibility, even if later deleted.
DO $$
BEGIN
    IF to_regclass('devlog_installation.identity') IS NOT NULL THEN
        CREATE FUNCTION reserve_standalone_first_project() RETURNS trigger LANGUAGE plpgsql
        SET search_path = pg_catalog, public
        AS $function$
        BEGIN
            INSERT INTO public.standalone_first_project DEFAULT VALUES ON CONFLICT DO NOTHING;
            RETURN NEW;
        END;
        $function$;
        CREATE TRIGGER reserve_standalone_first_project
            AFTER INSERT ON projects FOR EACH ROW EXECUTE FUNCTION reserve_standalone_first_project();
    END IF;
END;
$$;
