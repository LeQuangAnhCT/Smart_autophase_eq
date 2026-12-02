import json, os, sys
import subprocess  # nosec B404  # Driver Manager needs the Windows PowerShell executable
from pathlib import Path

def windows_driver(mode, update=None):
    if sys.platform != 'win32': raise RuntimeError('Driver Manager requires Windows 10/11.')
    script=Path(__file__).resolve().with_name('drivers.ps1')
    system_root=Path(os.environ.get('SystemRoot',r'C:\Windows'))
    powershell=system_root/'System32/WindowsPowerShell/v1.0/powershell.exe'
    args=[str(powershell),'-NoProfile','-NonInteractive','-File',str(script),'-Mode',mode]
    if update: args+=['-Id',str(update['id']),'-Revision',str(int(update['revision']))]
    p=subprocess.run(args,capture_output=True,encoding='utf-8',errors='replace',timeout=900,creationflags=subprocess.CREATE_NO_WINDOW)  # nosec B603  # fixed executable and script, separate arguments
    if p.returncode: raise RuntimeError(p.stderr.strip() or p.stdout.strip() or 'Windows Update failed')
    return json.loads(p.stdout)

def open_windows_update():
    if sys.platform!='win32': raise RuntimeError('Windows only')
    os.startfile('ms-settings:windowsupdate-optionalupdates')  # nosec B606 B607  # fixed Windows Settings URI
