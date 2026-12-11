# Mascot Studio - installs the After Effects panel (MascotStudio.jsx)
# Usage:  INSTALL_AE_PANEL.bat                      (auto-detect)
#         INSTALL_AE_PANEL.bat "F:\...\Support Files"   (or drag the AE folder onto the .bat)
param([string]$AEPath = "")

$ErrorActionPreference = "Continue"
$onWin = ($PSVersionTable.PSEdition -ne "Core") -or $IsWindows
$here  = Split-Path -Parent $PSCommandPath          # ...\MascotStudio\AE
$tool  = Split-Path -Parent $here                    # ...\MascotStudio
$jsx   = Join-Path $here "MascotStudio.jsx"

function Clean([string]$p) {
    if (-not $p) { return "" }
    $p = $p.Trim().Trim('"').Trim("'").Trim()
    while ($p.Length -gt 3 -and ($p.EndsWith("\") -or $p.EndsWith("/"))) { $p = $p.Substring(0, $p.Length - 1) }
    return $p
}
function Done([int]$code) {
    Write-Host ""
    if ($Host.Name -eq "ConsoleHost") { Read-Host "Press Enter to close" | Out-Null }
    exit $code
}

$AEPath = Clean $AEPath

# ---------------------------------------------------------------- admin rights
if ($onWin) {
    $id = [Security.Principal.WindowsIdentity]::GetCurrent()
    $isAdmin = (New-Object Security.Principal.WindowsPrincipal($id)).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
    if (-not $isAdmin) {
        $a = "-NoProfile -ExecutionPolicy Bypass -File `"$PSCommandPath`""
        if ($AEPath) { $a += " `"$AEPath`"" }
        try { Start-Process -FilePath "powershell.exe" -Verb RunAs -ArgumentList $a -ErrorAction Stop }
        catch { Write-Host "  Administrator permission was refused - cannot write into the After Effects folder."; Done 1 }
        exit 0
    }
}

Write-Host "Mascot Studio - After Effects panel installer"
Write-Host "  tool folder: $tool"
if (-not (Test-Path -LiteralPath $jsx)) { Write-Host "  ERROR: $jsx is missing. Extract the whole zip again."; Done 1 }

# ---------------------------------------------------------------- find After Effects
# A candidate can be the AE root folder or its "Support Files" folder; we want "Support Files".
function ToSupport([string]$c) {
    $c = Clean $c
    if (-not $c) { return $null }
    if (-not (Test-Path -LiteralPath $c -PathType Container)) { return $null }
    if (Test-Path -LiteralPath (Join-Path $c "AfterFX.exe")) { return (Resolve-Path -LiteralPath $c).ProviderPath }
    $s = Join-Path $c "Support Files"
    if (Test-Path -LiteralPath (Join-Path $s "AfterFX.exe")) { return (Resolve-Path -LiteralPath $s).ProviderPath }
    if ((Split-Path -Leaf $c) -eq "Support Files") { return (Resolve-Path -LiteralPath $c).ProviderPath }
    if (Test-Path -LiteralPath $s -PathType Container) { return (Resolve-Path -LiteralPath $s).ProviderPath }
    return $null
}

$cands = New-Object System.Collections.ArrayList
if ($AEPath) {
    [void]$cands.Add($AEPath)
} else {
    if ($onWin) {
        # 1) registry written by the Adobe installer
        foreach ($k in "HKLM:\SOFTWARE\Adobe\After Effects", "HKLM:\SOFTWARE\WOW6432Node\Adobe\After Effects") {
            Get-ChildItem -Path $k -ErrorAction SilentlyContinue | ForEach-Object {
                $ip = (Get-ItemProperty -Path $_.PSPath -ErrorAction SilentlyContinue).InstallPath
                if ($ip) { [void]$cands.Add($ip) }
            }
        }
        foreach ($k in "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall", "HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall") {
            Get-ChildItem -Path $k -ErrorAction SilentlyContinue | ForEach-Object {
                $p = Get-ItemProperty -Path $_.PSPath -ErrorAction SilentlyContinue
                if ($p.DisplayName -like "*After Effects*" -and $p.InstallLocation) { [void]$cands.Add($p.InstallLocation) }
            }
        }
    }
    # 2) usual folders on every drive (C:, D:, F:, ...)
    $subs = "Program Files\Adobe", "Program Files (x86)\Adobe", "Program Files", "Program Files (x86)", "Adobe", ""
    foreach ($d in (Get-PSDrive -PSProvider FileSystem -ErrorAction SilentlyContinue)) {
        if (-not $d.Root) { continue }
        foreach ($s in $subs) {
            $base = if ($s) { Join-Path $d.Root $s } else { $d.Root }
            Get-ChildItem -LiteralPath $base -Directory -ErrorAction SilentlyContinue |
                Where-Object { $_.Name -like "Adobe After Effects*" } |
                ForEach-Object { [void]$cands.Add($_.FullName) }
        }
    }
}

$targets = New-Object System.Collections.ArrayList
foreach ($c in $cands) {
    $s = ToSupport $c
    if ($s -and -not ($targets | Where-Object { $_ -ieq $s })) { [void]$targets.Add($s) }
}

# 3) nothing found -> ask
while ($targets.Count -eq 0) {
    Write-Host ""
    Write-Host "  After Effects was not found automatically."
    Write-Host "  Paste the After Effects folder (the one that contains AfterFX.exe), e.g."
    Write-Host "     F:\Program Files (x86)\Adobe After Effects 2027\Support Files"
    $in = Read-Host "  Folder (empty = cancel)"
    if (-not (Clean $in)) { Done 1 }
    $s = ToSupport $in
    if ($s) { [void]$targets.Add($s) } else { Write-Host "  That folder does not exist." }
}

# ---------------------------------------------------------------- remove old Mascot panels (1.6.3)
# Old copies (MascotAvatar.jsx, "MascotStudio (1).jsx", copies in the user Scripts folder ...) also run when
# After Effects starts and fight with the new panel. Only files with our names are removed.
function RemoveOld([string]$dir, [bool]$keepMain) {
    if (-not (Test-Path -LiteralPath $dir -PathType Container)) { return }
    Get-ChildItem -LiteralPath $dir -File -ErrorAction SilentlyContinue | Where-Object {
        ($_.Name -like "MascotAvatar*.jsx*") -or ($_.Name -like "MascotStudio*.jsx*") -or ($_.Name -eq "MascotStudio_path.txt")
    } | ForEach-Object {
        if ($keepMain -and ($_.Name -eq "MascotStudio.jsx")) { return }
        try { Remove-Item -LiteralPath $_.FullName -Force -ErrorAction Stop; Write-Host "  removed old file: $($_.FullName)" }
        catch { Write-Host "  (could not remove $($_.FullName))" }
    }
}
if ($onWin -and $env:APPDATA) {
    $ud = Join-Path $env:APPDATA "Adobe\After Effects"
    if (Test-Path -LiteralPath $ud) {
        Get-ChildItem -LiteralPath $ud -Directory -ErrorAction SilentlyContinue | ForEach-Object {
            RemoveOld (Join-Path $_.FullName "Scripts\ScriptUI Panels") $false
            RemoveOld (Join-Path $_.FullName "Scripts") $false
        }
    }
}

# ---------------------------------------------------------------- install
$utf8 = New-Object System.Text.UTF8Encoding($false)
$ok = 0
foreach ($s in $targets) {
    $panels = Join-Path $s "Scripts\ScriptUI Panels"
    try {
        New-Item -ItemType Directory -Force -Path $panels -ErrorAction Stop | Out-Null
        RemoveOld $panels $true
        RemoveOld (Join-Path $s "Scripts") $false
        RemoveOld (Join-Path $s "Scripts\Startup") $false
        Copy-Item -LiteralPath $jsx -Destination (Join-Path $panels "MascotStudio.jsx") -Force -ErrorAction Stop
        [System.IO.File]::WriteAllText((Join-Path $panels "MascotStudio_path.txt"), $tool, $utf8)
        if (-not (Test-Path -LiteralPath (Join-Path $s "AfterFX.exe"))) { Write-Host "  (warning: AfterFX.exe not seen in $s)" }
        $vin = ""; try { $m = Select-String -LiteralPath (Join-Path $panels "MascotStudio.jsx") -Pattern 'var VERSION = "([0-9.]+)"' | Select-Object -First 1; if ($m) { $vin = $m.Matches[0].Groups[1].Value } } catch {}
        Write-Host "  installed into: $panels   (panel version $vin)"
        $ok++
    } catch {
        Write-Host "  FAILED for $panels"
        Write-Host "    $($_.Exception.Message)"
    }
}
if ($ok -eq 0) {
    Write-Host ""
    Write-Host "  Could not install. Copy AE\MascotStudio.jsx by hand into"
    Write-Host "     <After Effects>\Support Files\Scripts\ScriptUI Panels\"
    Write-Host "  and set 'Tool folder' in the panel to: $tool"
    Done 1
}

Write-Host ""
if (Get-Process -Name "AfterFX" -ErrorAction SilentlyContinue) {
    Write-Host ""
    Write-Host "  !! After Effects is open: CLOSE it completely and open it again (the old panel is still loaded)."
}
Write-Host "DONE. In After Effects:"
Write-Host "  1. Edit > Preferences > Scripting & Expressions > 'Allow Scripts to Write Files and Access Network'"
Write-Host "  2. restart After Effects, then  Window > MascotStudio.jsx"
Write-Host "  3. the first line at the top of the panel must say:  Mascot Studio $vin"
Write-Host "  (if 'Tool folder' in the panel is empty or wrong, set it to: $tool)"
Done 0
