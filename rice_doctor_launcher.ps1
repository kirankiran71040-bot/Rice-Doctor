param(
    [ValidateSet("Start", "Stop")]
    [string]$Action = "Start"
)

$ErrorActionPreference = "Stop"

# ============================================================
# RICE DOCTOR - CONFIGURATION
# ============================================================

$Project = [System.IO.Path]::GetFullPath($PSScriptRoot)

$Python = Join-Path $Project ".venv\Scripts\python.exe"

$Frontend = Join-Path $Project "frontend"

$LogDir = Join-Path $Project "logs\launcher"

$StateDir = Join-Path $env:LOCALAPPDATA "RiceDoctor"

$StateFile = Join-Path $StateDir "servers.json"

$SecretFile = Join-Path $StateDir "app_secret.xml"

$AccessFile = Join-Path $StateDir "access_token.xml"

$VerifyFile = Join-Path $StateDir "verify_token.xml"

$Cloudflare = "C:\Program Files (x86)\cloudflared\cloudflared.exe"

$script:Servers = @()

Set-Location -LiteralPath $Project

New-Item -ItemType Directory -Path $LogDir -Force | Out-Null
New-Item -ItemType Directory -Path $StateDir -Force | Out-Null


# ============================================================
# DISPLAY
# ============================================================

function Show-Banner {

    Clear-Host

    Write-Host ""
    Write-Host "====================================================" -ForegroundColor Green
    Write-Host "                   RICE DOCTOR                      " -ForegroundColor Green
    Write-Host "        AI-Powered Rice Disease Detection           " -ForegroundColor White
    Write-Host "             Farmer Assistance System               " -ForegroundColor White
    Write-Host "====================================================" -ForegroundColor Green
    Write-Host ""
}


# ============================================================
# SAVE SERVER RECORDS
# ============================================================

function Save-ServerState {

    $TemporaryFile = "$StateFile.tmp"

    $State = [PSCustomObject]@{
        Version = 2
        Project = $Project
        Servers = @($script:Servers)
    }

    $Json = ConvertTo-Json -InputObject $State -Depth 10

    Set-Content `
        -LiteralPath $TemporaryFile `
        -Value $Json `
        -Encoding UTF8

    Move-Item `
        -LiteralPath $TemporaryFile `
        -Destination $StateFile `
        -Force
}


# ============================================================
# READ OLD AND NEW SERVER RECORD FORMATS
# ============================================================

function Expand-ServerRecord {

    param($Item)

    if ($null -eq $Item) {
        return
    }

    if ($Item -is [System.Array]) {

        foreach ($Entry in $Item) {
            Expand-ServerRecord $Entry
        }

        return
    }

    if ($null -ne $Item.PSObject.Properties["Servers"]) {

        foreach ($Entry in $Item.Servers) {
            Expand-ServerRecord $Entry
        }

        return
    }

    if ($null -ne $Item.PSObject.Properties["value"]) {

        foreach ($Entry in $Item.value) {
            Expand-ServerRecord $Entry
        }

        return
    }

    if (
        $null -ne $Item.ProcessId -and
        $null -ne $Item.Started -and
        $null -ne $Item.ProjectPath
    ) {

        $script:Servers += [PSCustomObject]@{
            Name = [string]$Item.Name
            ProcessId = [int]$Item.ProcessId
            Started = [string]$Item.Started
            ProjectPath = [string]$Item.ProjectPath
            Port = [int]$Item.Port
        }

        return
    }

    throw "Unrecognized server record. Existing records preserved."
}


function Read-ServerState {

    $script:Servers = @()

    if (-not (Test-Path -LiteralPath $StateFile)) {
        return
    }

    $Content = Get-Content `
        -LiteralPath $StateFile `
        -Raw

    if ([string]::IsNullOrWhiteSpace($Content)) {
        return
    }

    $Data = ConvertFrom-Json -InputObject $Content

    foreach ($Item in $Data) {
        Expand-ServerRecord $Item
    }
}


# ============================================================
# PROCESS MANAGEMENT
# ============================================================

function Register-Server {

    param(
        $Process,
        [string]$Name,
        [int]$Port = 0
    )

    $Process.Refresh()

    if ($Process.HasExited) {
        throw "$Name stopped unexpectedly."
    }

    $Existing = @(
        $script:Servers | Where-Object {
            $_.ProcessId -eq $Process.Id
        }
    )

    if ($Existing.Count -gt 0) {
        return
    }

    $Record = [PSCustomObject]@{
        Name = $Name
        ProcessId = $Process.Id
        Started = $Process.StartTime.ToUniversalTime().Ticks.ToString()
        ProjectPath = $Project
        Port = $Port
    }

    $script:Servers += $Record

    Save-ServerState
}


function Get-TrackedProcess {

    param($Record)

    if ($null -eq $Record) {
        return $null
    }

    if ($Record.ProjectPath -ne $Project) {
        return $null
    }

    $Process = Get-Process `
        -Id $Record.ProcessId `
        -ErrorAction SilentlyContinue

    if ($null -eq $Process) {
        return $null
    }

    try {

        $StartTime = $Process.StartTime.ToUniversalTime().Ticks.ToString()

        if ($StartTime -ne $Record.Started) {
            return $null
        }

        if ($Process.ProcessName -notin @(
            "python",
            "pythonw",
            "cloudflared"
        )) {
            return $null
        }

        return $Process
    }
    catch {
        return $null
    }
}


function Get-PortOwner {

    param([int]$Port)

    $Connection = Get-NetTCPConnection `
        -LocalPort $Port `
        -State Listen `
        -ErrorAction SilentlyContinue |
        Select-Object -First 1

    if ($null -ne $Connection) {
        return [int]$Connection.OwningProcess
    }

    return 0
}


# ============================================================
# START PYTHON SERVER
# ============================================================

function Start-PythonServer {

    param(
        [string]$Name,
        [string[]]$Arguments,
        [string]$WorkingFolder,
        [string]$LogName,
        [int]$Port,
        [int]$Timeout = 180
    )

    if ((Get-PortOwner $Port) -ne 0) {
        throw "Port $Port is already occupied."
    }

    $Timestamp = Get-Date -Format "yyyyMMdd_HHmmss_fff"

    $OutputLog = Join-Path $LogDir "$LogName-$Timestamp.log"

    $ErrorLog = Join-Path $LogDir "$LogName-$Timestamp-error.log"

    $Process = Start-Process `
        -FilePath $Python `
        -ArgumentList $Arguments `
        -WorkingDirectory $WorkingFolder `
        -WindowStyle Hidden `
        -RedirectStandardOutput $OutputLog `
        -RedirectStandardError $ErrorLog `
        -PassThru

    Register-Server $Process $Name $Port

    $Deadline = (Get-Date).AddSeconds($Timeout)

    while ((Get-Date) -lt $Deadline) {

        Start-Sleep -Seconds 1

        $Process.Refresh()

        if ($Process.HasExited) {

            throw "$Name failed. Check $ErrorLog"
        }

        $OwnerId = Get-PortOwner $Port

        if ($OwnerId -eq 0) {
            continue
        }

        if ($OwnerId -eq $Process.Id) {

            Write-Host "[OK] $Name ready." -ForegroundColor Green

            return
        }

        $ChildInfo = Get-CimInstance Win32_Process `
            -Filter "ProcessId = $OwnerId" `
            -ErrorAction SilentlyContinue

        if (
            $null -ne $ChildInfo -and
            $ChildInfo.ParentProcessId -eq $Process.Id -and
            $ChildInfo.Name -in @("python.exe", "pythonw.exe")
        ) {

            $Child = Get-Process -Id $OwnerId

            Register-Server `
                $Child `
                "$Name - Server Process" `
                $Port

            Write-Host "[OK] $Name ready." -ForegroundColor Green

            return
        }

        throw "Unexpected application detected on port $Port."
    }

    throw "$Name startup timed out."
}


# ============================================================
# STOP ALL RICE DOCTOR SERVICES
# ============================================================

function Stop-RiceDoctor {

    Show-Banner

    Write-Host "Stopping Rice Doctor services..." -ForegroundColor Yellow
    Write-Host ""

    Read-ServerState

    if ($script:Servers.Count -eq 0) {

        Write-Host "No saved Rice Doctor processes found." `
            -ForegroundColor Yellow

        foreach ($Port in @(8000, 8001, 5500)) {

            $OwnerId = Get-PortOwner $Port

            if ($OwnerId -ne 0) {

                Write-Host "Port $Port is occupied by process $OwnerId."
            }
        }

        return
    }

    Write-Host "Server records found: $($script:Servers.Count)"
    Write-Host ""

    foreach ($Record in $script:Servers) {

        if ($Record.ProjectPath -ne $Project) {

            throw "Server records belong to another project location."
        }
    }

    $ReverseList = @($script:Servers)

    [array]::Reverse($ReverseList)

    foreach ($Record in $ReverseList) {

        $Process = Get-TrackedProcess $Record

        if ($null -eq $Process) {

            Write-Host "[INACTIVE] $($Record.Name)" `
                -ForegroundColor DarkGray

            continue
        }

        try {

            $Process.Kill()

            $Stopped = $Process.WaitForExit(10000)

            if ($Stopped) {

                Write-Host "[STOPPED] $($Record.Name)" `
                    -ForegroundColor Green
            }
            else {

                Write-Host "[WAITING] $($Record.Name)" `
                    -ForegroundColor Yellow
            }
        }
        catch {

            $RemainingProcess = Get-TrackedProcess $Record

            if ($null -ne $RemainingProcess) {

                Write-Host "[FAILED] $($Record.Name)" `
                    -ForegroundColor Red
            }
        }
    }

    Start-Sleep -Seconds 3

    $Remaining = @()

    foreach ($Record in $script:Servers) {

        $Process = Get-TrackedProcess $Record

        if ($null -ne $Process) {
            $Remaining += $Record
        }
    }

    if ($Remaining.Count -gt 0) {

        Save-ServerState

        throw "Some Rice Doctor processes are still running."
    }

    $BusyPorts = @()

    foreach ($Port in @(8000, 8001, 5500)) {

        $OwnerId = Get-PortOwner $Port

        if ($OwnerId -ne 0) {
            $BusyPorts += $Port
        }
    }

    if ($BusyPorts.Count -gt 0) {

        Save-ServerState

        throw "Ports still occupied: $($BusyPorts -join ', '). Records retained."
    }

    if (Test-Path -LiteralPath $StateFile) {

        Remove-Item -LiteralPath $StateFile -Force
    }

    Write-Host ""
    Write-Host "====================================================" -ForegroundColor Green
    Write-Host "         RICE DOCTOR STOPPED SUCCESSFULLY           " -ForegroundColor Green
    Write-Host "====================================================" -ForegroundColor Green

    Write-Host ""
    Write-Host "AI Prediction Server : STOPPED"
    Write-Host "Website Server       : STOPPED"
    Write-Host "WhatsApp Server      : STOPPED"
    Write-Host "Tracked services     : STOPPED"
    Write-Host ""
}


# ============================================================
# LOAD SAVED CREDENTIALS
# ============================================================

function Get-SavedSecret {

    param([string]$File)

    $SecureValue = Import-Clixml -LiteralPath $File

    return [System.Net.NetworkCredential]::new(
        "",
        $SecureValue
    ).Password.Trim()
}


# ============================================================
# WHATSAPP CREDENTIAL MANAGEMENT
# ============================================================

function Initialize-WhatsAppCredentials {

    if (-not (Test-Path $SecretFile)) {

        $Secret = Read-Host `
            "Paste Meta App Secret" `
            -AsSecureString

        if ($Secret.Length -eq 0) {
            throw "App Secret cannot be empty."
        }

        $Secret | Export-Clixml -Path $SecretFile
    }

    if (-not (Test-Path $VerifyFile)) {

        $VerifyToken = & $Python -c "import secrets; print(secrets.token_hex(32))"

        if (
            $LASTEXITCODE -ne 0 -or
            $VerifyToken.Length -ne 64
        ) {

            throw "Verification token generation failed."
        }

        ConvertTo-SecureString `
            -String $VerifyToken `
            -AsPlainText `
            -Force |
            Export-Clixml -Path $VerifyFile
    }

    if (-not (Test-Path $AccessFile)) {

        $Access = Read-Host `
            "Paste WhatsApp Access Token" `
            -AsSecureString

        if ($Access.Length -eq 0) {
            throw "Access token cannot be empty."
        }

        $Access | Export-Clixml -Path $AccessFile
    }

    Write-Host "Checking WhatsApp access token..." `
        -ForegroundColor Cyan

    $SavedAccess = Get-SavedSecret $AccessFile

    try {

        $Headers = @{
            Authorization = "Bearer $SavedAccess"
        }

        $null = Invoke-RestMethod `
            -Uri "https://graph.facebook.com/v27.0/me?fields=id" `
            -Headers $Headers `
            -Method Get `
            -TimeoutSec 20

        Write-Host "[OK] WhatsApp access token accepted." `
            -ForegroundColor Green
    }
    catch {

        Write-Host "Access token could not be verified." `
            -ForegroundColor Yellow

        $Refresh = Read-Host "Enter a new access token? (Y/N)"

        if ($Refresh -ne "Y") {

            throw "WhatsApp startup cancelled. Website remains running."
        }

        $NewAccess = Read-Host `
            "Paste NEW WhatsApp Access Token" `
            -AsSecureString

        $NewValue = [System.Net.NetworkCredential]::new(
            "",
            $NewAccess
        ).Password.Trim()

        $Headers = @{
            Authorization = "Bearer $NewValue"
        }

        $null = Invoke-RestMethod `
            -Uri "https://graph.facebook.com/v27.0/me?fields=id" `
            -Headers $Headers `
            -Method Get `
            -TimeoutSec 20

        $NewAccess | Export-Clixml -Path $AccessFile

        Write-Host "[OK] New access token verified and saved." `
            -ForegroundColor Green
    }
}


# ============================================================
# START CLOUDFLARE TUNNEL
# ============================================================

function Start-CloudflareTunnel {

    $CloudflarePath = $Cloudflare

    if (-not (Test-Path $CloudflarePath)) {

        $Command = Get-Command cloudflared.exe `
            -ErrorAction SilentlyContinue

        if ($null -eq $Command) {

            throw "Cloudflare installation not found."
        }

        $CloudflarePath = $Command.Source
    }

    $Timestamp = Get-Date -Format "yyyyMMdd_HHmmss_fff"

    $TunnelLog = Join-Path $LogDir "cloudflare-$Timestamp.log"

    $TunnelOutput = Join-Path $LogDir "cloudflare-$Timestamp-output.log"

    $Tunnel = Start-Process `
        -FilePath $CloudflarePath `
        -ArgumentList @(
            "tunnel",
            "--url",
            "http://127.0.0.1:8001"
        ) `
        -WorkingDirectory $Project `
        -WindowStyle Hidden `
        -RedirectStandardOutput $TunnelOutput `
        -RedirectStandardError $TunnelLog `
        -PassThru

    Register-Server $Tunnel "Cloudflare Tunnel" 0

    $PublicURL = $null
    $Connected = $false

    for ($i = 0; $i -lt 90; $i++) {

        Start-Sleep -Seconds 1

        $Tunnel.Refresh()

        if ($Tunnel.HasExited) {

            throw "Cloudflare stopped unexpectedly."
        }

        if (Test-Path $TunnelLog) {

            $Content = Get-Content $TunnelLog -Raw

            if ($Content -match 'https://[a-zA-Z0-9-]+\.trycloudflare\.com') {

                $PublicURL = $Matches[0]
            }

            if ($Content -match "Registered tunnel connection") {

                $Connected = $true
            }

            if ($PublicURL -and $Connected) {
                break
            }
        }
    }

    if (-not $PublicURL -or -not $Connected) {

        throw "Cloudflare could not establish a connection."
    }

    $CallbackURL = "$PublicURL/webhook"

    $CallbackURL |
        Set-Content `
            -Path (Join-Path $StateDir "callback_url.txt") `
            -Encoding UTF8

    Write-Host ""
    Write-Host "[OK] Cloudflare connected." `
        -ForegroundColor Green

    Write-Host ""
    Write-Host "META CALLBACK URL" -ForegroundColor Yellow
    Write-Host $CallbackURL -ForegroundColor Cyan
    Write-Host ""

    $CopyURL = Read-Host "Copy callback URL? (Y/N)"

    if ($CopyURL -eq "Y") {

        Set-Clipboard -Value $CallbackURL

        Write-Host "Callback URL copied successfully."
        Write-Host "Paste it into Meta Configure Webhooks."
    }

    Write-Host ""

    $CopyToken = Read-Host "Copy verification token? (Y/N)"

    if ($CopyToken -eq "Y") {

        $VerifyValue = Get-SavedSecret $VerifyFile

        Set-Clipboard -Value $VerifyValue

        Write-Host "Verification token copied."
        Write-Host "Paste it into Meta and click Verify and Save."

        $VerifyValue = $null
    }
}


# ============================================================
# START RICE DOCTOR
# ============================================================

function Start-RiceDoctor {

    Show-Banner

    Read-ServerState

    foreach ($Record in $script:Servers) {

        if ($Record.ProjectPath -ne $Project) {

            throw "Another installation has saved server records."
        }

        $Process = Get-TrackedProcess $Record

        if ($null -ne $Process) {

            Write-Host "Rice Doctor is already running." `
                -ForegroundColor Yellow

            Write-Host "Use Stop Rice Doctor before restarting."

            if ((Get-PortOwner 5500) -ne 0) {

                Start-Process "http://127.0.0.1:5500"
            }

            return
        }
    }

    $script:Servers = @()

    $RequiredFiles = @(
        $Python,
        "$Frontend\index.html",
        "$Project\api\main.py",
        "$Project\api\whatsapp.py",
        "$Project\api\whatsapp_image.py",
        "$Project\api\whatsapp_reply.py",
        "$Project\models\mobilenetv2\best_model.keras",
        "$Project\models\rice_validation\best_validation_model.keras"
    )

    foreach ($File in $RequiredFiles) {

        if (-not (Test-Path -LiteralPath $File)) {

            throw "Missing required file: $File"
        }
    }

    foreach ($Port in @(8000, 8001, 5500)) {

        $OwnerId = Get-PortOwner $Port

        if ($OwnerId -ne 0) {

            throw "Port $Port is already occupied by process $OwnerId."
        }
    }

    # --------------------------------------------------------
    # STEP 1 - AI BACKEND
    # --------------------------------------------------------

    Write-Host "[1/4] Loading both AI models..." `
        -ForegroundColor Cyan

    Start-PythonServer `
        -Name "AI Prediction Server" `
        -Arguments @(
            "-u",
            "-m",
            "uvicorn",
            "api.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            "8000"
        ) `
        -WorkingFolder $Project `
        -LogName "prediction" `
        -Port 8000 `
        -Timeout 240

    $Health = Invoke-RestMethod `
        -Uri "http://127.0.0.1:8000/health" `
        -TimeoutSec 15

    if (-not $Health.model_loaded) {

        throw "AI model failed to load."
    }

    Write-Host "[OK] AI health check passed." `
        -ForegroundColor Green

    # --------------------------------------------------------
    # STEP 2 - WEBSITE
    # --------------------------------------------------------

    Write-Host ""
    Write-Host "[2/4] Starting Rice Doctor website..." `
        -ForegroundColor Cyan

    Start-PythonServer `
        -Name "Website Server" `
        -Arguments @(
            "-u",
            "-m",
            "http.server",
            "5500",
            "--bind",
            "127.0.0.1"
        ) `
        -WorkingFolder $Frontend `
        -LogName "website" `
        -Port 5500 `
        -Timeout 40

    Start-Process "http://127.0.0.1:5500"

    Write-Host ""
    Write-Host "Website : http://127.0.0.1:5500" `
        -ForegroundColor Green

    Write-Host "API     : http://127.0.0.1:8000/docs" `
        -ForegroundColor Green

    Write-Host ""

    $WhatsApp = Read-Host "Start WhatsApp integration? (Y/N)"

    if ($WhatsApp -ne "Y") {

        Write-Host ""
        Write-Host "Website and AI models are running." `
            -ForegroundColor Green

        return
    }

    # --------------------------------------------------------
    # STEP 3 - WHATSAPP
    # --------------------------------------------------------

    Write-Host ""
    Write-Host "[3/4] Starting WhatsApp integration..." `
        -ForegroundColor Cyan

    Initialize-WhatsAppCredentials

    try {

        $env:WHATSAPP_APP_SECRET = Get-SavedSecret $SecretFile

        $env:WHATSAPP_VERIFY_TOKEN = Get-SavedSecret $VerifyFile

        $env:WHATSAPP_ACCESS_TOKEN = Get-SavedSecret $AccessFile

        if (
            -not $env:WHATSAPP_APP_SECRET -or
            -not $env:WHATSAPP_VERIFY_TOKEN -or
            -not $env:WHATSAPP_ACCESS_TOKEN
        ) {

            throw "WhatsApp credentials are incomplete."
        }

        Start-PythonServer `
            -Name "WhatsApp Server" `
            -Arguments @(
                "-u",
                "-m",
                "uvicorn",
                "api.whatsapp:app",
                "--host",
                "127.0.0.1",
                "--port",
                "8001",
                "--no-access-log"
            ) `
            -WorkingFolder $Project `
            -LogName "whatsapp" `
            -Port 8001 `
            -Timeout 60
    }
    finally {

        Remove-Item Env:WHATSAPP_APP_SECRET `
            -ErrorAction SilentlyContinue

        Remove-Item Env:WHATSAPP_VERIFY_TOKEN `
            -ErrorAction SilentlyContinue

        Remove-Item Env:WHATSAPP_ACCESS_TOKEN `
            -ErrorAction SilentlyContinue
    }

    # --------------------------------------------------------
    # STEP 4 - CLOUDFLARE
    # --------------------------------------------------------

    Write-Host ""
    Write-Host "[4/4] Starting Cloudflare tunnel..." `
        -ForegroundColor Cyan

    Start-CloudflareTunnel

    Write-Host ""
    Write-Host "====================================================" -ForegroundColor Green
    Write-Host "          RICE DOCTOR SERVICES STARTED              " -ForegroundColor Green
    Write-Host "====================================================" -ForegroundColor Green

    Write-Host ""
    Write-Host "Website               : RUNNING"
    Write-Host "AI Prediction Server  : RUNNING"
    Write-Host "Image Validation      : LOADED"
    Write-Host "WhatsApp Webhook      : RUNNING"
    Write-Host "Cloudflare Tunnel     : CONNECTED"
    Write-Host ""
    Write-Host "Complete Meta verification for WhatsApp delivery."
    Write-Host "Use Stop Rice Doctor.bat to stop services."
    Write-Host ""
}


# ============================================================
# MAIN EXECUTION
# ============================================================

try {

    if ($Action -eq "Stop") {

        Stop-RiceDoctor

    }
    else {

        Start-RiceDoctor

    }
}
catch {

    Write-Host ""
    Write-Host "ERROR: $($_.Exception.Message)" `
        -ForegroundColor Red

    Write-Host ""
    Write-Host "Check the logs\launcher folder."
    Write-Host "Existing models and credentials are preserved."

    exit 1
}