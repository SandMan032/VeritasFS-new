param(
    [Parameter(Mandatory=$true)] [string] $File,
    [int] $ChunkSize = 1024,
    [string] $OutDir = "data/chunks"
)

# Ensure we run from the repository root (script is in scripts/)
$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Definition
Push-Location $scriptDir\..
# Sanitize inputs: users sometimes paste escaped quotes/backslashes (e.g. \"input/sample.pdf\").
# Remove leading/trailing quotes, slashes or backslashes and resolve to repo-root-relative paths.
$File = $File -replace '^[\\/]"+', ''
$File = $File -replace '[\\/]"+$', ''
$File = $File -replace "^'+", ''
$File = $File -replace "'+$", ''
$OutDir = $OutDir -replace '^[\\/]"+', ''
$OutDir = $OutDir -replace '[\\/]"+$', ''
$OutDir = $OutDir -replace "^'+", ''
$OutDir = $OutDir -replace "'+$", ''

# Resolve file to an absolute path if possible; otherwise treat as path relative to repo root
try {
    $resolved = Resolve-Path -LiteralPath $File -ErrorAction Stop
    $FilePath = $resolved.Path
} catch {
    $FilePath = Join-Path (Get-Location) $File
}

# Resolve or create output directory path
try {
    $resolvedOut = Resolve-Path -LiteralPath $OutDir -ErrorAction Stop
    $OutDirPath = $resolvedOut.Path
} catch {
    $OutDirPath = Join-Path (Get-Location) $OutDir
    if (-not (Test-Path $OutDirPath)) {
        New-Item -ItemType Directory -Path $OutDirPath -Force | Out-Null
    }
}

Write-Host "Preparing chunks from: $FilePath (chunk size: $ChunkSize)" -ForegroundColor Cyan
python .\scripts\prepare_chunks.py --file "$FilePath" --chunk-size $ChunkSize --outdir $OutDirPath
if ($LASTEXITCODE -ne 0) {
    Write-Error "prepare_chunks.py failed (exit code $LASTEXITCODE)"
    Pop-Location
    exit $LASTEXITCODE
}

Write-Host "Verification: listing first 20 chunk files in $OutDir" -ForegroundColor Cyan
Get-ChildItem $OutDir | Select-Object Name,Length -First 20

Pop-Location
