<#
Presentation script to run the VeritasFS demo with interactive progress indicators.
Run from repository root (M:\demo) in PowerShell.

What it does:
- Optionally runs npm install and hardhat compile
- Launches Hardhat node and seeders in new PowerShell windows
- Deploys contract, computes hashes, registers file (interactive prompts)
- Prepares chunks, runs leecher (with --become-seeder), verifies reseeder
- Runs a second leecher and prints audit/log summary

Notes:
- This script is interactive and asks confirmation before each step.
- If your system uses `py -3` instead of `python`, edit the script to replace `python` with `py -3`.
- New windows are started using `powershell.exe -NoExit -Command ...` so they remain open for inspection.
#>

function Show-Spinner {
    param(
        [string]$Message = "Working",
        [int]$DelayMs = 120
    )
    $spinner = "|/-\\"
    $i = 0
    while (-not $global:__spinner_stop) {
        $c = $spinner[$i % $spinner.Length]
        Write-Host -NoNewline "`r$Message $c"
        Start-Sleep -Milliseconds $DelayMs
        $i++
    }
    Write-Host "`r$Message ... done `n"
}

function Run-BlockingCommand {
    param(
        [string]$Exe,
        [string[]]$Args,
        [string]$Label
    )
    $id = [guid]::NewGuid().ToString()
    $outFile = Join-Path $env:TEMP "run_out_$id.txt"
    $errFile = Join-Path $env:TEMP "run_err_$id.txt"

    Write-Host "[STEP] $Label" -ForegroundColor Cyan
    # sanitize argument list: remove nulls
    $argumentList = @()
    if ($Args) {
        foreach ($a in $Args) {
            if ($a -ne $null -and $a -ne '') { $argumentList += $a }
        }
    }

    if ($argumentList.Count -gt 0) {
        $cmd = $null
        try {
            # Try running directly; this may fail for shell shims
            $proc = Start-Process -FilePath $Exe -ArgumentList $argumentList -RedirectStandardOutput $outFile -RedirectStandardError $errFile -PassThru -ErrorAction Stop
        } catch {
            # Fallback: run through cmd.exe /c
            $cmd = $Exe + ' ' + ($argumentList -join ' ')
            $proc = Start-Process -FilePath 'cmd.exe' -ArgumentList @('/c', $cmd) -RedirectStandardOutput $outFile -RedirectStandardError $errFile -PassThru
        }
    } else {
        try {
            $proc = Start-Process -FilePath $Exe -RedirectStandardOutput $outFile -RedirectStandardError $errFile -PassThru -ErrorAction Stop
        } catch {
            # Fallback to cmd.exe if direct launch fails
            $proc = Start-Process -FilePath 'cmd.exe' -ArgumentList @('/c', $Exe) -RedirectStandardOutput $outFile -RedirectStandardError $errFile -PassThru
        }
    }

    # spinner while running
    $global:__spinner_stop = $false
    while (-not $proc.HasExited) {
        for ($i=0; $i -lt 4 -and -not $proc.HasExited; $i++) {
            $sym = @('|','/','-','\\')[$i]
            Write-Host -NoNewline "`r$Label $sym"
            Start-Sleep -Milliseconds 200
        }
    }
    Write-Host "`r$Label done. ExitCode=$($proc.ExitCode)" -ForegroundColor Green

    $out = Get-Content $outFile -Raw -ErrorAction SilentlyContinue
    $err = Get-Content $errFile -Raw -ErrorAction SilentlyContinue
    if ($out) { Write-Host "---- STDOUT ----"; Write-Host $out }
    if ($err) { Write-Host "---- STDERR ----"; Write-Host $err }

    return $proc.ExitCode
}

function Start-NewWindowProcess {
    param(
        [string]$CommandLine,
        [string]$Title = "Process"
    )
    $psExe = "powershell.exe"
    $cwd = (Get-Location).Path -replace "'","''"
    # Keep the new window open (-NoExit) and set location
    $commandArg = "Set-Location -Path '$cwd'; $CommandLine"
    $argList = @('-NoExit', '-Command', $commandArg)
    Start-Process -FilePath $psExe -ArgumentList $argList -WindowStyle Normal
}

function Ask-YesNo($prompt) {
    while ($true) {
        $r = Read-Host "$prompt [y/n]"
        if ($r -match '^[Yy]') { return $true }
        if ($r -match '^[Nn]') { return $false }
    }
}

Write-Host "VeritasFS Demo Presentation" -ForegroundColor Magenta
Write-Host "Running from: $(Get-Location)`n" -ForegroundColor DarkGray

if (Ask-YesNo "Run 'npm install' now?") {
    Run-BlockingCommand -Exe "npm" -Args @("install") -Label "npm install"
} else { Write-Host "Skipping npm install" }

if (Ask-YesNo "Run 'npx hardhat compile' now?") {
    Run-BlockingCommand -Exe "npx" -Args @("hardhat","compile") -Label "hardhat compile"
} else { Write-Host "Skipping hardhat compile" }

if (Ask-YesNo "Start local Hardhat node in a new window (keeps running)?") {
    Start-NewWindowProcess -CommandLine "npx hardhat node" -Title "Hardhat Node"
    Write-Host "Started Hardhat node window. Wait a moment for it to initialize..."
    Start-Sleep -Seconds 3
} else { Write-Host "Please ensure an RPC node is running at http://127.0.0.1:8545" }

Write-Host "You must set DEPLOYER_PRIVATE_KEY in this session for deployment and registration." -ForegroundColor Yellow
$envKey = Read-Host "Paste DEPLOYER_PRIVATE_KEY here (0x...) or press Enter to skip if already set"
if ($envKey) { $env:DEPLOYER_PRIVATE_KEY = $envKey.Trim(); Write-Host "DEPLOYER_PRIVATE_KEY set in this session." } else { Write-Host "Using existing DEPLOYER_PRIVATE_KEY in environment (if any)." }

if (Ask-YesNo "Deploy FileRegistry contract now (runs deploy_contract.py)?") {
    $ec = Run-BlockingCommand -Exe "python" -Args @(".\scripts\deploy_contract.py") -Label "deploy_contract.py"
    if ($ec -ne 0) { Write-Host "Deploy failed with exit code $ec" -ForegroundColor Red; if (-not (Ask-YesNo "Continue despite deploy failure?")) { exit 1 } }
} else { Write-Host "Skipping deployment" }

if (Ask-YesNo "Compute file hashes now (compute_hashes.py)?") {
    Run-BlockingCommand -Exe "python" -Args @(".\scripts\compute_hashes.py","--file","input/demo_file.txt") -Label "compute_hashes.py"
} else { Write-Host "Skipping compute_hashes" }

if (Ask-YesNo "Register file on-chain using register_file.py?") {
    $file_hash = Read-Host "file_hash (0x... from compute_hashes output)"
    $root_hash = Read-Host "root_hash (0x... from compute_hashes output)"
    $chunk_count = Read-Host "chunk_count (integer)"
    Run-BlockingCommand -Exe "python" -Args @(".\scripts\register_file.py","--file_hash",$file_hash,"--root_hash",$root_hash,"--chunk_count",$chunk_count) -Label "register_file.py"
} else { Write-Host "Skipping on-chain registration" }

Write-Host "Preparing chunk files into data/chunks (idempotent)" -ForegroundColor Cyan
Run-BlockingCommand -Exe "python" -Args @("-c","from scripts.file_processor import save_chunks, chunk_file; save_chunks(chunk_file('input/demo_file.txt'))") -Label "prepare_chunks"

if (Ask-YesNo "Start honest seeder in a new window (port 5000)?") {
    Start-NewWindowProcess -CommandLine "python .\scripts\seeder.py --port 5000 --chunks_dir data/chunks" -Title "Seeder 5000"
    Start-Sleep -Seconds 2
}

if (Ask-YesNo "Start corrupted seeder in a new window (port 5001)?") {
    Start-NewWindowProcess -CommandLine "python .\scripts\seeder.py --port 5001 --chunks_dir data/chunks --corrupted" -Title "Seeder 5001 (corrupted)"
    Start-Sleep -Seconds 2
}

if (Ask-YesNo "Run leecher and have it become a seeder (downloads & starts reseeder on port 6000)?") {
    $args = @(".\scripts\leecher.py","--seeders","http://127.0.0.1:5000","http://127.0.0.1:5001","--file_path","input/demo_file.txt","--output","output/recovered_demo_file.txt","--become-seeder","--reseed-port","6000","--reseed-dir","data/recovered_chunks")
    $ec = Run-BlockingCommand -Exe "python" -Args $args -Label "leecher.py (become-seeder)"
    if ($ec -eq 0) { Write-Host "Leecher finished successfully." -ForegroundColor Green } else { Write-Host "Leecher exit code $ec" -ForegroundColor Red }
}

if (Ask-YesNo "Verify reseeder at http://127.0.0.1:6000 is serving chunk 0?") {
    try {
        $tmp = Join-Path $PWD "tmp_chunk0_$(Get-Random).bin"
        Invoke-WebRequest http://127.0.0.1:6000/chunk/0 -OutFile $tmp -ErrorAction Stop
        Write-Host "Reseeder served chunk 0. Saved to $tmp" -ForegroundColor Green
        Get-Item $tmp | Select Name,Length
    } catch {
        Write-Host "Reseeder did not respond or returned error: $_" -ForegroundColor Red
    }
}

if (Ask-YesNo "Run a second leecher that downloads from the original seeder and the reseeder (ports 5000 & 6000)?") {
    $args2 = @(".\scripts\leecher.py","--seeders","http://127.0.0.1:5000","http://127.0.0.1:6000","--file_path","input/demo_file.txt","--output","output/recovered_demo_file_from_both.txt")
    $ec2 = Run-BlockingCommand -Exe "python" -Args $args2 -Label "leecher.py (second)"
    if ($ec2 -eq 0) { Write-Host "Second leecher finished successfully." -ForegroundColor Green }
}

Write-Host "`n=== Summary / Audit ===" -ForegroundColor Magenta
if (Test-Path .\logs\leecher_audit.json) {
    Get-Content .\logs\leecher_audit.json -Raw | ConvertFrom-Json | Format-List
} else { Write-Host "No leecher audit file found at logs/leecher_audit.json" }

if (Test-Path .\logs\demo.log) {
    Write-Host "`nLast 200 lines of logs/demo.log:" -ForegroundColor Cyan
    Get-Content .\logs\demo.log -Tail 200
} else { Write-Host "No logs/demo.log file found." -ForegroundColor Yellow }

Write-Host "`nDemo presentation finished. Servers started in separate windows remain running. Close them manually when done." -ForegroundColor Green
