"""Assemble the downstream Windows beta from an immutable official game-free player release.

This is not the upstream production-release pipeline: make_release.py and all
of its acceptance gates remain unchanged. We retain the previously published
dependency binaries, validate every upstream byte against the pinned
archive and its manifests, and overlay only the explicitly reviewed 8PM files.
A public-source game-free host is rebuilt and source-provenance checked; no game files or generated game DLLs are used.
"""
import argparse
import hashlib
import io
import json
import re
import shutil
import subprocess
import tarfile
from pathlib import Path, PurePosixPath
import zipfile

from common import ROOT, sha256
from make_release import safe_entry
from verify_8pm_host import verify

VERSION = '0.9.4'
BASE_VERSION = '0.3.0'
BASE_COMMIT = '34a5d6512b913e5016c64bc7a361ec383a0967b7'
BASE_URL = 'https://github.com/MTG9T4/strikers-recomp/releases/download/v0.3.0/StrikersRecomp-0.3.0-windows-x64.zip'
BASE_SHA256 = 'a7a930c3d9eca4b0f8bd96182f4629984d739b9fa3f01074edfa5055889cb0d0'
APPS = ('StrikersSetup.exe', 'StrikersRecomp.exe')
# Only these shipped source files change. The original host and libraries
# dependency libraries remain exactly the upstream release bytes.
REPLACEMENTS = (
    'installer/setup_win32.cpp', 'installer/StrikersSetup.manifest',
    'installer/player_setup.py', 'installer/bootstrap.py', 'installer/update.py',
    'installer/warmup.py', 'installer/game_files.py', 'installer/portable_check.py', 'installer/destination_install.py',
    'tools/release/crash_launcher.cpp', 'tools/release/portable_root.h',
    'tools/release/launcher.manifest', 'tools/release/build_apps.py',
    'tools/release/build_player.py', 'tools/release/build_player_sdk.py',
    'tools/release/common.py', 'tools/release/prepare_stage.py',
    'tools/release/strikers.ini', 'tools/release/README-PLAYERS.txt',
    'docs/PLAYING.md', 'docs/8PM-PORTABLE.md',
)
NEW_FILES = {
    'installer/portable_check.py', 'installer/destination_install.py', 'tools/release/portable_root.h',
    'tools/release/launcher.manifest', 'docs/8PM-PORTABLE.md',
}
# These are build inputs used by the local player setup. If upstream packaged
# an uncommitted variant, fail rather than silently replacing incompatible code.
RUNTIME_SOURCE = {
    'installer/player_setup.py', 'installer/bootstrap.py', 'installer/update.py',
    'installer/warmup.py', 'installer/game_files.py', 'tools/release/build_player.py',
    'tools/release/build_player_sdk.py', 'tools/release/common.py',
}
SOURCE_OVERLAY = (*REPLACEMENTS, 'README.md', 'tools/release/host.manifest',
                  'tools/release/assemble_8pm_player.py', 'tools/release/test_8pm_package.py',
                  'tests/test_portable_install.py', 'tests/portable_root_win32.cpp',
                  'runtime/input/nnpad_sdl.c', 'runtime/input/party_slots.h', 'tests/party_slots.c',
                  'tools/release/build_release_host.py', 'tools/release/verify_8pm_host.py', 'tools/release/make_8pm_update.py',
                  'tools/release/Apply-8PM-Update.ps1', '.github/workflows/windows-player-094.yml',
                  '.github/workflows/windows-developer-tools.yml')


def fail(message):
    raise ValueError(message)


def dump(path, data):
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + '\n', encoding='utf-8')


def digest_bytes(data):
    return hashlib.sha256(data).hexdigest()


def check_name(name):
    safe_entry(name)
    path = PurePosixPath(name)
    if path.as_posix() != name or not path.parts or any(p in ('.', '..') for p in path.parts):
        fail('Noncanonical archive path: ' + name)
    for part in path.parts:
        if part.endswith((' ', '.')) or re.search(r'[\x00-\x1f<>:"|?*]', part):
            fail('Unsafe Windows name: ' + name)
        if part.split('.')[0].upper() in {'CON','PRN','AUX','NUL', *('COM'+str(i) for i in range(1,10)), *('LPT'+str(i) for i in range(1,10))}:
            fail('Reserved Windows name: ' + name)


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def verified_base(archive, stage):
    if sha256(archive) != BASE_SHA256:
        fail('Official upstream archive SHA256 mismatch')
    if stage.exists():
        fail('Refusing to reuse an existing staging folder')
    stage.mkdir(parents=True)
    with zipfile.ZipFile(archive) as z:
        items = z.infolist()
        names = [x.filename for x in items]
        if len(set(n.casefold() for n in names)) != len(names):
            fail('Duplicate upstream entries')
        if sum(i.file_size for i in items) > 2 * 1024**3:
            fail('Upstream archive expanded size exceeds limit')
        manifest = json.loads(z.read('release-manifest.json'))
        if manifest.get('schema') != 2 or manifest.get('game_free_host') is not True or manifest.get('candidate_only'):
            fail('Upstream release is not an accepted game-free player package')
        expected = manifest['files']
        if set(names) != set(expected) | {'release-manifest.json'}:
            fail('Upstream file list differs from its published manifest')
        for entry in items:
            name = entry.filename
            check_name(name)
            if entry.is_dir() or (entry.external_attr >> 16) & 0o170000 == 0o120000:
                fail('Upstream archive entry is not a regular file: ' + name)
            target = stage / name
            target.parent.mkdir(parents=True, exist_ok=True)
            with z.open(entry) as src, target.open('xb') as dst:
                shutil.copyfileobj(src, dst)
            if name != 'release-manifest.json' and sha256(target) != expected[name]:
                fail('Upstream file hash mismatch: ' + name)
    if expected.get('strikers_native.exe') != manifest.get('host_sha256'):
        fail('Upstream audited host hash does not match the extracted binary')
    notices = read_json(stage/'licenses/notices-manifest.json')
    source = read_json(stage/'corresponding-source/source-manifest.json')
    if notices.get('status') != 'PASS' or source.get('complete') is not True or source.get('missing'):
        fail('Upstream distribution lacks complete source or notices')
    if source.get('host_sha256') != manifest.get('host_sha256'):
        fail('Upstream host source provenance mismatch')
    for name, digest in source['files'].items():
        if expected.get('corresponding-source/'+name) != digest:
            fail('Upstream corresponding-source hash mismatch: ' + name)
    for name, digest in source['binary_sha256'].items():
        if expected.get(name) != digest:
            fail('Upstream source-to-binary hash mismatch: ' + name)
    return manifest, source


def verify_runtime_compatibility(stage):
    for name in sorted(RUNTIME_SOURCE):
        original = subprocess.check_output(['git','show',BASE_COMMIT+':'+name],cwd=ROOT)
        actual = (stage/name).read_bytes()
        # git checkout / packaging may normalize line endings without changing source.
        if original.replace(b'\r\n', b'\n') != actual.replace(b'\r\n', b'\n'):
            fail('Upstream player source differs from fork base; review before overlay: ' + name)


def overlay(stage, manifest, source, apps, host):
    verify_runtime_compatibility(stage)
    original = dict(manifest['files'])
    proof = read_json(apps/'app-proof.json')
    for path, digest in proof['source_sha256'].items():
        name = path.replace('\\', '/')
        check_name(name)
        if not (ROOT/name).is_file() or sha256(ROOT/name) != digest:
            fail('Setup/launcher build provenance mismatch: ' + name)
    for name in APPS:
        if proof[name]['sha256'] != sha256(apps/name) or proof[name]['static_crt'] is not True:
            fail('Native application proof mismatch: ' + name)
        shutil.copyfile(apps/name, stage/name)
    for name in REPLACEMENTS:
        src, dst = ROOT/name, stage/name
        if name not in NEW_FILES and not dst.is_file():
            # The player root contains README-PLAYERS.txt, strikers.ini, and
            # documentation; some release builders omit development-only sources.
            if name in RUNTIME_SOURCE:
                fail('Original runtime source missing: ' + name)
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)
    shutil.copyfile(ROOT/'tools/release/README-PLAYERS.txt', stage/'README-PLAYERS.txt')
    # Use fork defaults. Remote update channel remains unset.
    shutil.copyfile(ROOT/'tools/release/strikers.ini', stage/'strikers.ini')
    # Keep the original upstream manifests byte-for-byte as a provenance
    # record, without claiming that upstream approved the new app binaries.
    provenance = stage/'corresponding-source'
    shutil.copyfile(stage/'release-manifest.json', provenance/'upstream-release-manifest.json')
    shutil.copyfile(provenance/'source-manifest.json', provenance/'upstream-source-manifest.json')
    shutil.copyfile(apps/'app-proof.json', provenance/'8pm-app-proof.json')
    report = verify(host/'strikers_native.exe', host/'provenance.json')
    if report['clean_source_build_verified'] is not True:
        fail('New host source proof failed')
    shutil.copyfile(host/'strikers_native.exe', stage/'strikers_native.exe')
    shutil.copyfile(host/'provenance.json', provenance/'8pm-host-proof.json')
    dump(provenance/'8pm-host-audit.json', report)
    commit = subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
    overlay_file = provenance/'8pm-fork-overlay.tar'
    with tarfile.open(overlay_file, 'w', format=tarfile.PAX_FORMAT) as tf:
        for name in sorted(set(SOURCE_OVERLAY)):
            check_name(name)
            data = (ROOT/name).read_bytes()
            info = tarfile.TarInfo(name)
            info.size, info.mode, info.mtime = len(data), 0o644, 0
            tf.addfile(info, io.BytesIO(data))
    (provenance/'BUILD-8PM.txt').write_text(
        '8PM downstream beta '+VERSION+'\n'
        'Runtime DLLs, LLVM and dependencies: exact upstream '+BASE_VERSION+' release bytes.\n'
        'Use the upstream BUILD-SOURCE.txt and original source manifest for those components.\n'
        'For the fork host, setup, launcher and local build tools, apply 8pm-fork-overlay.tar after the upstream working-tree overlay.\n'
        'Fork commit: '+commit+'\n'
        'Native app build command: python tools/release/build_apps.py (MSVC 2022, Python/Pillow).\n'
        'Rebuilt public-source host: python tools/release/build_release_host.py (fetch pinned SDL3, Vulkan-Headers, glslang, imgui first). No game DLL is distributed. The upstream production acceptance gates have not been rerun.\n',
        encoding='utf-8')
    source['upstream_release_sha256'] = BASE_SHA256
    source['downstream_commit'] = commit
    source['downstream_binary_changes'] = [*APPS, 'strikers_native.exe']
    source['host_sha256'] = report['sha256']
    source['downstream_overlay'] = '8pm-fork-overlay.tar'
    for name in ('8pm-fork-overlay.tar','upstream-release-manifest.json','upstream-source-manifest.json','8pm-app-proof.json','8pm-host-proof.json','8pm-host-audit.json','BUILD-8PM.txt'):
        source['files'][name] = sha256(provenance/name)
    source['archives']['8pm-fork-overlay.tar'] = {'sha256': source['files']['8pm-fork-overlay.tar'], 'source': True}
    for name in (*APPS, 'strikers_native.exe'):
        source['binary_sha256'][name] = sha256(stage/name)
    dump(provenance/'source-manifest.json', source)
    (stage/'8PM-BETA.txt').write_text(
        '8PM Mario Strikers '+VERSION+' — Windows x64 complete installer beta\n\n'
        'The only game-specific input required is your own extracted game files for update 1.3.2.\n'
        'Run StrikersSetup.exe and choose the two local folders, then StrikersRecomp.exe.\n'
        'Compatible Windows, Vulkan graphics drivers and Windows media codecs remain system prerequisites.\n'
        'Rebuilt game-free host with startup controller assignment; original runtime/dependency DLLs retained.\n'
        'The fork setup/launcher and offline packaging are validated separately; full gameplay acceptance has not been rerun.\n'
        'No generated game DLLs, game files, keys or game artwork are shipped.\n'
        'Optional dependency-only diagnostic: StrikersSetup.exe --portable-check (no game required).\n',
        encoding='utf-8')
    files = {}
    for path in stage.rglob('*'):
        if path.is_file() and path.name != 'release-manifest.json':
            name = path.relative_to(stage).as_posix()
            # Preserve the original manifest snapshot, not the live manifest.
            check_name(name)
            files[name] = sha256(path)
    # Explicitly confirm all original immutable binaries, dependency files,
    # and original corresponding-source files survived unchanged.
    for name,digest in original.items():
        if name in (*APPS, 'strikers_native.exe') or name in REPLACEMENTS or name in ('strikers.ini','README-PLAYERS.txt','corresponding-source/source-manifest.json'):
            continue
        if files.get(name) != digest:
            fail('Unexpected change to retained upstream file: '+name)
    for name,digest in source['binary_sha256'].items():
        if files.get(name) != digest:
            fail('Final source/binary manifest mismatch: ' + name)
    for name,digest in source['files'].items():
        if files.get('corresponding-source/'+name) != digest:
            fail('Final corresponding-source manifest mismatch: ' + name)
    lock = read_json(stage/'installer/toolchain.lock.json')
    for entry in [lock['python'], *lock['wheels']]:
        if files.get('installer/cache/'+entry['url'].rsplit('/',1)[1]) != entry['sha256']:
            fail('Required pinned offline dependency missing or changed')
    for name in ('strikers_native.exe','SDL3.dll','strikers_glslang.dll','libopus-0.dll','strikers_zt.dll',
                 'msvcp140.dll','vcruntime140.dll','vcruntime140_1.dll',
                 'toolchain/llvm/bin/clang.exe','toolchain/llvm/bin/lld-link.exe'):
        if name not in files:
            fail('Required portable runtime file missing: '+name)
    final = dict(manifest, version=VERSION, files=files, candidate_only=True, host_sha256=report['sha256'],
                 downstream_beta=True, downstream_commit=commit,
                 upstream_player_release={'version':BASE_VERSION,'url':BASE_URL,'sha256':BASE_SHA256,
                                          'original_host_sha256':manifest['host_sha256']},
                 downstream_acceptance='Game-free package checks only; upstream exact-binary gameplay acceptance not rerun')
    dump(stage/'release-manifest.json', final)
    return final


def package(stage, output, manifest):
    expected = dict(manifest['files'])
    expected['release-manifest.json'] = sha256(stage/'release-manifest.json')
    output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output, 'x', compression=zipfile.ZIP_DEFLATED, compresslevel=5) as z:
        for name in sorted(expected):
            check_name(name)
            z.write(stage/name, name)
    # Re-open the final archive, independently check every entry and no extras.
    with zipfile.ZipFile(output) as z:
        names = z.namelist()
        if len(set(n.casefold() for n in names)) != len(names) or set(names) != set(expected):
            fail('Final archive list mismatch')
        for name,digest in expected.items():
            with z.open(name) as f:
                h=hashlib.sha256()
                for block in iter(lambda:f.read(1024*1024),b''):
                    h.update(block)
            if h.hexdigest()!=digest:
                fail('Final archive hash mismatch: '+name)
    proof = {'release':VERSION,'archive_sha256':sha256(output),'base_sha256':BASE_SHA256,
             'host_sha256':manifest['host_sha256'],'files':len(expected),
             'downstream_commit':manifest['downstream_commit'],
             'upstream_production_gates_rerun':False,
             'game_free_package': 'verified upstream archive plus source-verified rebuilt native host and downstream overlay'}
    print(json.dumps(proof, indent=2))
    dump(output.with_suffix('.provenance.json'), proof)
    (output.parent/'SHA256SUMS.txt').write_text(proof['archive_sha256']+'  '+output.name+'\n',encoding='ascii')


if __name__ == '__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('base',type=Path)
    p.add_argument('--stage',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--apps',type=Path,default=ROOT/'build/phase8/apps')
    p.add_argument('--host',type=Path,default=ROOT/'build/phase8/release-host')
    a=p.parse_args()
    base,source=verified_base(a.base,a.stage)
    final=overlay(a.stage,base,source,a.apps,a.host)
    package(a.stage,a.output,final)
