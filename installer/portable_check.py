"""Offline, game-free checks for the bundled Windows player dependencies."""
import json
from pathlib import Path
import sys
import ctypes
import tempfile

ROOT = Path(__file__).absolute().parents[1]
sys.path.insert(0, str(ROOT / 'tools/release'))
sys.path.insert(0, str(ROOT / 'installer'))
from common import clean_environment, run, sha256

REQUIRED = (
    'StrikersSetup.exe', 'StrikersRecomp.exe', 'strikers_native.exe',
    'SDL3.dll', 'strikers_glslang.dll', 'libopus-0.dll', 'strikers_zt.dll',
    'msvcp140.dll', 'vcruntime140.dll', 'vcruntime140_1.dll',
    'toolchain/llvm/bin/clang.exe', 'toolchain/llvm/bin/lld-link.exe',
    'toolchain/llvm/lib/clang/9.0.0/include/stdint.h',
    'toolchain/python/python.exe', 'toolchain/python/python313.dll',
    'toolchain/python/python313.zip', 'toolchain/python/python313._pth',
)


def check(root):
    root = Path(root).absolute()
    missing = [name for name in REQUIRED if not (root / name).is_file()]
    if missing:
        raise ValueError('Missing bundled dependencies: ' + ', '.join(missing) +
                         '. Extract a complete 8PM player release')
    lock = json.loads((root / 'installer/toolchain.lock.json').read_text())
    for entry in [lock['python'], *lock['wheels']]:
        name = entry['url'].rsplit('/', 1)[-1]
        cached = root / 'installer/cache' / name
        if not cached.is_file() or sha256(cached) != entry['sha256']:
            raise ValueError('Missing or damaged offline dependency: ' + name +
                             '. Extract a complete verified 8PM player release')


def probe_compiler(root):
    root = Path(root)
    llvm = root / 'toolchain/llvm'
    sandbox = root / 'installer/sandbox'
    sandbox.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='compiler-probe-', dir=sandbox) as directory:
        work = Path(directory)
        env = clean_environment(work, llvm)
        clang, link = llvm/'bin/clang.exe', llvm/'bin/lld-link.exe'
        if 'clang version 9.0.0' not in run([clang, '--version'], env, work):
            raise ValueError('Expected the pinned LLVM 9.0.0 compiler')
        source, obj, dll = work/'probe.c', work/'probe.obj', work/'probe.dll'
        source.write_text('__declspec(dllexport) int portable_probe(void) { return 42; }\n', encoding='ascii')
        run([clang, '-c', '-ffreestanding', '-fno-stack-protector', source, '-o', obj], env, work)
        run([link, '/dll', '/noentry', '/nodefaultlib', '/machine:x64', '/out:'+str(dll), obj], env, work)
        if not dll.is_file() or dll.read_bytes()[:2] != b'MZ':
            raise ValueError('Bundled linker did not produce a Windows library')


def main():
    check(ROOT)
    # The exact package manifest is checked before any game input is needed.
    from player_setup import verify_payload
    verify_payload(ROOT)
    probe_compiler(ROOT)
    import lz4.block
    from Crypto.Cipher import AES
    sample = b'8PM portable dependency check'
    assert lz4.block.decompress(lz4.block.compress(sample)) == sample
    AES.new(bytes(16), AES.MODE_ECB).encrypt(bytes(16))
    # These are OS/driver components, never downloaded or installed silently.
    try:
        ctypes.WinDLL('vulkan-1.dll', winmode=0x800)
        vulkan = True
    except OSError:
        vulkan = False
    report = {'bundled_dependencies': 'ok', 'package_manifest': 'ok',
              'compiler_link_probe': 'ok', 'embedded_python': sys.version.split()[0],
              'vulkan_system_loader': vulkan,
              'vp9_video_extensions': 'OS prerequisite; verify on destination PC'}
    (ROOT / 'installer/portable-check.json').write_text(json.dumps(report, indent=2))
    if not vulkan:
        print('Warning: Vulkan loader not found. Install a compatible GPU driver before playing.', flush=True)
    print('Offline player dependencies verified.', flush=True)


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, ImportError, RuntimeError) as error:
        print('@error ' + str(error).rstrip('.') + '.', flush=True)
        raise SystemExit(1)
