"""macOS only, run before PyInstaller.

pyproj and rasterio ship different libraries under the same file name (libproj and others).
PyInstaller keeps one per name, and the program crashes at start. So give pyproj's copies their own names.
"""
import pathlib, subprocess
import pyproj

root = pathlib.Path(pyproj.__file__).parent
libs = list((root / '.dylibs').glob('*.dylib'))
names = {p.name for p in libs}
assert names, 'no bundled libraries found in pyproj'

for f in [*root.rglob('*.so'), *libs]:
    args = ['-id', f'@loader_path/pp_{f.name}'] if f in libs else []
    for line in subprocess.check_output(['otool', '-L', f], text=True).splitlines()[1:]:
        old = line.split()[0]
        folder, _, name = old.rpartition('/')
        if name in names:
            args += ['-change', old, f'{folder}/pp_{name}']
    if args:
        subprocess.check_call(['install_name_tool', *args, f])
        subprocess.check_call(['codesign', '--force', '--sign', '-', f])  # the edit breaks the signature

for f in libs:
    f.rename(f.with_name('pp_' + f.name))
subprocess.check_call(['python', '-c', 'import pyproj'])
