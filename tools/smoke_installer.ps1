# Run on a disposable Windows machine or hosted CI runner.
param([Parameter(Mandatory = $true)][string]$Installer)

$ErrorActionPreference = 'Stop'
$Installer = (Resolve-Path -LiteralPath $Installer).Path
$uninstallKeys = @(
  'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\SmartAutoPhaseEQ.Desktop_is1',
  'HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall\SmartAutoPhaseEQ.Desktop_is1',
  'HKLM:\Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\SmartAutoPhaseEQ.Desktop_is1'
)
if ($uninstallKeys | Where-Object { Test-Path -LiteralPath $_ }) {
  throw 'Smart AutoPhase EQ is already installed. Use a disposable test machine.'
}
$target = Join-Path ([System.IO.Path]::GetTempPath()) ('SmartEQSmoke-' + [guid]::NewGuid().ToString('N'))
$env:QT_QPA_PLATFORM = 'offscreen'

function Invoke-SmokeProcess([string]$File, [string[]]$Flags, [int]$TimeoutMs) {
  $process = Start-Process -FilePath $File -ArgumentList $Flags -WindowStyle Hidden -PassThru
  try {
    if (!$process.WaitForExit($TimeoutMs)) {
      $process.Kill()
      throw "Process timed out: $File"
    }
    if ($process.ExitCode -ne 0) {
      throw "Process returned $($process.ExitCode): $File"
    }
  } finally {
    $process.Dispose()
  }
}

$silent = @('/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART')
$program = Join-Path $target 'SmartAutoPhaseEQ.exe'
try {
  Invoke-SmokeProcess $Installer ($silent + '/SP-' + '/NOICONS' + ('/DIR="' + $target + '"')) 120000
  foreach ($name in @('SmartAutoPhaseEQ.exe', 'LICENSE', 'THIRD_PARTY_NOTICES', 'runtime-versions.json')) {
    if (!(Test-Path -LiteralPath (Join-Path $target $name))) {
      throw "Installed file is missing: $name"
    }
  }
  Invoke-SmokeProcess $program @('--smoke-test') 60000
} finally {
  $uninstaller = Get-ChildItem -LiteralPath $target -Filter 'unins*.exe' -File -ErrorAction SilentlyContinue | Select-Object -First 1
  if ($uninstaller) {
    Invoke-SmokeProcess $uninstaller.FullName $silent 120000
  }
}
if (Test-Path -LiteralPath $program) { throw 'Application executable remained after uninstall' }
