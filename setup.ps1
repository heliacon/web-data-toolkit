<#
Installer for the Web Data Toolkit on Windows.
This script finds a Python 3.10 or later that is already on the system. Then
toolkit/install.py makes a local environment in the .venv folder, installs the
packages there and tries the sample data.
It works in this folder and it asks no questions. You can run it again: it
repairs what is damaged and keeps the rest.
It works in Windows PowerShell 5.1 and in PowerShell 7.

How to use this script:
  .\setup.ps1                   Use a Python that is on the system.
  .\setup.ps1 -Python PATH      Use this Python.
  .\setup.ps1 -SystemPackages   If Python is missing, install it with winget or
                                Chocolatey. Only this option lets the script
                                change the system.
  -Yes has no effect. The script asks no questions.

If Windows does not let you run scripts, use this command. It changes the rule
for this one run only:
  powershell -ExecutionPolicy Bypass -File .\setup.ps1
#>
[CmdletBinding()]
param([string]$Python, [switch]$SystemPackages, [switch]$Yes)

# A program that writes to stderr is not an error. The script examines the exit
# status after each program.
$ErrorActionPreference = "Continue"
$PSNativeCommandUseErrorActionPreference = $false
$RepoRoot = Split-Path -Parent $MyInvocation.MyCommand.Path

# The script runs this in each Python. Status 0: Python 3.10 or later that can
# make an environment. Status 3: it is new enough, but venv or ensurepip is
# missing. All others: this Python is not usable. It has no double quotes and no
# "<", because PowerShell 5.1 and .bat files change them.
$Probe = "import sys, importlib.util as u; sys.exit(1 if (3, 10).__gt__(sys.version_info[:2]) else 0 if u.find_spec('ensurepip') and u.find_spec('venv') else 3)"

function Stop-Setup([string]$Code, [string]$What, [string]$Repair) {
  Write-Host "`nERROR ${Code}: $What`nRepair: $Repair"
  exit 1
}

# The function gives the $Probe status of one Python.
function Get-ProbeStatus([string]$Exe, [string[]]$Prefix) {
  try {
    & $Exe @Prefix "-I" "-c" $Probe 2>&1 | Out-Null
    return $LASTEXITCODE
  }
  catch { return 1 }
}

# The function gives the first Python that can make an environment: the py
# launcher, then python3 and python on PATH, then the one in .venv. If there is
# none, it gives the first one that is new enough, or null.
function Find-Python {
  $candidates = @()
  if (Get-Command py -CommandType Application -ErrorAction SilentlyContinue) {
    foreach ($version in "-3", "-3.15", "-3.14", "-3.13", "-3.12", "-3.11", "-3.10") {
      $candidates += @{ Exe = "py"; Prefix = @($version) }
    }
  }
  foreach ($name in "python3", "python", (Join-Path $RepoRoot ".venv\Scripts\python.exe")) {
    if (Get-Command $name -CommandType Application -ErrorAction SilentlyContinue) {
      $candidates += @{ Exe = $name; Prefix = @() }
    }
  }
  $second = $null
  foreach ($candidate in $candidates) {
    $status = Get-ProbeStatus $candidate.Exe $candidate.Prefix
    if ($status -eq 0) { return $candidate }
    if ($status -eq 3 -and -not $second) { $second = $candidate }
  }
  return $second
}

function Install-Python {
  if (Get-Command winget -ErrorAction SilentlyContinue) {
    Write-Host "`n==> Install Python with winget."
    winget install -e --id Python.Python.3.12 --accept-source-agreements --accept-package-agreements | Out-Host
  }
  elseif (Get-Command choco -ErrorAction SilentlyContinue) {
    Write-Host "`n==> Install Python with Chocolatey."
    choco install -y python | Out-Host
  }
  else {
    Stop-Setup "WDT103" "winget and Chocolatey are not on this system." "Install Python from https://www.python.org/downloads/ and run .\setup.ps1 again."
  }
  if ($LASTEXITCODE -ne 0) {
    Stop-Setup "WDT103" "the package manager did not install Python." "Read the message above, then run .\setup.ps1 again."
  }
  # A new install is not on PATH in this session.
  $env:Path = (@($env:Path) + ("Machine", "User" | ForEach-Object { [Environment]::GetEnvironmentVariable("Path", $_) })) -join ";"
}

# --- main ---
# The launcher can download a Python when there is none. Only -SystemPackages
# lets this script do that. Both settings are put back at the end.
$before = $env:PYTHON_MANAGER_AUTOMATIC_INSTALL, $env:PYLAUNCHER_ALLOW_INSTALL
$env:PYTHON_MANAGER_AUTOMATIC_INSTALL = "false"
$env:PYLAUNCHER_ALLOW_INSTALL = $null
if ($Python -and (Test-Path -LiteralPath $Python -PathType Leaf)) { $Python = (Resolve-Path -LiteralPath $Python).ProviderPath }
Push-Location -LiteralPath $RepoRoot
try {
  $more = @()
  if ($Python) {
    $found = @{ Exe = $Python; Prefix = @() }
    if ((Get-ProbeStatus $found.Exe $found.Prefix) -notin 0, 3) {
      Stop-Setup "WDT101" "$Python is not a Python 3.10 or later that starts." "Name another one with -Python, or leave the option out."
    }
    $more = @("--this-python")
  }
  else {
    $found = Find-Python
    if (-not $found -and $SystemPackages) {
      Install-Python
      $found = Find-Python
    }
    if (-not $found) {
      Stop-Setup "WDT101" "no Python 3.10 or later is on this system." @"
Install Python from https://www.python.org/downloads/ and run .\setup.ps1 again.
If you have one in another folder: .\setup.ps1 -Python C:\path\to\python.exe
To let this script install one with winget or Chocolatey: .\setup.ps1 -SystemPackages
"@
    }
  }
  $prefix = $found.Prefix
  & $found.Exe @prefix "-m" "toolkit.install" @more
  exit $LASTEXITCODE
}
finally {
  Pop-Location
  $env:PYTHON_MANAGER_AUTOMATIC_INSTALL, $env:PYLAUNCHER_ALLOW_INSTALL = $before
}
