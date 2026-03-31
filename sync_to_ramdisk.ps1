param (
    [string]$Source = "D:\projects\vello-port",
    [string]$Destination = "R:\vello-port" # Change to your RAM disk path
)

# Ensure Source is a Git repository
if (-not (Test-Path (Join-Path $Source ".git"))) {
    Write-Error "Source is not a Git repository. Cannot use git ls-files."
    exit 1
}

# Initialize arrays (Always exclude the .git folder itself)
$excludeDirs = @((Join-Path $Source ".git"))
$excludeFiles = @()

Write-Host "Querying Git for ignored files..." -ForegroundColor Cyan

# Store current location and switch to Source so Git uses the right context
$originalLocation = Get-Location
Set-Location $Source

# Run git ls-files with -z (null-separated) to safely handle spaces in file paths
$gitOutput = git ls-files -z --ignored --exclude-standard --others --directory

# Switch back to original location
Set-Location $originalLocation

# Split the null-terminated string into an array
$ignoredItems = $gitOutput -split "`0" | Where-Object { $_ -ne '' }

foreach ($item in $ignoredItems) {
    # Replace Git's forward slashes with Windows backslashes
    $normalizedItem = $item -replace '/', '\'
    
    if ($item.EndsWith("/")) {
        # It's a directory (Git appends '/' to directories because of --directory)
        # Convert to absolute path for Robocopy accuracy
        $absPath = Join-Path $Source $normalizedItem.TrimEnd('\')
        $excludeDirs += $absPath
    } else {
        # It's a file
        $absPath = Join-Path $Source $normalizedItem
        $excludeFiles += $absPath
    }
}

# Build Robocopy Arguments
$roboArgs = @(
    $Source,
    $Destination,
    "/MIR",       # Mirror mode
    "/MT:16",     # Multi-threading (16 threads)
    "/FFT",       # FAT File Times (crucial for RAM disk timestamp accuracy)
    "/NP",        # No Progress
    "/NDL",       # No Directory List
    "/NJH",       # No Job Header
    "/NJS"        # No Job Summary
)

if ($excludeDirs.Count -gt 0) {
    $roboArgs += "/XD"
    $roboArgs += $excludeDirs
}

if ($excludeFiles.Count -gt 0) {
    $roboArgs += "/XF"
    $roboArgs += $excludeFiles
}

Write-Host "Starting Sync to RAM Disk..." -ForegroundColor Cyan

# Execute Robocopy
& robocopy @roboArgs

# -------------------------------------------------------------------
# Handle Robocopy Exit Codes (Reference: https://ss64.com/nt/robocopy-exit.html)
# -------------------------------------------------------------------

# Determine the meaning of the exit code
$exitMeaning = switch ($LASTEXITCODE) {
    0 { "No errors occurred, and no copying was done. The source and destination are already completely synchronized." }
    1 { "One or more files were copied successfully (new or modified files arrived)." }
    2 { "Some Extra files or directories were detected in the destination. No files were copied." }
    3 { "Some files were copied. Additional extra files were present in the destination." }
    4 { "Some Mismatched files or directories were detected." }
    5 { "Some files were copied. Some files were mismatched." }
    6 { "Additional files and mismatched files exist. No files were copied." }
    7 { "Files were copied, a file mismatch was present, and additional files were present." }
    8 { "Some files or directories could not be copied (copy errors occurred and the retry limit was exceeded)." }
    16 { "Serious error. Robocopy did not copy any files. Check usage or access privileges." }
    default { 
        if ($LASTEXITCODE -gt 8) { "Multiple errors occurred during the copy process." }
        else { "Unknown operational status." }
    }
}

# Values less than 8 are considered successful operations in Robocopy
if ($LASTEXITCODE -lt 8) {
    Write-Host "Sync Completed Successfully!" -ForegroundColor Green
    Write-Host "Exit Code: $LASTEXITCODE - $exitMeaning" -ForegroundColor Green
    exit 0
} else {
    Write-Host "Sync Failed!" -ForegroundColor Red
    Write-Host "Exit Code: $LASTEXITCODE - $exitMeaning" -ForegroundColor Red
    exit $LASTEXITCODE
}