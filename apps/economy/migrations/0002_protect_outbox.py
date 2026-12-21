from django.db import migrations

FIELDS = ('id','user_id','reward_id','key','fingerprint','subject','bank','amount','snapshot','created')

def install(apps, schema_editor):
    vendor = schema_editor.connection.vendor
    if vendor == 'sqlite':
        changed = ' OR '.join(f'NEW.{f} IS NOT OLD.{f}' for f in FIELDS)
        changed += ' OR (OLD.receipt IS NOT NULL AND NEW.receipt IS NOT OLD.receipt) OR (OLD.reversal IS NOT NULL AND NEW.reversal IS NOT OLD.reversal) OR (OLD.training_id IS NOT NULL AND NEW.training_id IS NOT OLD.training_id)'
        schema_editor.execute(f"CREATE TRIGGER p7_outbox_immutable BEFORE UPDATE ON economy_outbox WHEN {changed} BEGIN SELECT RAISE(ABORT, 'P7 immutable operation'); END")
    elif vendor == 'postgresql':
        changed = ' OR '.join(f'NEW.{f} IS DISTINCT FROM OLD.{f}' for f in FIELDS)
        changed += ' OR (OLD.receipt IS NOT NULL AND NEW.receipt IS DISTINCT FROM OLD.receipt) OR (OLD.reversal IS NOT NULL AND NEW.reversal IS DISTINCT FROM OLD.reversal) OR (OLD.training_id IS NOT NULL AND NEW.training_id IS DISTINCT FROM OLD.training_id)'
        schema_editor.execute(f"CREATE FUNCTION p7_outbox_guard() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN IF {changed} THEN RAISE EXCEPTION 'P7 immutable operation' USING ERRCODE='23514'; END IF; RETURN NEW; END; $$")
        schema_editor.execute('CREATE TRIGGER p7_outbox_immutable BEFORE UPDATE ON economy_outbox FOR EACH ROW EXECUTE FUNCTION p7_outbox_guard()')
    else:
        raise RuntimeError('Unsupported P7 database')


def uninstall(apps, schema_editor):
    if schema_editor.connection.vendor == 'postgresql':
        schema_editor.execute('DROP TRIGGER p7_outbox_immutable ON economy_outbox')
        schema_editor.execute('DROP FUNCTION p7_outbox_guard()')
    else:
        schema_editor.execute('DROP TRIGGER p7_outbox_immutable')


class Migration(migrations.Migration):
    dependencies = [('economy', '0001_initial')]
    operations = [migrations.RunPython(install, uninstall)]
