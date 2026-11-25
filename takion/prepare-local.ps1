# Local setup. Does not connect to Takion, load a DLL, or create a signal.
param(
    [string]$AccountId,
    [string]$Symbol,
    [string]$Destination,
    [switch]$DestinationPending
)
$ErrorActionPreference = 'Stop'
$secretsPath = Join-Path $PSScriptRoot 'connector\local_secrets.json'
$certificatePath = Join-Path $PSScriptRoot 'server_stub\local_certificate.pfx'
$bridgePath = Join-Path $PSScriptRoot 'dll_bridge\bin\bridge.local.ini'
foreach ($target in @($secretsPath,$certificatePath,$bridgePath)) {
    if (Test-Path -LiteralPath $target) { throw "Already exists: $target. Existing secrets/state will not be overwritten." }
}
if (-not $AccountId) { $AccountId = Read-Host 'Enter the DEMO account ID locally (not your password)' }
if (-not $Symbol) { $Symbol = Read-Host 'Enter the ONE test stock symbol' }
$Symbol = $Symbol.ToUpperInvariant()
if ($DestinationPending -and $Destination) { throw 'A pending destination must be empty, never a guessed label.' }
if (-not $DestinationPending -and -not $Destination) { $Destination = Read-Host 'Enter the demo destination name confirmed by Takion' }
$route = if ($DestinationPending) { '' } else { $Destination }
if ($AccountId -notmatch '^[A-Za-z0-9_.-]+$' -or $Symbol -notmatch '^[A-Z][A-Z0-9.]{0,9}$' -or (-not $DestinationPending -and $route -notmatch '^[A-Za-z0-9_.-]+$')) { throw 'Invalid account, symbol or destination format' }
function New-Token {
    $bytes = New-Object byte[] 32
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    try { $rng.GetBytes($bytes) } finally { $rng.Dispose() }
    return ([BitConverter]::ToString($bytes)).Replace('-','').ToLowerInvariant()
}
function Protect-LocalFile([string]$Path) {
    $identity = [System.Security.Principal.WindowsIdentity]::GetCurrent().User
    $acl = New-Object System.Security.AccessControl.FileSecurity
    $acl.SetOwner($identity)
    $acl.SetAccessRuleProtection($true,$false)
    $rule = New-Object System.Security.AccessControl.FileSystemAccessRule($identity,'FullControl','Allow')
    $acl.AddAccessRule($rule)
    Set-Acl -LiteralPath $Path -AclObject $acl
}
$token = New-Token
$bridgeToken = New-Token
$certificatePassword = New-Token
$rsa = [System.Security.Cryptography.RSA]::Create(2048)
try {
    $request = [System.Security.Cryptography.X509Certificates.CertificateRequest]::new('CN=localhost',$rsa,[System.Security.Cryptography.HashAlgorithmName]::SHA256,[System.Security.Cryptography.RSASignaturePadding]::Pkcs1)
    $san = [System.Security.Cryptography.X509Certificates.SubjectAlternativeNameBuilder]::new()
    $san.AddDnsName('localhost')
    $san.AddIpAddress([System.Net.IPAddress]::Loopback)
    $request.CertificateExtensions.Add($san.Build())
    $certificate = $request.CreateSelfSigned([DateTimeOffset]::UtcNow.AddMinutes(-5),[DateTimeOffset]::UtcNow.AddDays(30))
    try {
        [IO.File]::WriteAllBytes($certificatePath,$certificate.Export([System.Security.Cryptography.X509Certificates.X509ContentType]::Pfx,$certificatePassword))
        Protect-LocalFile $certificatePath
        $sha = [System.Security.Cryptography.SHA256]::Create()
        try { $pin = ([BitConverter]::ToString($sha.ComputeHash($certificate.RawData))).Replace('-','').ToLowerInvariant() } finally { $sha.Dispose() }
    } finally { $certificate.Dispose() }
} finally { $rsa.Dispose() }
$settings = [ordered]@{user='local-demo-user';token=$token;bridgeToken=$bridgeToken;certificateSha256=$pin;certificatePassword=$certificatePassword;account=$AccountId;symbol=$Symbol;route=$route;profile='MARKET_DAY';quantity=1;destinationStatus=$(if ($DestinationPending) { 'pending' } else { 'owner-confirmed' })}
$settings | ConvertTo-Json | Set-Content -LiteralPath $secretsPath -Encoding UTF8
Protect-LocalFile $secretsPath
@"
[bridge]
token=$bridgeToken
account=$AccountId
symbol=$Symbol
route=$route
profile=MARKET_DAY
quantity=1
armed=NO
"@ | Set-Content -LiteralPath $bridgePath -Encoding ASCII
Protect-LocalFile $bridgePath
Write-Host 'Local configuration created. Bridge is DISARMED. No credentials printed, certificate installed, signal created, or process launched.'
if ($DestinationPending) { Write-Host 'Destination PENDING: route is empty. Existing connector and bridge checks reject startup until it is confirmed.' }
Write-Host 'Stop here and report that setup completed. Do not paste these files into chat.'
