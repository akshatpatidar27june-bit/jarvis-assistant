# JARVIS Test (Windows): get the latest code, update, run, and copy the log for Claude.
# Started by "JARVIS Test.cmd" (double-click). Development happens on the Mac; this PC
# only tests what was pushed. No settings are changed outside this folder and the desktop.

$ErrorActionPreference = "Continue"  # keep going (and keep the window open) on errors
$transcript = Join-Path $env:TEMP "jarvis-test-launcher.txt"
Start-Transcript -Path $transcript -Force | Out-Null
try {
    $repo = Resolve-Path (Join-Path $PSScriptRoot "..\..")
    Set-Location $repo
    $Host.UI.RawUI.WindowTitle = "JARVIS Test"

    # A desktop shortcut the first time, so next time it's one double-click.
    $shortcut = Join-Path ([Environment]::GetFolderPath("Desktop")) "JARVIS Test.lnk"
    if (-not (Test-Path $shortcut)) {
        $shell = New-Object -ComObject WScript.Shell
        $link = $shell.CreateShortcut($shortcut)
        $link.TargetPath = Join-Path $PSScriptRoot "JARVIS Test.cmd"
        $link.WorkingDirectory = "$repo"
        $link.Save()
        Write-Host "Added 'JARVIS Test' to your desktop." -ForegroundColor Green
    }

    foreach ($tool in @("git", "uv")) {
        if (-not (Get-Command $tool -ErrorAction SilentlyContinue)) {
            throw "'$tool' isn't installed or Windows can't find it. Install it (winget install --id Git.Git -e / winget install --id astral-sh.uv -e), then sign out and back in."
        }
    }

    # Stop any JARVIS still running (installed app or an earlier test), so this one can start.
    Get-Process -Name JARVIS -ErrorAction SilentlyContinue | Stop-Process -Force

    Write-Host "`n1/3  Getting the latest version..." -ForegroundColor Cyan
    git pull --ff-only
    if ($LASTEXITCODE -ne 0) {
        Write-Host "Couldn't update (local changes or no internet). Running the version you have." -ForegroundColor Yellow
    }
    git log -1 --format="     Version: %h  %s  (%cr)"

    Write-Host "`n2/3  Updating what JARVIS needs..." -ForegroundColor Cyan
    uv sync --quiet

    Write-Host "`n3/3  Starting JARVIS. Close its window (or right-click the tray icon > Quit) when done.`n" -ForegroundColor Cyan
    uv run shilex

    # Copy the end of the newest log so it can be pasted straight to Claude.
    $logs = Join-Path $env:LOCALAPPDATA "Shilex\shilex\Logs"
    $latest = Get-ChildItem $logs -File -ErrorAction SilentlyContinue | Sort-Object LastWriteTime -Descending | Select-Object -First 1
    if ($latest) {
        $commit = git log -1 --format="%h"
        $tail = Get-Content $latest.FullName -Tail 120
        ("JARVIS Windows test log (version $commit):`n" + ($tail -join "`n")) | Set-Clipboard
        Write-Host "`nThe last 120 log lines are copied. Paste them to Claude (Ctrl+V) with what went wrong." -ForegroundColor Green
        Write-Host "(Logs never contain keys or passwords.)"
    } else {
        Write-Host "`nNo log file found in $logs" -ForegroundColor Yellow
    }
}
catch {
    Write-Host "`nSomething went wrong: $($_.Exception.Message)" -ForegroundColor Red
    Write-Host "Send Claude a screenshot of this window." -ForegroundColor Red
}
finally {
    Stop-Transcript | Out-Null
    Read-Host "`nPress Enter to close this window"
}
