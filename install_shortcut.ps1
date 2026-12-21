# Puts a "Nebula" shortcut with the Nebula icon on the desktop. It starts the tool (do.bat).
# Run once after downloading:  powershell -ExecutionPolicy Bypass -File install_shortcut.ps1
# Running it again just replaces the shortcut. To remove it, delete Nebula.lnk from the desktop.
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$desktop = [Environment]::GetFolderPath('Desktop')  # also right when the desktop is in OneDrive
$link = (New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path $desktop 'Nebula.lnk'))
$link.TargetPath = Join-Path $here 'do.bat'
$link.WorkingDirectory = $here
$link.IconLocation = (Join-Path $here 'nebula.ico') + ',0'
$link.WindowStyle = 7  # minimized: the short command window does not pop up
$link.Description = 'Nebula: a hands-free voice assistant for Windows'
$link.Save()
Write-Output "Shortcut created: $(Join-Path $desktop 'Nebula.lnk')"
