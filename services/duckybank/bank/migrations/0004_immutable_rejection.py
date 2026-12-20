from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [("bank", "0003_rejection")]
    operations = [migrations.RunSQL(
        "CREATE TRIGGER immutable_rejection BEFORE UPDATE OR DELETE ON bank_rejection FOR EACH ROW EXECUTE FUNCTION block_mutation();",
        "DROP TRIGGER immutable_rejection ON bank_rejection;",
    )]
