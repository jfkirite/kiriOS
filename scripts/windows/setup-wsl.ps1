# One-time setup of the kiriOS build machine on Windows 11 (WSL2 + Arch Linux).
# See docs/BUILD.md. Run in an ADMINISTRATOR PowerShell:
#
#   powershell -ExecutionPolicy Bypass -File scripts\windows\setup-wsl.ps1
#
# Step 1 installs WSL and needs a reboot. Run the script again after the
# reboot and it continues with step 2 (Arch distro "kirios-build") and step 3
# (build tools and the "builder" user).

$ErrorActionPreference = 'Stop'
$Distro = 'kirios-build'
$BuildUser = 'builder'
$Repo = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path

function Test-Admin {
    $id = [Security.Principal.WindowsIdentity]::GetCurrent()
    (New-Object Security.Principal.WindowsPrincipal $id).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}

# --- 0. Hardware virtualization must be on in the PC firmware (BIOS/UEFI) ---
$cpu = Get-CimInstance Win32_Processor | Select-Object -First 1
$hv = (Get-CimInstance Win32_ComputerSystem).HypervisorPresent
if (-not $cpu.VirtualizationFirmwareEnabled -and -not $hv) {
    Write-Host 'Virtualization (Intel VT-x / AMD-V) is OFF in the PC firmware.' -ForegroundColor Red
    Write-Host 'Restart, enter the BIOS/UEFI setup (usually Del or F2), enable'
    Write-Host '"Intel Virtualization Technology" (VT-x) or "SVM Mode", save, then run this again.'
    exit 1
}

# --- 1. WSL itself ---
# Judge by exit code only. Don't redirect stderr: in Windows PowerShell 5.1 with
# ErrorActionPreference=Stop, any stderr line from a native command throws.
$ErrorActionPreference = 'Continue'
wsl.exe --status | Out-Null
$wslReady = ($LASTEXITCODE -eq 0)
$ErrorActionPreference = 'Stop'
if (-not $wslReady) {
    if (-not (Test-Admin)) { Write-Host 'Run this in an Administrator PowerShell.' -ForegroundColor Red; exit 1 }
    Write-Host 'Installing WSL (needs a reboot afterwards)...'
    wsl.exe --install --no-distribution
    Write-Host 'Reboot Windows, then run this script again.' -ForegroundColor Yellow
    exit 0
}
wsl.exe --update
wsl.exe --set-default-version 2

# --- 2. Dedicated Arch Linux distro for building ---
$existing = (wsl.exe -l -q) -replace "`0", '' | ForEach-Object { $_.Trim() } | Where-Object { $_ }
if ($existing -notcontains $Distro) {
    Write-Host "Installing Arch Linux as WSL distro '$Distro'..."
    wsl.exe --install archlinux --name $Distro --no-launch
}

# --- 3. Build tools and build user ---
$repoLinux = "$(wsl.exe -d $Distro -u root -- wslpath -a $Repo.Replace('\', '/'))".Trim()
if (-not $repoLinux.StartsWith('/mnt/')) { throw "Could not map '$Repo' into WSL (got '$repoLinux')." }
Write-Host "Preparing build tools inside '$Distro'..."
wsl.exe -d $Distro -u root -- bash "$repoLinux/scripts/setup-builder.sh" $BuildUser
if ($LASTEXITCODE -ne 0) { throw 'setup-builder.sh failed' }

# Log in as the build user by default. Keep any settings the Arch image already
# has in /etc/wsl.conf (e.g. systemd); only add a [user] section if it's missing.
wsl.exe -d $Distro -u root -- bash -c "grep -q '^\[user\]' /etc/wsl.conf 2>/dev/null || printf '\n[user]\ndefault=$BuildUser\n' >> /etc/wsl.conf"
wsl.exe --terminate $Distro

# No copy of the project is made inside Linux: the scripts run straight from this
# Windows folder (seen in Linux as $repoLinux). Downloads, staging and test-VM
# disks go to the Linux side (~/kirios-work, ~/kirios-vm); finished ISOs come
# back to the "out" folder here.
Write-Host ''
Write-Host 'Build machine ready. To build the stock ISO:' -ForegroundColor Green
Write-Host "  wsl -d $Distro --cd `"$Repo`""
Write-Host '  ./scripts/build-iso.sh --stock'
