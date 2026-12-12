param([ValidateSet('sqlite','postgres')][string]$Motor='postgres', [switch]$Completa, [switch]$Preparar, [switch]$DeployCheck)
$ErrorActionPreference='Stop'
$settings='config.settings'
if ($Motor -eq 'postgres') { $settings='config.settings_postgres' }
$oldGate=$env:DUCKY_REQUIRE_ONBOARDING
Push-Location $PSScriptRoot
try {
    if ($Motor -eq 'postgres') {
        foreach ($name in @('POSTGRES_DB','POSTGRES_USER','POSTGRES_HOST','POSTGRES_PASSWORD')) {
            if ([string]::IsNullOrWhiteSpace([Environment]::GetEnvironmentVariable($name))) { throw "Falta $name" }
        }
    }
    $env:DUCKY_REQUIRE_ONBOARDING='0'
    $folder=Join-Path $PSScriptRoot ('evidence/h1-'+$Motor+'-'+(Get-Date -Format 'yyyyMMdd-HHmmss'))
    New-Item -ItemType Directory -Path $folder -ErrorAction Stop | Out-Null
    function Run-Django {
        param([string]$Log,[string[]]$Arguments,[string]$Config=$settings)
        # Capture native stderr without treating progress messages as terminating errors.
        $previous=$ErrorActionPreference
        try {
            $ErrorActionPreference='Continue'
            & python manage.py @Arguments "--settings=$Config" 2>&1 | ForEach-Object { $_.ToString() } | Tee-Object -FilePath (Join-Path $folder $Log)
            $code=$LASTEXITCODE
        } finally { $ErrorActionPreference=$previous }
        if ($code -ne 0) { throw "Django fallo ($code): $Arguments" }
    }
    if ($Preparar) {
        if ((Read-Host 'Confirma BD de ensayo nueva o copia aprobada: escribe ENSAYO') -cne 'ENSAYO') { throw 'Cancelado' }
        Run-Django migrate.log @('migrate','--noinput')
        Run-Django bootstrap1.log @('bootstrap_production_catalog','--apply')
        Run-Django bootstrap2.log @('bootstrap_production_catalog','--apply')
        Run-Django readiness.log @('check_production_readiness')
        Run-Django assets.log @('audit_duckies_catalog')
    }
    Run-Django check.log @('check')
    Run-Django migrations.log @('makemigrations','--check','--dry-run')
    if ($Completa) { Run-Django regression.log @('test','--noinput','--verbosity','2') }
    else { Run-Django targeted.log @('test','apps.ecomotor.test_p4_v441','apps.ecomotor.test_p4_v442','apps.ecomotor.test_p4_v443','apps.ecomotor.test_p4_v444','apps.ecomotor.test_p4_v445','apps.ecomotor.test_bootstrap_v43','apps.duckies','apps.bank','apps.shop','--noinput','--verbosity','2') }
    if ($DeployCheck) { Run-Django deploy.log @('check','--deploy') 'config.settings_production' }
    Write-Host "Validacion automatica terminada. Evidencias: $folder. No equivale a aceptacion H1."
} finally {
    $env:DUCKY_REQUIRE_ONBOARDING=$oldGate
    Pop-Location
}
