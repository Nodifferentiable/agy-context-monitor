# agy-context-monitor one-command installer for Windows PowerShell
# Local usage:
#   .\install.ps1
#   .\install.ps1 --target-dir D:\path\to\context-monitor
#   .\install.ps1 --project C:\path\to\repo
#   .\install.ps1 doctor
#   .\install.ps1 uninstall
# Remote usage:
#   irm https://raw.githubusercontent.com/antigravity-plugins/agy-context-monitor/main/install.ps1 | iex

$__agyCmScriptPath = ""
if ($null -ne $MyInvocation.MyCommand -and $null -ne $MyInvocation.MyCommand.PSObject.Properties["Path"]) {
  $__agyCmScriptPath = [string]$MyInvocation.MyCommand.Path
}
$__agyCmScriptRoot = if ($null -ne $PSScriptRoot) { [string]$PSScriptRoot } else { "" }
$__agyCmIsFile = -not [string]::IsNullOrEmpty($__agyCmScriptPath)
$__agyCmAcceptArgs = $__agyCmIsFile -or ($MyInvocation.InvocationName -eq "&")
$__agyCmArgList = New-Object 'System.Collections.Generic.List[string]'
if ($__agyCmAcceptArgs -and $null -ne $args) {
  foreach ($__agyCmItem in $args) {
    if ($null -ne $__agyCmItem) {
      $__agyCmArgList.Add([string]$__agyCmItem)
    }
  }
}
[string[]]$__agyCmRawArgs = $__agyCmArgList.ToArray()
$__agyCmState = @{ ExitCode = 0 }

& {
  param(
    [string[]]$InputArgs = @(),
    [string]$ScriptRoot = "",
    [bool]$IsFile = $false,
    [hashtable]$State
  )

  $ErrorActionPreference = "Stop"
  $defaultRepo = "https://github.com/antigravity-plugins/agy-context-monitor.git"

  function Test-Node20 {
    if (-not (Get-Command node -ErrorAction SilentlyContinue)) {
      return $false
    }
    $prevEap = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
      $nodeMajorRaw = (& node -p "process.versions.node.split('.')[0]" 2>$null | Out-String).Trim()
      $nodeExit = $LASTEXITCODE
    } finally {
      $ErrorActionPreference = $prevEap
    }
    $major = 0
    return ($nodeExit -eq 0 -and [int]::TryParse($nodeMajorRaw, [ref]$major) -and $major -ge 20)
  }

  function Find-RealPython {
    $candidates = New-Object 'System.Collections.Generic.List[string]'
    foreach ($cmdName in @("python3", "python")) {
      $cmd = Get-Command $cmdName -ErrorAction SilentlyContinue
      if ($cmd -and $cmd.Source -and ($cmd.Source -notlike "*WindowsApps*")) {
        $candidates.Add($cmd.Source)
      }
    }
    $prevEap = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
      if (Get-Command py -ErrorAction SilentlyContinue) {
        $py3 = (& py -3 -c "import sys; print(sys.executable)" 2>$null | Out-String).Trim()
        if ($LASTEXITCODE -eq 0 -and $py3 -and ($py3 -notlike "*WindowsApps*")) {
          $candidates.Add($py3)
        }
      }
    } finally {
      $ErrorActionPreference = $prevEap
    }
    $globs = @(
      "$env:LOCALAPPDATA\Programs\Python\Python3*\python.exe",
      "$env:ProgramFiles\Python3*\python.exe",
      "$env:USERPROFILE\miniconda3\python.exe",
      "$env:USERPROFILE\anaconda3\python.exe",
      "C:\Python3*\python.exe"
    )
    foreach ($g in $globs) {
      if ([string]::IsNullOrWhiteSpace($g)) { continue }
      Get-Item $g -ErrorAction SilentlyContinue | ForEach-Object { $candidates.Add($_.FullName) }
    }

    $fallback = $null
    foreach ($c in ($candidates | Select-Object -Unique)) {
      if (-not (Test-Path -LiteralPath $c -PathType Leaf)) { continue }
      if ($c -like "*WindowsApps*") { continue }
      $ErrorActionPreference = "Continue"
      try {
        $probe = (& $c -c "import sys; print(1 if sys.version_info >= (3, 10) else 0)" 2>$null | Out-String).Trim()
        if ($LASTEXITCODE -ne 0 -or $probe -ne "1") { continue }
        $null = (& $c -c "import tkinter" 2>$null)
        if ($LASTEXITCODE -eq 0) {
          return $c
        }
        if (-not $fallback) {
          $fallback = $c
        }
      } finally {
        $ErrorActionPreference = "Stop"
      }
    }
    return $fallback
  }

  $hasNode20 = Test-Node20

  $subcommands = @("install", "update", "uninstall", "doctor", "help", "-h", "--help")
  $hasSubcmd = ($InputArgs.Length -gt 0) -and ($subcommands -contains $InputArgs[0])

  $forwardList = New-Object 'System.Collections.Generic.List[string]'
  if (-not $hasSubcmd) {
    $forwardList.Add("install")
  }
  foreach ($a in $InputArgs) {
    $forwardList.Add([string]$a)
  }
  [string[]]$forwardArgs = $forwardList.ToArray()

  function Invoke-PluginInstaller {
    param(
      [string]$RepoRoot,
      [string[]]$ForwardArgs,
      [bool]$UseNode,
      [hashtable]$RunState
    )
    $savedEap = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
      if ($UseNode) {
        $nodeInstaller = Join-Path (Join-Path $RepoRoot "scripts") "install.mjs"
        if (Test-Path -LiteralPath $nodeInstaller -PathType Leaf) {
          $argList = New-Object 'System.Collections.Generic.List[string]'
          $argList.Add($nodeInstaller)
          foreach ($fa in $ForwardArgs) { $argList.Add([string]$fa) }
          [string[]]$nodeArgs = $argList.ToArray()
          & node @nodeArgs
          $RunState.ExitCode = $LASTEXITCODE
          return
        }
      }

      $pyExe = Find-RealPython
      if ([string]::IsNullOrWhiteSpace($pyExe)) {
        Write-Error "Python >= 3.10 is required (excluding WindowsApps stubs). Install Python from https://www.python.org/downloads/ (enable PATH and tcl/tk)." -ErrorAction Continue
        $RunState.ExitCode = 1
        return
      }
      $setupPy = Join-Path $RepoRoot "setup_local.py"
      $pyArgList = New-Object 'System.Collections.Generic.List[string]'
      $pyArgList.Add("-X")
      $pyArgList.Add("utf8")
      $pyArgList.Add("-u")
      $pyArgList.Add($setupPy)
      foreach ($fa in $ForwardArgs) { $pyArgList.Add([string]$fa) }
      [string[]]$pyArgs = $pyArgList.ToArray()
      & $pyExe @pyArgs
      $RunState.ExitCode = $LASTEXITCODE
    } finally {
      $ErrorActionPreference = $savedEap
    }
  }

  function Test-LocalContextMonitorRepo {
    param([string]$Candidate)
    if ([string]::IsNullOrWhiteSpace($Candidate)) { return $false }
    $manifestPath = Join-Path $Candidate "plugin.json"
    $setupPath = Join-Path $Candidate "setup_local.py"
    if (-not (Test-Path -LiteralPath $manifestPath -PathType Leaf) -or -not (Test-Path -LiteralPath $setupPath -PathType Leaf)) {
      return $false
    }
    try {
      $rawManifest = Get-Content -LiteralPath $manifestPath -Raw -Encoding UTF8 -ErrorAction Stop
      if ([string]::IsNullOrWhiteSpace($rawManifest)) { return $false }
      $trimmedManifest = $rawManifest.TrimStart([char]0xFEFF).TrimStart()
      if (-not $trimmedManifest.StartsWith("{")) { return $false }
      $manifest = ConvertFrom-Json -InputObject $trimmedManifest -ErrorAction Stop
      if (-not ($manifest -is [pscustomobject])) { return $false }
      foreach ($prop in $manifest.PSObject.Properties) {
        if (($prop.Name -ceq "name") -and ($prop.Value -is [string]) -and ($prop.Value -ceq "context-monitor")) {
          return $true
        }
      }
      return $false
    } catch {
      return $false
    }
  }

  if ($IsFile -and -not [string]::IsNullOrWhiteSpace($ScriptRoot) -and (Test-LocalContextMonitorRepo -Candidate $ScriptRoot)) {
    Invoke-PluginInstaller -RepoRoot $ScriptRoot -ForwardArgs $forwardArgs -UseNode $hasNode20 -RunState $State
    return
  }

  $isWin = ($PSVersionTable.PSVersion.Major -lt 6) -or $IsWindows
  $userHome = if ($isWin) {
    if (-not [string]::IsNullOrWhiteSpace($env:USERPROFILE)) {
      $env:USERPROFILE
    } elseif ((-not [string]::IsNullOrWhiteSpace($env:HOMEDRIVE)) -and (-not [string]::IsNullOrWhiteSpace($env:HOMEPATH))) {
      ($env:HOMEDRIVE + $env:HOMEPATH).Trim()
    } elseif (-not [string]::IsNullOrWhiteSpace($env:HOME)) {
      $env:HOME
    } else {
      [Environment]::GetFolderPath('UserProfile')
    }
  } else {
    if (-not [string]::IsNullOrWhiteSpace($env:HOME)) {
      $env:HOME
    } elseif (-not [string]::IsNullOrWhiteSpace($HOME)) {
      $HOME
    } elseif (-not [string]::IsNullOrWhiteSpace($env:USERPROFILE)) {
      $env:USERPROFILE
    } else {
      [Environment]::GetFolderPath('UserProfile')
    }
  }

  if ($hasSubcmd -and ($InputArgs[0] -ne "install") -and (-not [string]::IsNullOrWhiteSpace($userHome))) {
    $pluginsDir = Join-Path $userHome (Join-Path ".gemini" (Join-Path "config" "plugins"))
    foreach ($folderName in @("context-monitor", "agy-context-monitor")) {
      $installedDir = Join-Path $pluginsDir $folderName
      if (Test-LocalContextMonitorRepo -Candidate $installedDir) {
        Invoke-PluginInstaller -RepoRoot $installedDir -ForwardArgs $forwardArgs -UseNode $hasNode20 -RunState $State
        return
      }
    }
  }

  $repoUrl = if (-not [string]::IsNullOrWhiteSpace($env:AGY_CONTEXT_MONITOR_REPO)) { $env:AGY_CONTEXT_MONITOR_REPO.Trim() } else { $defaultRepo }
  if ($repoUrl.StartsWith("-")) {
    Write-Error "Invalid AGY_CONTEXT_MONITOR_REPO value: repository URL must not start with '-'." -ErrorAction Continue
    $State.ExitCode = 1
    return
  }

  if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
    Write-Error "git is required for remote installation." -ErrorAction Continue
    $State.ExitCode = 1
    return
  }

  $tmpClone = Join-Path ([System.IO.Path]::GetTempPath()) ("agy-context-monitor-install-" + [System.Guid]::NewGuid().ToString("N"))
  try {
    Write-Host "Cloning agy-context-monitor from $repoUrl..."
    $savedEap = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
      & git clone --depth 1 -- $repoUrl $tmpClone
      $gitExit = $LASTEXITCODE
    } finally {
      $ErrorActionPreference = $savedEap
    }
    if ($gitExit -ne 0) {
      Write-Error "git clone failed with exit code $gitExit." -ErrorAction Continue
      $State.ExitCode = $gitExit
      return
    }

    Invoke-PluginInstaller -RepoRoot $tmpClone -ForwardArgs $forwardArgs -UseNode $hasNode20 -RunState $State
  } finally {
    if (Test-Path -LiteralPath $tmpClone) {
      Remove-Item -LiteralPath $tmpClone -Recurse -Force -ErrorAction SilentlyContinue
    }
  }
} -InputArgs $__agyCmRawArgs -ScriptRoot $__agyCmScriptRoot -IsFile $__agyCmIsFile -State $__agyCmState

$__agyCmFinalExit = $__agyCmState.ExitCode
$__agyCmWasFile = $__agyCmIsFile
Remove-Variable -Name __agyCmScriptPath, __agyCmScriptRoot, __agyCmIsFile, __agyCmAcceptArgs, __agyCmArgList, __agyCmItem, __agyCmRawArgs, __agyCmState -ErrorAction SilentlyContinue
if ($__agyCmWasFile) {
  Remove-Variable -Name __agyCmWasFile -ErrorAction SilentlyContinue
  exit $__agyCmFinalExit
}
Remove-Variable -Name __agyCmFinalExit, __agyCmWasFile -ErrorAction SilentlyContinue
