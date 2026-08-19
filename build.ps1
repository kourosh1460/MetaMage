# Build MetaMage.exe and its installer.  Output: dist\MetaMage-Setup.exe
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root

Write-Host "[1/4] icon"
python tools\make_icon.py | Out-Null

Write-Host "[2/4] app"
python -m PyInstaller --noconfirm --clean --windowed `
    --name MetaMage --icon "$root\assets\icon.ico" `
    --add-data "$root\assets\icon.ico;." `
    --paths app `
    --hidden-import pypdf `
    --exclude-module tkinter --exclude-module unittest `
    --exclude-module pydoc --exclude-module pytest `
    --distpath build\dist --workpath build\work --specpath build `
    app\metamage.py
if ($LASTEXITCODE -ne 0) { throw "app build failed" }

Write-Host "[3/4] payload"
$zip = "$root\build\payload.zip"
Remove-Item $zip -ErrorAction SilentlyContinue
Add-Type -AssemblyName System.IO.Compression.FileSystem
[IO.Compression.ZipFile]::CreateFromDirectory("$root\build\dist\MetaMage", $zip,
    [IO.Compression.CompressionLevel]::Optimal, $false)

Write-Host "[4/4] installer"
python -m PyInstaller --noconfirm --clean --windowed --onefile `
    --name MetaMage-Setup --icon "$root\assets\icon.ico" `
    --add-data "$root\build\payload.zip;." `
    --add-data "$root\assets\icon_96.png;." `
    --add-data "$root\assets\icon.ico;." `
    --distpath dist --workpath build\work2 --specpath build `
    installer\setup.py
if ($LASTEXITCODE -ne 0) { throw "installer build failed" }

$out = Get-Item "$root\dist\MetaMage-Setup.exe"
Write-Host ("DONE  {0}  ({1:N1} MB)" -f $out.FullName, ($out.Length / 1MB))
