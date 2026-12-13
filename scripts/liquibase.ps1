param(
  [ValidateSet("update", "status", "validate", "history", "rollback-count")]
  [string]$Command = "update",
  [int]$Count = 1,
  [string]$DefaultsFile = "liquibase/liquibase.properties"
)

$ErrorActionPreference = "Stop"

if (-not (Test-Path $DefaultsFile)) {
  throw "Missing $DefaultsFile. Copy liquibase/liquibase.properties.example to $DefaultsFile."
}

# Ensure custom liquibaseSchemaName exists before Liquibase initializes DATABASECHANGELOGLOCK.
$py = Join-Path (Get-Location).Path ".venv\Scripts\python.exe"
if (Test-Path $py) {
  @"
import re, sys
from pathlib import Path
from urllib.parse import quote_plus
import psycopg

props = {}
for line in Path(sys.argv[1]).read_text(encoding='utf-8').splitlines():
    line = line.strip()
    if not line or line.startswith('#') or (':' not in line and '=' not in line):
        continue
    sep = ':' if ':' in line and (line.find('=') == -1 or line.find(':') < line.find('=')) else '='
    k, v = line.split(sep, 1)
    props[k.strip()] = v.strip()

schema = props.get('liquibaseSchemaName', '').strip()
jdbc_url = props.get('url', '')
if schema and schema != 'public' and jdbc_url.startswith('jdbc:postgresql://'):
    if not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', schema):
        raise ValueError(f'Invalid liquibaseSchemaName: {schema!r}')
    host_db = jdbc_url.removeprefix('jdbc:postgresql://').split('?', 1)[0]
    user = quote_plus(props.get('username', 'postgres'))
    pwd = quote_plus(props.get('password', ''))
    with psycopg.connect(f'postgresql://{user}:{pwd}@{host_db}', autocommit=True) as conn:
        conn.execute(f'CREATE SCHEMA IF NOT EXISTS "{schema}"')
"@ | & $py - $DefaultsFile
}

$argsList = @("--defaults-file=$DefaultsFile", $Command)
if ($Command -eq "rollback-count") {
  $argsList += "$Count"
}

$lb = Get-Command liquibase -ErrorAction SilentlyContinue
if ($lb) {
  & $lb.Source @argsList
  exit $LASTEXITCODE
}

$localLb = Join-Path $env:LOCALAPPDATA "Programs\liquibase\liquibase.bat"
if (Test-Path $localLb) {
  & $localLb @argsList
  exit $LASTEXITCODE
}

$docker = Get-Command docker -ErrorAction SilentlyContinue
if ($docker) {
  $pwdPath = (Get-Location).Path
  docker run --rm --network host -v "${pwdPath}:/liquibase/workspace" -w /liquibase/workspace liquibase/liquibase:4.29-alpine @argsList
  exit $LASTEXITCODE
}

throw "Neither 'liquibase' CLI nor 'docker' was found. Install Liquibase CLI (e.g. 'winget install Liquibase.Liquibase') and re-run."
