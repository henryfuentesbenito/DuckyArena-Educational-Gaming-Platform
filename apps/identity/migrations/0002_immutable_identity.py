from django.db import migrations


def install(apps, schema_editor):
    if schema_editor.connection.vendor == 'postgresql':
        schema_editor.execute('''CREATE FUNCTION p6_identity_guard() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
          IF TG_OP = 'DELETE' THEN RAISE EXCEPTION 'identity deletion forbidden'; END IF;
          IF ROW(NEW.id, NEW.user_id, NEW.issuer, NEW.subject, NEW.global_subject, NEW.created)
             IS DISTINCT FROM ROW(OLD.id, OLD.user_id, OLD.issuer, OLD.subject, OLD.global_subject, OLD.created)
          THEN RAISE EXCEPTION 'identity immutable'; END IF;
          RETURN NEW;
        END; $$''')
        schema_editor.execute('CREATE TRIGGER p6_identity_guard BEFORE UPDATE OR DELETE ON identity_externalidentity FOR EACH ROW EXECUTE FUNCTION p6_identity_guard()')
    elif schema_editor.connection.vendor == 'sqlite':
        schema_editor.execute('''CREATE TRIGGER p6_identity_update BEFORE UPDATE ON identity_externalidentity
        WHEN NEW.id IS NOT OLD.id OR NEW.user_id IS NOT OLD.user_id OR NEW.issuer IS NOT OLD.issuer OR NEW.subject IS NOT OLD.subject OR NEW.global_subject IS NOT OLD.global_subject OR NEW.created IS NOT OLD.created
        BEGIN SELECT RAISE(ABORT, 'identity immutable'); END''')
        # SQLite flush uses DELETE; deletion protection is enforced by ORM below.
    else:
        raise RuntimeError('Unsupported identity database')


def uninstall(apps, schema_editor):
    if schema_editor.connection.vendor == 'postgresql':
        schema_editor.execute('DROP TRIGGER p6_identity_guard ON identity_externalidentity')
        schema_editor.execute('DROP FUNCTION p6_identity_guard()')
    elif schema_editor.connection.vendor == 'sqlite':
        schema_editor.execute('DROP TRIGGER p6_identity_update')


class Migration(migrations.Migration):
    dependencies = [('identity', '0001_initial')]
    operations = [migrations.RunPython(install, uninstall)]
