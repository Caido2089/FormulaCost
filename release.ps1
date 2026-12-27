$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$folder = 'dist\release'
New-Item -ItemType Directory -Force -Path $folder | Out-Null
$setup = "$folder\FormulaCost-2.0.0-Setup.exe"
$portable = "$folder\FormulaCost-2.0.0-Windows-x64.zip"
$compiler = "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
& $compiler /nologo /target:winexe /codepage:65001 /win32icon:frontend\app.ico /resource:FormulaCost.exe,payload /resource:LICENSE,LICENSE /resource:frontend\lucide-LICENSE.txt,lucide-LICENSE.txt /resource:README.md,README.md "/out:$setup" installer\Setup.cs
if ($LASTEXITCODE -ne 0) { throw 'Setup build failed' }
$check = Start-Process -FilePath $setup -ArgumentList '--check' -PassThru -Wait -WindowStyle Hidden
if ($check.ExitCode -ne 0) { throw 'Missing setup payload' }
Compress-Archive -LiteralPath 'FormulaCost.exe','LICENSE','frontend\lucide-LICENSE.txt','README.md','CHANGELOG.md' -DestinationPath $portable -Force
Copy-Item -LiteralPath 'CHANGELOG.md' -Destination $folder
Get-FileHash -Algorithm SHA256 -LiteralPath $setup,$portable | ForEach-Object {
    $_.Hash.ToLowerInvariant() + '  ' + [IO.Path]::GetFileName($_.Path)
} | Set-Content -Encoding ascii -LiteralPath "$folder\SHA256SUMS.txt"
