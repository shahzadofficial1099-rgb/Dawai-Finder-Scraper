# DawaFinder Auto-Update Task Scheduler Setup
# This script creates a scheduled task to run the medicine updater automatically

Write-Host "========================================" -ForegroundColor Cyan
Write-Host "DawaFinder Automatic Update Setup" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""

# Configuration
$TaskName = "DawaFinder_Medicine_Update"
$TaskDescription = "Automatically scrape and update medicine prices from healthwire.pk"
$ScriptPath = Join-Path $PSScriptRoot "run_update.bat"
$WorkingDir = Split-Path $PSScriptRoot -Parent

Write-Host "Task Name: $TaskName" -ForegroundColor Yellow
Write-Host "Script Path: $ScriptPath" -ForegroundColor Yellow
Write-Host "Working Directory: $WorkingDir" -ForegroundColor Yellow
Write-Host ""

# Check if task already exists
$ExistingTask = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue

if ($ExistingTask) {
    Write-Host "Task already exists. Removing old task..." -ForegroundColor Yellow
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
}

# Create action
$Action = New-ScheduledTaskAction -Execute $ScriptPath -WorkingDirectory $WorkingDir

# Create trigger - Weekly on Sunday at 2:00 AM
$Trigger = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Sunday -At 2:00AM

# Create settings
$Settings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -StartWhenAvailable `
    -RunOnlyIfNetworkAvailable `
    -ExecutionTimeLimit (New-TimeSpan -Hours 2)

# Create principal (run with highest privileges)
$Principal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType S4U -RunLevel Highest

# Register the task
try {
    Register-ScheduledTask `
        -TaskName $TaskName `
        -Description $TaskDescription `
        -Action $Action `
        -Trigger $Trigger `
        -Settings $Settings `
        -Principal $Principal `
        -Force | Out-Null
    
    Write-Host ""
    Write-Host " SUCCESS! Task scheduled successfully!" -ForegroundColor Green
    Write-Host ""
    Write-Host "Schedule Details:" -ForegroundColor Cyan
    Write-Host "  - Runs: Every Sunday at 2:00 AM" -ForegroundColor White
    Write-Host "  - Script: $ScriptPath" -ForegroundColor White
    Write-Host "  - Status: Ready" -ForegroundColor White
    Write-Host ""
    Write-Host "To view the task:" -ForegroundColor Yellow
    Write-Host "  1. Press Win + R" -ForegroundColor White
    Write-Host "  2. Type: taskschd.msc" -ForegroundColor White
    Write-Host "  3. Look for: $TaskName" -ForegroundColor White
    Write-Host ""
    Write-Host "To test the task now:" -ForegroundColor Yellow
    Write-Host "  Run: Start-ScheduledTask -TaskName '$TaskName'" -ForegroundColor White
    Write-Host ""
    
    # Ask if user wants to test now
    $TestNow = Read-Host "Do you want to test the task now? (Y/N)"
    if ($TestNow -eq "Y" -or $TestNow -eq "y") {
        Write-Host ""
        Write-Host "Starting task..." -ForegroundColor Cyan
        Start-ScheduledTask -TaskName $TaskName
        Write-Host " Task started! Check the output in your terminal." -ForegroundColor Green
    }
    
} catch {
    Write-Host ""
    Write-Host " ERROR: Failed to create scheduled task" -ForegroundColor Red
    Write-Host "Error: _" -ForegroundColor Red
    Write-Host ""
    Write-Host "Please run this script as Administrator:" -ForegroundColor Yellow
    Write-Host "  1. Right-click PowerShell" -ForegroundColor White
    Write-Host "  2. Select 'Run as Administrator'" -ForegroundColor White
    Write-Host "  3. Run this script again" -ForegroundColor White
    exit 1
}

Write-Host ""
Write-Host "========================================" -ForegroundColor Cyan
Write-Host "Setup Complete!" -ForegroundColor Green
Write-Host "========================================" -ForegroundColor Cyan
