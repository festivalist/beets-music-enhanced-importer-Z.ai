# Windows PowerShell. Store only a user/machine-bound DPAPI credential.
[CmdletBinding(DefaultParameterSetName='Setup')]
param(
    [Parameter(Mandatory, ParameterSetName='Setup')][switch]$Setup,
    [Parameter(Mandatory, ParameterSetName='Send')][switch]$Send
)
$ErrorActionPreference = 'Stop'
$folder = Join-Path $env:LOCALAPPDATA 'musik'
$file = Join-Path $folder 'tips-pi.xml'
$server = 'pi@192.168.50.43'
$fingerprint = 'SHA256:Aoeo68EA1C9kTkLXo+ZB/r/lb3AnjWm+A5oVikUPBUQ'
$putty = Join-Path $env:ProgramFiles 'PuTTY'
$plink = Join-Path $putty 'plink.exe'
$pscp = Join-Path $putty 'pscp.exe'

if ($Setup) {
    $secret = Read-Host "Musiktipps - Passwort fuer $server" -AsSecureString
    $credential = [PSCredential]::new('pi', $secret)
} else {
    $credential = Import-Clixml -LiteralPath $file
}
$options = @('-batch', '-hostkey', $fingerprint, '-pw', $credential.GetNetworkCredential().Password)

if ($Setup) {
    $receiver = Join-Path $PSScriptRoot 'musik\tips.py'
    & $pscp @options $receiver "$($server):musik-tips-dryrun.py"
    if ($LASTEXITCODE -ne 0) { throw 'Pi upload failed' }
    & $plink -ssh @options $server 'python3 -I musik-tips-dryrun.py --help' | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'Pi receiver check failed' }
    New-Item -ItemType Directory -Force -Path $folder | Out-Null
    $credential | Export-Clixml -LiteralPath $file
    & (Join-Path $PSScriptRoot '.venv\Scripts\python.exe') $receiver sync
} else {
    # Only ASCII JSON on stdin. The remote command never contains source data.
    $payload = [Console]::In.ReadToEnd()
    $payload | & $plink -ssh @options $server 'umask 077; python3 -I musik-tips-dryrun.py receive'
}
exit $LASTEXITCODE
