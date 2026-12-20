from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [("bank", "0001_initial")]
    operations = [
        migrations.RunSQL(
            """
 CREATE FUNCTION block_mutation() RETURNS trigger LANGUAGE plpgsql AS $$
 BEGIN RAISE EXCEPTION 'immutable ledger'; END $$;
 CREATE TRIGGER immutable BEFORE UPDATE OR DELETE ON bank_transaction
 FOR EACH ROW EXECUTE FUNCTION block_mutation();
 """,
            "DROP TRIGGER immutable ON bank_transaction; DROP FUNCTION block_mutation();",
        )
    ]
