"""Builds the Android APK: a WebView shell around the unchanged app, run in a small Linux system.

python android/build.py [arm64|x86_64] [aab]     (x86_64 is for the emulator, aab adds the bundle for Google Play)
Needs the Android SDK (build-tools, one platform), a JDK and uv. Nothing is installed.
"""
import copy, hashlib, io, json, lzma, os, secrets, shutil, subprocess, sys, tarfile, urllib.request, zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
CACHE, OUT = HERE / '.cache', HERE / 'out'
CFG = json.loads((HERE / 'app.json').read_text('utf-8'))
SDK = Path(os.environ.get('ANDROID_HOME') or Path(os.environ['LOCALAPPDATA']) / 'Android/Sdk')
KEYS = Path(os.environ.get('APK_KEYS') or Path.home() / 'Documents/Apps/Schluessel/App-Schluessel')  # outside the repo

PY = 'https://github.com/astral-sh/python-build-standalone/releases/download/20261215/cpython-3.12.16%2B20261215-{}-unknown-linux-gnu-install_only_stripped.tar.gz'
UBUNTU = 'https://cdimage.ubuntu.com/ubuntu-base/releases/24.04/release/ubuntu-base-24.04.5-base-{}.tar.gz'
TERMUX = 'https://packages.termux.dev/apt/termux-main/'
BUNDLETOOL = 'https://github.com/google/bundletool/releases/download/1.18.3/bundletool-all-1.18.3.jar'
BUNDLETOOL_SHA = 'a099cfa1543f55593bc2ed16a70a7c67fe54b1747bb7301f37fdfd6d91028e29'
ARCH = {
    'arm64': dict(cpu='aarch64', ubuntu='arm64', abi='arm64-v8a', debs={
        'pool/main/p/proot/proot_5.1.107.106_aarch64.deb': '0ac16044ed235e085e9f18ad834ae96220ef46d60a81449b60a65aa18de7c5fa',
        'pool/main/libt/libtalloc/libtalloc_2.6.0_aarch64.deb': '9e1a28ccd53d96cf3f45ee51275f006f642cada4ee551dc38a1a96d4978d753d',
        'pool/main/liba/libandroid-shmem/libandroid-shmem_0.7_aarch64.deb': '0da3a24d558b93c92bcf8d611e0826a99ff96e396b148e6cdf33b47c47c57ff6'}),
    'x86_64': dict(cpu='x86_64', ubuntu='amd64', abi='x86_64', debs={
        'pool/main/p/proot/proot_5.1.107.106_x86_64.deb': 'e7d830fac451b3af5de9b86fb1aa593d6b63cd3c31794b794342f80347e60dfc',
        'pool/main/libt/libtalloc/libtalloc_2.6.0_x86_64.deb': '55769ac31bb6ff4ac4ef3df9e12d4d78a48ac788047d3b45581bdcf577c93fff',
        'pool/main/liba/libandroid-shmem/libandroid-shmem_0.7_x86_64.deb': 'ffa9e4c87467b158b148d0ff92dda796aa038276c2075af3269cdcdb06f25797'}),
}
LIBS = {'proot': 'libproot.so', 'loader': 'libproot-loader.so', 'libtalloc.so.2': 'libtalloc.so',
        'libandroid-shmem.so': 'libandroid-shmem.so'}


def run(*cmd):
    print('>', Path(str(cmd[0])).name, *cmd[1:4], flush=True)
    env = dict(os.environ)
    if not Path(env.get('JAVA_HOME', ''), 'bin', 'java.exe').exists():
        env.pop('JAVA_HOME', None)  # a stale value breaks d8 and apksigner; use java from PATH
    subprocess.run([str(c) for c in cmd], check=True, env=env)


def fetch(url, sha=None):
    path = CACHE / url.rsplit('/', 1)[1].replace('%2B', '+')
    if not path.exists():
        print('download', url, flush=True)
        CACHE.mkdir(parents=True, exist_ok=True)
        part = path.with_name(path.name + '.part')
        with urllib.request.urlopen(url) as r, open(part, 'wb') as f:
            shutil.copyfileobj(r, f)
        part.replace(path)
    if sha and hashlib.sha256(path.read_bytes()).hexdigest() != sha:
        sys.exit(f'wrong checksum: {path}')
    return path


def deb_data(path):
    """(name, bytes) of the file tree inside a .deb (an ar archive)."""
    data, pos = path.read_bytes(), 8
    while pos < len(data):
        member, size = data[pos:pos + 16].decode().strip().rstrip('/'), int(data[pos + 48:pos + 58])
        if member.startswith('data.tar'):
            return member, data[pos + 60:pos + 60 + size]
        pos += 60 + size + size % 2
    sys.exit(f'no data.tar in {path}')


def ubuntu_debs(arch):
    """Extra system libraries from app.json "debs" (Ubuntu package names), each as a plain .tar."""
    names = CFG.get('debs', [])
    if not names:
        return []
    mirror = 'https://ports.ubuntu.com/ubuntu-ports/' if arch == 'arm64' else 'https://archive.ubuntu.com/ubuntu/'
    index = {}
    for suite in ('noble', 'noble-updates'):  # updates win
        url = f"{mirror}dists/{suite}/main/binary-{ARCH[arch]['ubuntu']}/Packages.xz"
        with urllib.request.urlopen(url) as r:
            for block in lzma.decompress(r.read()).decode().split('\n\n'):
                info = dict(line.split(': ', 1) for line in block.splitlines() if ': ' in line and line[0] != ' ')
                if info.get('Package') in names:
                    index[info['Package']] = info
    tars = []
    for name in names:
        member, data = deb_data(fetch(mirror + index[name]['Filename'], index[name]['SHA256']))
        packed, plain = OUT / arch / member, OUT / arch / f'{name}.tar'
        packed.write_bytes(data)
        bsdtar = Path(os.environ['SystemRoot']) / 'System32/tar.exe'  # reads zstd, keeps links
        subprocess.run([str(bsdtar), '-cf', str(plain), f'@{packed}'], check=True)
        packed.unlink()
        tars.append(plain)
    return tars


def native_libs(arch):
    """proot and its two libraries from the Termux packages (.deb = ar archive)."""
    found = {}
    for name, sha in ARCH[arch]['debs'].items():
        data = deb_data(fetch(TERMUX + name, sha))[1]
        with tarfile.open(fileobj=io.BytesIO(lzma.decompress(data))) as t:
            for m in t.getmembers():
                base = m.name.rsplit('/', 1)[1] if '/' in m.name else m.name
                key = next((k for k in LIBS if base == k or (k == 'libtalloc.so.2' and base.startswith(k))), None)
                if key and m.isfile():
                    found[LIBS[key]] = t.extractfile(m).read()
    missing = set(LIBS.values()) - set(found)
    if missing:
        sys.exit(f'missing in the Termux packages: {missing}')
    return found


def clean(info):
    info.uid = info.gid = 0
    info.uname = info.gname = ''
    return info


def runtime(arch):
    """Ubuntu base + Python + packages + app as one .tar.gz, merged without unpacking on Windows."""
    a = ARCH[arch]
    site = OUT / arch / 'site'
    shutil.rmtree(site, ignore_errors=True)
    run('uv', 'pip', 'install', '--target', site, '--python-version', '3.12', '--only-binary', ':all:',
        '--python-platform', f"{a['cpu']}-manylinux_2_36", '-r', REPO / CFG['requirements'])
    target = OUT / arch / 'runtime.tar.gz'
    debs = ubuntu_debs(arch)
    parts = [(fetch(UBUNTU.format(a['ubuntu'])), ''), (fetch(PY.format(a['cpu'])), 'opt/')] + [(d, '') for d in debs]
    with tarfile.open(target, 'w:gz', compresslevel=6) as out:
        for path, prefix in parts:
            with tarfile.open(path) as src:
                for m in src:
                    name = m.name.removeprefix('./')
                    if not name or name == '.' or m.isdev() or name.startswith('dev/'):
                        continue
                    n = copy.copy(m)
                    n.name, n.pax_headers = prefix + name, {}
                    if m.islnk():  # Android forbids hard links in app folders
                        n.type, n.linkname = tarfile.SYMTYPE, '/' + prefix + m.linkname.removeprefix('./')
                    out.addfile(clean(n), src.extractfile(m) if m.isfile() else None)
        # site-packages/bin: launchers that carry the build PC's Python path (and user name), unused here
        skip = lambda i: None if ('__pycache__' in i.name or i.name.endswith(('direct_url.json', 'site-packages/bin'))) else clean(i)
        out.add(site, 'opt/python/lib/python3.12/site-packages', filter=skip)
        for folder, where in CFG['sources'].items():
            out.add(REPO / folder, 'opt/app/' + where, filter=skip)
    for d in debs:
        d.unlink()
    return target


def jdk(tool):
    found = shutil.which(tool)
    return found or str(max(Path(os.environ['ProgramFiles'], 'Java').glob(f'jdk*/bin/{tool}.exe')))


def keystore():
    ks, pw = KEYS / 'release.keystore', KEYS / 'passwort.txt'
    if not ks.exists():
        KEYS.mkdir(parents=True, exist_ok=True)
        pw.write_text(secrets.token_urlsafe(24), 'utf-8')
        subprocess.run([jdk('keytool'), '-genkeypair', '-keystore', str(ks), '-storepass:file', str(pw), '-alias', 'app',
                        '-keyalg', 'RSA', '-keysize', '4096', '-validity', '10000', '-dname', 'CN=Hokahn'], check=True)
        print('new signing key in', KEYS, '- keep it, updates need it')
    return ks, pw


def bundle(work, apk, link):
    """The .aab for Google Play: same content as the APK, resources in protobuf form."""
    # --exclude-sources: resources.pb would otherwise carry the build PC's folder, with the user name
    run(*link, '--proto-format', '--exclude-sources', '-o', work / 'proto.apk')
    with zipfile.ZipFile(work / 'proto.apk') as proto, zipfile.ZipFile(apk) as src, \
            zipfile.ZipFile(work / 'module.zip', 'w') as z:
        for i in proto.infolist():
            name = 'manifest/' + i.filename if i.filename == 'AndroidManifest.xml' else i.filename
            z.writestr(name, proto.read(i), zipfile.ZIP_DEFLATED)
        for i in src.infolist():
            if i.filename.startswith(('lib/', 'assets/')) or i.filename == 'classes.dex':
                name = 'dex/' + i.filename if i.filename == 'classes.dex' else i.filename
                z.writestr(name, src.read(i), i.compress_type)
    # proot is started as a program, so Android must unpack the libraries to disk
    (work / 'BundleConfig.json').write_text(json.dumps({
        'optimizations': {'uncompressNativeLibraries': {'enabled': False}},
        'compression': {'uncompressedGlob': ['assets/runtime.bin']}}), 'utf-8')
    aab = apk.with_suffix('.aab')
    run(jdk('java'), '-jar', fetch(BUNDLETOOL, BUNDLETOOL_SHA), 'build-bundle', f"--modules={work / 'module.zip'}",
        f"--config={work / 'BundleConfig.json'}", f'--output={aab}', '--overwrite')
    ks, pw = keystore()
    run(jdk('jarsigner'), '-keystore', ks, '-storepass:file', pw, aab, 'app')
    for f in ('proto.apk', 'module.zip'):
        (work / f).unlink()
    print(f'{aab} ({aab.stat().st_size / 1e6:.0f} MB)')


def build(arch, aab=False):
    tools = max((SDK / 'build-tools').iterdir())
    android = max((SDK / 'platforms').iterdir()) / 'android.jar'
    work = OUT / arch
    shutil.rmtree(work / 'classes', ignore_errors=True)
    (work / 'classes').mkdir(parents=True, exist_ok=True)
    tar = runtime(arch)
    run('javac', '-encoding', 'utf-8', '-source', '8', '-target', '8', '-Xlint:-options', '-d', work / 'classes',
        '-classpath', android, HERE / 'Main.java')
    run(tools / 'd8.bat', '--min-api', '29', '--lib', android, '--output', work,
        *(work / 'classes').rglob('*.class'))
    manifest = work / 'AndroidManifest.xml'
    manifest.write_text(f'''<?xml version="1.0" encoding="utf-8"?>
<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="{CFG['package']}">
  <uses-permission android:name="android.permission.INTERNET"/>
  <uses-permission android:name="android.permission.ACCESS_NETWORK_STATE"/>
  <application android:label="{CFG['name']}" android:icon="@mipmap/icon" android:extractNativeLibs="true" android:usesCleartextTraffic="true"
      android:allowBackup="false" android:theme="@android:style/Theme.DeviceDefault.DayNight">
    <activity android:name="app.shell.Main" android:exported="true" android:launchMode="singleTask"
        android:configChanges="orientation|screenSize|screenLayout|smallestScreenSize|keyboardHidden|uiMode">
      <intent-filter>
        <action android:name="android.intent.action.MAIN"/>
        <category android:name="android.intent.category.LAUNCHER"/>
      </intent-filter>
    </activity>
  </application>
</manifest>
''', 'utf-8')
    icon = work / 'res'
    shutil.rmtree(icon, ignore_errors=True)
    for sub, name, text in (('mipmap-anydpi-v26', 'icon.xml',
            '<adaptive-icon xmlns:android="http://schemas.android.com/apk/res/android">'
            '<background android:drawable="@color/icon_bg"/><foreground android:drawable="@mipmap/icon_fg"/></adaptive-icon>'),
            ('values', 'colors.xml', f'<resources><color name="icon_bg">{CFG["iconColor"]}</color></resources>')):
        (icon / sub).mkdir(parents=True)
        (icon / sub / name).write_text(text, 'utf-8')
    (icon / 'mipmap-xxxhdpi').mkdir()
    shutil.copy(HERE / 'icon.png', icon / 'mipmap-xxxhdpi/icon_fg.png')
    run(tools / 'aapt2.exe', 'compile', '--dir', icon, '-o', work / 'res.zip')
    # Target 36 works with proot: it runs from the native library folder and only maps the unpacked files
    link = [tools / 'aapt2.exe', 'link', '-I', android, '--manifest', manifest,
            '--min-sdk-version', '29', '--target-sdk-version', '36',
            '--version-code', CFG['versionCode'], '--version-name', CFG['version'], work / 'res.zip']
    run(*link, '-o', work / 'base.apk')
    with zipfile.ZipFile(work / 'base.apk', 'a') as z:
        z.write(work / 'classes.dex', 'classes.dex', zipfile.ZIP_DEFLATED)
        for name, data in native_libs(arch).items():
            z.writestr(f"lib/{ARCH[arch]['abi']}/{name}", data, zipfile.ZIP_DEFLATED)
        z.writestr('assets/app.json', json.dumps(CFG))
        z.write(tar, 'assets/runtime.bin', zipfile.ZIP_STORED)
    run(tools / 'zipalign.exe', '-f', '4', work / 'base.apk', work / 'aligned.apk')
    ks, pw = keystore()
    apk = OUT / f"{CFG['file']}-{CFG['version']}-{arch}.apk"
    run(tools / 'apksigner.bat', 'sign', '--ks', ks, '--ks-pass', f'file:{pw}', '--v4-signing-enabled', 'false',
        '--out', apk, work / 'aligned.apk')
    if aab:
        bundle(work, apk, link)
    for f in ('base.apk', 'aligned.apk', 'runtime.tar.gz'):
        (work / f).unlink()
    print(f'{apk} ({apk.stat().st_size / 1e6:.0f} MB)')


if __name__ == '__main__':
    for arch in [a for a in sys.argv[1:] if a != 'aab'] or ['arm64']:
        build(arch, 'aab' in sys.argv)
