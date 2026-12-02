"""Build an unsigned Windows x64 QA installer from the current checkout."""

import argparse
import hashlib
from importlib.metadata import distribution
from importlib.util import find_spec
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess  # nosec B404  # checked subprocesses invoke local build tools
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from smart_autophase.version import VERSION

COMPONENTS = (
    'numpy', 'scipy', 'sounddevice', 'PySide6', 'PySide6_Essentials',
    'PySide6_Addons', 'shiboken6', 'pyqtgraph', 'cffi', 'pycparser',
    'colorama', 'packaging', 'setuptools', 'pyinstaller',
)


def find_iscc():
    on_path = shutil.which('ISCC.exe')
    if on_path:
        return Path(on_path)
    for variable, directory in (
        ('ProgramFiles(x86)', 'Inno Setup 6'),
        ('ProgramFiles', 'Inno Setup 6'),
        ('LOCALAPPDATA', 'Programs/Inno Setup 6'),
        ('ProgramFiles', 'Inno Setup 7'),
        ('ProgramFiles(x86)', 'Inno Setup 7'),
        ('LOCALAPPDATA', 'Programs/Inno Setup 7'),
    ):
        if variable in os.environ:
            path = Path(os.environ[variable]) / directory / 'ISCC.exe'
            if path.is_file():
                return path
    raise FileNotFoundError('ISCC.exe not found. Install Inno Setup or pass --iscc.')


def stage_notices(bundle):
    for name in ('LICENSE', 'THIRD_PARTY_NOTICES'):
        shutil.copyfile(ROOT / name, bundle / name)
    third_party = bundle / 'third-party'
    third_party.mkdir()
    python_license = Path(sys.base_prefix) / 'LICENSE.txt'
    shutil.copyfile(python_license, third_party / 'Python-LICENSE.txt')
    inventory = {'python': platform.python_version(), 'wheels': {}}
    for name in COMPONENTS:
        wheel = distribution(name)
        copied = []
        for entry in wheel.files or ():
            if '..' in entry.parts:
                continue
            is_notice = entry.name.lower().startswith(('license', 'copying', 'notice'))
            in_licenses = 'licenses' in entry.parts and '.dist-info' in entry.as_posix()
            if not (is_notice or in_licenses):
                continue
            source = wheel.locate_file(entry)
            if source.is_file():
                destination = third_party / name / entry.as_posix()
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, destination)
                copied.append(destination.relative_to(bundle).as_posix())
        inventory['wheels'][name] = {'version': wheel.version, 'notices': sorted(copied)}
    inventory['native_files'] = sorted(
        p.relative_to(bundle).as_posix() for p in bundle.rglob('*')
        if p.is_file() and p.suffix.lower() in ('.dll', '.pyd', '.exe')
    )
    (bundle / 'runtime-versions.json').write_text(
        json.dumps(inventory, indent=2) + '\n', encoding='utf-8')


def build(output_dir, iscc):
    base = ROOT / 'build'
    base.mkdir(exist_ok=True)
    output_dir.mkdir(parents=True, exist_ok=True)
    portaudio_spec = find_spec('sounddevice')
    if portaudio_spec is None or portaudio_spec.origin is None:
        raise RuntimeError('Install requirements.txt before building')
    portaudio = Path(portaudio_spec.origin).parent / '_sounddevice_data'
    if not portaudio.is_dir():
        raise FileNotFoundError('PortAudio runtime binaries not found')
    driver_script = ROOT / 'smart_autophase/windows/drivers.ps1'

    with TemporaryDirectory(prefix='windows-qa-', dir=base) as workspace:
        work = Path(workspace)
        environment = {**os.environ, 'PYINSTALLER_CONFIG_DIR': str(work / 'cache')}
        environment.pop('SD_ENABLE_ASIO', None)
        subprocess.run([  # nosec B603  # local Python executable and fixed build arguments
            sys.executable, '-m', 'PyInstaller', '--noconfirm', '--clean',
            '--onedir', '--windowed', '--name', 'SmartAutoPhaseEQ',
            '--add-data', f'{driver_script};smart_autophase/windows',
            '--add-data', f'{portaudio};_sounddevice_data',
            '--distpath', str(work / 'dist'), '--workpath', str(work / 'build'),
            '--specpath', str(work), str(ROOT / 'main.py'),
        ], cwd=ROOT, env=environment, check=True)

        bundle = work / 'dist/SmartAutoPhaseEQ'
        resource = bundle / '_internal/smart_autophase/windows/drivers.ps1'
        if resource.read_bytes() != driver_script.read_bytes():
            raise RuntimeError('Frozen Driver Manager resource differs from source')
        # Qt's generic hook collects an input plugin the desktop app does not
        # use. Qt Virtual Keyboard is GPLv3/commercial, not LGPL.
        for path in (bundle / '_internal/PySide6').rglob('*.dll'):
            if 'virtualkeyboard' in path.name.lower():
                path.unlink()
        stage_notices(bundle)
        environment['QT_QPA_PLATFORM'] = 'offscreen'
        subprocess.run([str(bundle / 'SmartAutoPhaseEQ.exe'), '--smoke-test'],  # nosec B603  # locally built executable
                       env=environment, check=True, timeout=60)
        (work / 'installer').mkdir()
        installer_script = work / 'installer/setup.iss'
        shutil.copyfile(ROOT / 'installer/setup.iss', installer_script)
        subprocess.run([str(iscc), f'/DAppVersion={VERSION}', f'/O{output_dir}',  # nosec B603  # selected local compiler
                        str(installer_script)], cwd=ROOT, check=True)
        shutil.copyfile(bundle / 'runtime-versions.json', output_dir / 'runtime-versions.json')

    installer = output_dir / f'SmartAutoPhaseEQ-{VERSION}-x64-Setup.exe'
    with installer.open('rb') as handle:
        if handle.read(2) != b'MZ':
            raise RuntimeError('Installer does not have a Windows executable header')
        handle.seek(0)
        digest = hashlib.file_digest(handle, 'sha256').hexdigest()
    installer.with_suffix('.exe.sha256').write_text(
        f'{digest}  {installer.name}\n', encoding='ascii')
    manifest = {
        'version': VERSION, 'channel': 'qa', 'file': installer.name,
        'size_bytes': installer.stat().st_size, 'sha256': digest,
    }
    (output_dir / 'qa-release.json').write_text(
        json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
    return installer


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--iscc', type=Path)
    parser.add_argument('--output-dir', type=Path, default=ROOT / 'installer-output')
    args = parser.parse_args()
    if sys.platform != 'win32' or platform.machine().lower() not in ('amd64', 'x86_64') or sys.maxsize <= 2**32:
        parser.error('Use a Windows x64 host with 64-bit Python')
    iscc = args.iscc.resolve(strict=True) if args.iscc else find_iscc()
    print(build(args.output_dir.resolve(), iscc))


if __name__ == '__main__':
    main()
