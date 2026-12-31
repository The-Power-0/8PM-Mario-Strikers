param([string]$InstallFolder)
$ErrorActionPreference = 'Stop'
try {
    if (-not $InstallFolder) {
        Add-Type -AssemblyName System.Windows.Forms
        $dialog = New-Object System.Windows.Forms.FolderBrowserDialog
        $dialog.Description = 'Choose the existing 8PM Mario Strikers 0.9.3 installation'
        if ($dialog.ShowDialog() -ne 'OK') { return }
        $InstallFolder = $dialog.SelectedPath
    }
    $root = (Resolve-Path -LiteralPath $InstallFolder).Path
    $plan = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'update.json') -Raw | ConvertFrom-Json
    if ($plan.from -ne '0.9.3' -or $plan.to -ne '0.9.4') { throw 'Wrong updater version.' }
    $current = Get-Content -LiteralPath (Join-Path $root 'release-manifest.json') -Raw | ConvertFrom-Json
    if ($current.version -ne '0.9.3') { throw 'This update requires an unmodified 0.9.3 package.' }
    if (Get-Process -Name 'StrikersRecomp','strikers_native','StrikersSetup' -ErrorAction SilentlyContinue) { throw 'Close Strikers and its setup before updating.' }
    $entries = @($plan.files.PSObject.Properties | Where-Object Name -ne 'release-manifest.json') + @($plan.files.PSObject.Properties['release-manifest.json'])
    foreach ($entry in $entries) {
        $name = $entry.Name
        if ($name -match '(^|/)(\.\.?)(/|$)|[:\\]|^/|^(build|cache|userdata|toolchain)/|^strikers\.ini$|\.dll$') { throw "Unsafe update path: $name" }
        $src = Join-Path (Join-Path $PSScriptRoot 'payload') $name
        $dst = Join-Path $root $name
        if ((Get-FileHash -LiteralPath $src -Algorithm SHA256).Hash.ToLowerInvariant() -ne $entry.Value.new) { throw "Payload mismatch: $name" }
        if ($entry.Value.old) {
            if ((Get-FileHash -LiteralPath $dst -Algorithm SHA256).Hash.ToLowerInvariant() -ne $entry.Value.old) { throw "Installed file differs from 0.9.3: $name" }
        } elseif (Test-Path -LiteralPath $dst) { throw "Unexpected existing file: $name" }
    }
    $backup = Join-Path $root ('8PM-update-backup-' + [guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Path $backup | Out-Null
    $applied = @()
    try {
        foreach ($entry in $entries) {
            $name = $entry.Name
            $src = Join-Path (Join-Path $PSScriptRoot 'payload') $name
            $dst = Join-Path $root $name
            if ($entry.Value.old) {
                $save = Join-Path $backup $name
                New-Item -ItemType Directory -Force -Path (Split-Path $save) | Out-Null
                Copy-Item -LiteralPath $dst -Destination $save
            }
            $applied += $entry
            New-Item -ItemType Directory -Force -Path (Split-Path $dst) | Out-Null
            Copy-Item -LiteralPath $src -Destination $dst -Force
            if ((Get-FileHash -LiteralPath $dst -Algorithm SHA256).Hash.ToLowerInvariant() -ne $entry.Value.new) { throw "Write verification failed: $name" }
        }
    } catch {
        foreach ($entry in $applied) {
            $dst=Join-Path $root $entry.Name
            if ($entry.Value.old) { Copy-Item -LiteralPath (Join-Path $backup $entry.Name) -Destination $dst -Force }
            elseif (Test-Path -LiteralPath $dst) { Remove-Item -LiteralPath $dst -Force }
        }
        throw
    }
    Write-Host "Updated to 0.9.4 without recompiling. Backup: $backup"
    if (-not $PSBoundParameters.ContainsKey('InstallFolder')) { Read-Host 'Press Enter to close' | Out-Null }
} catch {
    Write-Error $_ -ErrorAction Continue
    if (-not $PSBoundParameters.ContainsKey('InstallFolder')) { Read-Host 'Press Enter to close' | Out-Null }
    exit 1
}
