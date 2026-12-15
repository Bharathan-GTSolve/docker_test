param([switch]$KeepRunning)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
function Invoke-Docker {
    & docker @args
    if ($LASTEXITCODE -ne 0) { throw "Docker command failed (exit $LASTEXITCODE)." }
}
$container = 'calculator-runtime-test-' + [Guid]::NewGuid().ToString('N').Substring(0,8)
$image = 'calculator:render'
$started = $false
$passed = $false
$previousPassword = $env:GUI_PASSWORD
try {
    Invoke-Docker build -t $image .
    Invoke-Docker run --rm $image python remote/smoke_test.py
    # Fresh local-only secret; never written to a file or committed.
    $env:GUI_PASSWORD = [Guid]::NewGuid().ToString('N') + [Guid]::NewGuid().ToString('N')
    Invoke-Docker run -d --name $container --memory=512m --memory-swap=512m --cpus=0.1 -p 127.0.0.1:10000:10000 -e GUI_PASSWORD -e GUI_ALLOW_INSECURE_HTTP=1 $image
    $started = $true
    $healthy = $false
    for ($i=0; $i -lt 150; $i++) {
        try {
            $r = Invoke-RestMethod -Uri 'http://127.0.0.1:10000/health' -TimeoutSec 2
            if ($r.status -eq 'ok') { $healthy=$true; break }
        } catch { }
        if ((& docker inspect -f '{{.State.Running}}' $container) -ne 'true') { throw 'Container exited before readiness.' }
        Start-Sleep -Seconds 2
    }
    if (!$healthy) { throw 'Health check timed out after startup polling. See container logs.' }
    Invoke-Docker exec $container python remote/integration_test.py
    Invoke-Docker stats --no-stream $container
    if ((& docker inspect -f '{{.State.Running}}' $container) -ne 'true') { throw 'Container is no longer running.' }
    if ((& docker inspect -f '{{.State.OOMKilled}}' $container) -ne 'false') { throw 'Container was OOM killed.' }
    $passed = $true
    Write-Host 'PASS: Full container smoke and remote-display integration tests.' -ForegroundColor Green
    if ($KeepRunning) {
        Write-Host "Open: http://127.0.0.1:10000"
        Write-Host "Username: calculator"
        Write-Host "Local test password: $env:GUI_PASSWORD"
        Write-Host "When done: docker rm -f $container"
    }
} finally {
    if ($started) {
        & docker logs $container
        if (!$KeepRunning -or !$passed) { & docker rm -f $container | Out-Null }
    }
    $env:GUI_PASSWORD = $previousPassword
}
