param([switch]$StopOnly)

$ErrorActionPreference = 'Stop'
$botFolder = (Resolve-Path "$PSScriptRoot\..\..\..\..\ElectricityBot").Path
$venvPython = "$botFolder\.venv\Scripts\python.exe"
$logFile = "$botFolder\bot.log"

function Get-BotProcess {
    $pythonProcesses = @(Get-CimInstance Win32_Process -Filter "Name='python.exe'")
    $launchers = @($pythonProcesses | Where-Object { $_.ExecutablePath -eq $venvPython -and $_.CommandLine -match 'bot\.py' })
    $children = @($pythonProcesses | Where-Object { $launchers.ProcessId -contains $_.ParentProcessId })
    $launchers + $children
}

function Stop-Bot {
    $processes = @(Get-BotProcess)
    foreach ($process in $processes) {
        Stop-Process -Id $process.ProcessId -Force -ErrorAction SilentlyContinue
    }
    Write-Output "Stopped processes: $($processes.Count)"
}

function Start-Bot {
    $hiddenWindow = New-CimInstance -ClassName Win32_ProcessStartup -ClientOnly -Property @{ ShowWindow = [uint16]0 }
    $creation = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{
        CommandLine = "cmd.exe /c `"`"$venvPython`" -X utf8 bot.py > `"$logFile`" 2>&1`""
        CurrentDirectory = $botFolder
        ProcessStartupInformation = $hiddenWindow
    }
    if ($creation.ReturnValue -ne 0) {
        throw "Failed to start the bot, code $($creation.ReturnValue)"
    }
}

function Test-BotPolling {
    $processIds = @(Get-BotProcess).ProcessId
    $connections = @(Get-NetTCPConnection -State Established -RemotePort 443 -ErrorAction SilentlyContinue | Where-Object { $processIds -contains $_.OwningProcess })
    $connections.Count -ge 2
}

Stop-Bot
if ($StopOnly) {
    exit 0
}

& $venvPython -m pip install --quiet --disable-pip-version-check -r "$botFolder\requirements.txt"
if ($LASTEXITCODE -ne 0) {
    throw 'Failed to install libraries'
}

Start-Bot
$deadline = (Get-Date).AddSeconds(25)
do {
    Start-Sleep -Seconds 2
    $isPolling = Test-BotPolling
} until ($isPolling -or (Get-Date) -gt $deadline)

Get-Content $logFile -Encoding UTF8
if ($isPolling) {
    Write-Output 'Bot is running and connected to Telegram'
}
else {
    Write-Output 'Bot did not connect to Telegram'
    exit 1
}
