from django.db import migrations

def install(apps, editor):
    Authority = apps.get_model("economy", "Authority")
    banks = list(apps.get_model("economy", "Outbox").objects.order_by().values_list("bank", flat=True).distinct())
    if len(banks) > 1:
        raise RuntimeError("Multiple P7 authorities")
    if banks:
        if apps.get_model("bank", "Transaction").objects.exists() or apps.get_model("bank", "Wallet").objects.filter(available_balance__gt=0).exists():
            raise RuntimeError("Mixed economic authorities")
        Authority.objects.create(bank=banks[0])
    execute = editor.execute
    fields = ("id", "outbox_id", "operator", "reason", "created")
    reward_fields = ("user_id", "source", "fact_id", "payload_fingerprint", "rules_version", "result_snapshot", "created_at")
    if editor.connection.vendor == "sqlite":
        changed = " OR ".join(f"NEW.{f} IS NOT OLD.{f}" for f in reward_fields)
        execute(f"CREATE TRIGGER p7_reward_guard BEFORE UPDATE ON ecomotor_rewardevent WHEN EXISTS(SELECT 1 FROM economy_outbox WHERE reward_id=OLD.id) AND ({changed}) BEGIN SELECT RAISE(ABORT,'Immutable reward'); END")
        execute("""CREATE TRIGGER p7_latch BEFORE INSERT ON economy_outbox BEGIN
            SELECT CASE WHEN EXISTS(SELECT 1 FROM bank_transaction) OR EXISTS(SELECT 1 FROM bank_wallet WHERE available_balance>0) THEN RAISE(ABORT,'Local economic history') END;
            INSERT INTO economy_authority(id,bank) VALUES(1,NEW.bank) ON CONFLICT(id) DO NOTHING;
            SELECT CASE WHEN NOT EXISTS(SELECT 1 FROM economy_authority WHERE bank=NEW.bank) THEN RAISE(ABORT,'Authority mismatch') END;
            END""")
        execute("CREATE TRIGGER p7_authority_update BEFORE UPDATE ON economy_authority BEGIN SELECT RAISE(ABORT,'Immutable authority'); END")
        for table, op, extra in (("bank_transaction","INSERT",""),("bank_transaction","UPDATE",""),("bank_wallet","INSERT"," AND NEW.available_balance<>0"),("bank_wallet","UPDATE"," AND NEW.available_balance IS NOT OLD.available_balance")):
            execute(f"CREATE TRIGGER p7_local_{table}_{op} BEFORE {op} ON {table} WHEN EXISTS(SELECT 1 FROM economy_authority){extra} BEGIN SELECT RAISE(ABORT,'External authority'); END")
        changed = " OR ".join(f"NEW.{f} IS NOT OLD.{f}" for f in fields)
        execute(f"CREATE TRIGGER p7_retry_guard BEFORE UPDATE ON economy_creditretry WHEN {changed} OR (OLD.receipt IS NOT NULL AND NEW.receipt IS NOT OLD.receipt) BEGIN SELECT RAISE(ABORT,'Immutable retry'); END")
    else:
        changed = " OR ".join(f"NEW.{f} IS DISTINCT FROM OLD.{f}" for f in reward_fields)
        execute(f"CREATE FUNCTION p7_reward_fn() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN IF EXISTS(SELECT 1 FROM economy_outbox WHERE reward_id=OLD.id) AND ({changed}) THEN RAISE EXCEPTION 'Immutable reward' USING ERRCODE='23514'; END IF; RETURN NEW; END $$")
        execute("CREATE TRIGGER p7_reward_guard BEFORE UPDATE ON ecomotor_rewardevent FOR EACH ROW EXECUTE FUNCTION p7_reward_fn()")
        execute("""CREATE FUNCTION p7_latch_fn() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN
            PERFORM pg_advisory_xact_lock(7137007);
            IF EXISTS(SELECT 1 FROM bank_transaction) OR EXISTS(SELECT 1 FROM bank_wallet WHERE available_balance>0) THEN RAISE EXCEPTION 'Local economic history' USING ERRCODE='23514'; END IF;
            INSERT INTO economy_authority(id,bank) VALUES(1,NEW.bank) ON CONFLICT(id) DO NOTHING;
            IF NOT EXISTS(SELECT 1 FROM economy_authority WHERE bank=NEW.bank) THEN RAISE EXCEPTION 'Authority mismatch' USING ERRCODE='23514'; END IF;
            RETURN NEW; END $$""")
        execute("CREATE TRIGGER p7_latch BEFORE INSERT ON economy_outbox FOR EACH ROW EXECUTE FUNCTION p7_latch_fn()")
        execute("""CREATE FUNCTION p7_local_fn() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN
            PERFORM pg_advisory_xact_lock(7137007);
            IF EXISTS(SELECT 1 FROM economy_authority) THEN RAISE EXCEPTION 'External authority' USING ERRCODE='23514'; END IF;
            RETURN NEW; END $$""")
        execute("CREATE TRIGGER p7_local_tx BEFORE INSERT OR UPDATE ON bank_transaction FOR EACH ROW EXECUTE FUNCTION p7_local_fn()")
        execute("CREATE TRIGGER p7_local_wallet_insert BEFORE INSERT ON bank_wallet FOR EACH ROW WHEN (NEW.available_balance<>0) EXECUTE FUNCTION p7_local_fn()")
        execute("CREATE TRIGGER p7_local_wallet_update BEFORE UPDATE ON bank_wallet FOR EACH ROW WHEN (NEW.available_balance IS DISTINCT FROM OLD.available_balance) EXECUTE FUNCTION p7_local_fn()")
        execute("CREATE FUNCTION p7_no_mutation() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'Immutable economic evidence' USING ERRCODE='23514'; END $$")
        for table in ("economy_authority","economy_outbox","economy_creditretry"):
            execute(f"CREATE TRIGGER p7_no_delete BEFORE DELETE ON {table} FOR EACH ROW EXECUTE FUNCTION p7_no_mutation()")
        execute("CREATE TRIGGER p7_authority_update BEFORE UPDATE ON economy_authority FOR EACH ROW EXECUTE FUNCTION p7_no_mutation()")
        changed = " OR ".join(f"NEW.{f} IS DISTINCT FROM OLD.{f}" for f in fields)
        execute(f"CREATE FUNCTION p7_retry_fn() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN IF {changed} OR (OLD.receipt IS NOT NULL AND NEW.receipt IS DISTINCT FROM OLD.receipt) THEN RAISE EXCEPTION 'Immutable retry' USING ERRCODE='23514'; END IF; RETURN NEW; END $$")
        execute("CREATE TRIGGER p7_retry_guard BEFORE UPDATE ON economy_creditretry FOR EACH ROW EXECUTE FUNCTION p7_retry_fn()")

def uninstall(apps, editor):
    # Removing a latch from an activated database would re-enable local money.
    if apps.get_model("economy","Authority").objects.exists():
        raise RuntimeError("Restore a pre-P7 copy instead of reversing authority")
    if editor.connection.vendor == "sqlite":
        for name in ("p7_reward_guard","p7_latch","p7_authority_update","p7_retry_guard","p7_local_bank_transaction_INSERT","p7_local_bank_transaction_UPDATE","p7_local_bank_wallet_INSERT","p7_local_bank_wallet_UPDATE"):
            editor.execute(f"DROP TRIGGER {name}")
    else:
        for name in ("p7_reward_fn","p7_latch_fn","p7_local_fn","p7_no_mutation","p7_retry_fn"):
            editor.execute(f"DROP FUNCTION {name}() CASCADE")

class Migration(migrations.Migration):
    dependencies = [("economy","0003_authority_creditretry")]
    operations = [migrations.RunPython(install, uninstall)]
