param([ValidateSet('sqlite','postgres')][string]$Motor='postgres', [switch]$Completa)
$ErrorActionPreference='Stop'
$settings='config.settings'
if ($Motor -eq 'postgres') { $settings='config.settings_postgres' }
function Run-Django { & python manage.py @args "--settings=$settings"; if ($LASTEXITCODE -ne 0) { throw "Django fallo: $args" } }
Run-Django migrate --noinput
Run-Django bootstrap_production_catalog --apply
Run-Django bootstrap_production_catalog --check
Run-Django check_production_readiness
Run-Django check
Run-Django makemigrations --check --dry-run
$env:DUCKY_REQUIRE_ONBOARDING='0'
Run-Django test apps.ecomotor.test_p4_v441 apps.ecomotor.test_p4_v442 apps.ecomotor.test_p4_v443 apps.ecomotor.test_p4_v444 apps.ecomotor.test_p4_v445 apps.ecomotor.test_bootstrap_v43 apps.duckies apps.bank apps.shop --noinput --verbosity 2
if ($Completa) { Run-Django test --noinput --verbosity 2 }
