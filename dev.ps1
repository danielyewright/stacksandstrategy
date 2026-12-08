# Start the local API and web client. PostgreSQL must already be running.
[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$children = @()
$settingNames = @('DATABASE_URL', 'JOURNAL_INVITE', 'COOKIE_SECURE', 'DISCORD_WEBHOOK_URL')
$previousSettings = @{}
foreach ($name in $settingNames) {
    $previousSettings[$name] = [Environment]::GetEnvironmentVariable($name, 'Process')
}

try {
    # Read plain KEY=value settings, never execute the contents of .env.
    $envFile = Join-Path $root '.env'
    if (Test-Path -LiteralPath $envFile) {
        foreach ($line in Get-Content -LiteralPath $envFile) {
            if ($line -match '^\s*(DATABASE_URL|JOURNAL_INVITE|COOKIE_SECURE|DISCORD_WEBHOOK_URL)\s*=\s*(.*?)\s*$') {
                $name = $Matches[1]
                $value = $Matches[2]
                if ($value.Length -ge 2 -and (($value.StartsWith('"') -and $value.EndsWith('"')) -or ($value.StartsWith("'") -and $value.EndsWith("'")))) {
                    $value = $value.Substring(1, $value.Length - 2)
                }
                # Explicit shell settings take precedence over .env.
                if ([string]::IsNullOrEmpty([Environment]::GetEnvironmentVariable($name, 'Process'))) {
                    [Environment]::SetEnvironmentVariable($name, $value, 'Process')
                }
            }
        }
    }
    foreach ($name in @('DATABASE_URL', 'JOURNAL_INVITE')) {
        if ([string]::IsNullOrWhiteSpace([Environment]::GetEnvironmentVariable($name, 'Process'))) {
            throw "Missing $name. Copy .env.example to .env and fill in your local settings."
        }
    }
    if ([string]::IsNullOrEmpty($env:COOKIE_SECURE)) { $env:COOKIE_SECURE = '0' }

    $python = Join-Path $root 'api\.venv\Scripts\python.exe'
    if (-not (Test-Path -LiteralPath $python)) {
        $python = (Get-Command python -ErrorAction Stop).Source
    }
    # A file avoids Windows PowerShell 5.1 stripping quotes from Python -c code.
    # Expected failures are handled in Python and printed to stdout, not stderr.
    & $python (Join-Path $root 'scripts\check_dev.py')
    if ($LASTEXITCODE -ne 0) { throw 'Development preflight failed. See the message above.' }
    $node = (Get-Command node -ErrorAction Stop).Source
    $vite = Join-Path $root 'web\node_modules\vite\bin\vite.js'
    if (-not (Test-Path -LiteralPath $vite)) { throw 'Install web dependencies first: cd web; npm install' }

    # Refuse occupied ports instead of silently launching a second app or moving Vite.
    foreach ($port in @(8000, 5173)) {
        $listener = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Loopback, $port)
        try { $listener.Start() }
        catch { throw "Port $port is unavailable. Stop the existing service before running dev.ps1." }
        finally { $listener.Stop() }
    }

    $children += Start-Process -FilePath $python -ArgumentList @('-m', 'uvicorn', 'main:app', '--reload', '--host', '127.0.0.1', '--port', '8000') -WorkingDirectory (Join-Path $root 'api') -NoNewWindow -PassThru
    $children += Start-Process -FilePath $node -ArgumentList @('node_modules/vite/bin/vite.js', '--host', '127.0.0.1', '--port', '5173', '--strictPort') -WorkingDirectory (Join-Path $root 'web') -NoNewWindow -PassThru
    Write-Host "`nWeb: http://127.0.0.1:5173  API docs: http://127.0.0.1:8000/docs"
    Write-Host 'Press Ctrl+C to stop both services. Native PostgreSQL is managed separately.'
    while ($true) {
        foreach ($child in $children) {
            if ($child.HasExited) { throw "A development service exited (code $($child.ExitCode)). See its output above." }
        }
        Start-Sleep -Milliseconds 250
    }
}
catch {
    Write-Host $_.Exception.Message -ForegroundColor Red
    exit 1
}
finally {
    foreach ($child in $children) {
        if (-not $child.HasExited) {
            # Include Uvicorn's reload worker, but only for processes we started.
            & "$env:SystemRoot\System32\taskkill.exe" /PID $child.Id /T /F 2>$null | Out-Null
        }
        $child.Dispose()
    }
    foreach ($name in $settingNames) {
        [Environment]::SetEnvironmentVariable($name, $previousSettings[$name], 'Process')
    }
}
