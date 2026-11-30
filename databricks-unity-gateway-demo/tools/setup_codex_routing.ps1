param()
$ErrorActionPreference = 'Stop'
$demoRoot = Split-Path -Parent $PSScriptRoot
$runtimeRoot = Join-Path $demoRoot '.local/codex-routing'
$pythonPath = Join-Path $runtimeRoot 'venv/Scripts/python.exe'
$binPath = Join-Path $runtimeRoot 'bin'
$cliPath = Join-Path $binPath 'databricks.exe'
New-Item -ItemType Directory -Force -Path $runtimeRoot, $binPath | Out-Null
if (-not (Test-Path -LiteralPath $pythonPath)) {
    & uv venv --python 3.12 (Join-Path $runtimeRoot 'venv')
    if ($LASTEXITCODE -ne 0) { throw 'No se pudo crear el entorno Python.' }
}
& uv pip install --python $pythonPath -r (Join-Path $PSScriptRoot 'codex-routing-requirements.txt')
if ($LASTEXITCODE -ne 0) { throw 'No se pudieron instalar las dependencias.' }
if (-not (Test-Path -LiteralPath $cliPath)) {
    $release = Invoke-RestMethod -Uri 'https://api.github.com/repos/databricks/cli/releases/tags/v1.28.0'
    $asset = $release.assets | Where-Object name -EQ 'databricks_cli_1.28.0_windows_amd64.zip'
    if (-not $asset -or $asset.browser_download_url -notlike 'https://github.com/databricks/cli/releases/download/*') {
        throw 'No se ha encontrado el artefacto oficial de Databricks CLI.'
    }
    $zipPath = Join-Path $runtimeRoot $asset.name
    Invoke-WebRequest -Uri $asset.browser_download_url -OutFile $zipPath
    if ($asset.digest -and $asset.digest.StartsWith('sha256:')) {
        $actualHash = (Get-FileHash -LiteralPath $zipPath -Algorithm SHA256).Hash.ToLowerInvariant()
        if ($actualHash -ne $asset.digest.Substring(7).ToLowerInvariant()) { throw 'SHA256 incorrecto.' }
    } else { throw 'La publicación no incluye SHA256: revisar el artefacto antes de instalar.' }
    Expand-Archive -LiteralPath $zipPath -DestinationPath $binPath
}
& $cliPath --version
& (Join-Path $runtimeRoot 'venv/Scripts/omni.exe') --version
Write-Output "Entorno listo en $runtimeRoot. No se han lanzado agentes ni inferencias."
