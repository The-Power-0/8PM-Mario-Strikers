"""Game-free Windows acceptance for a complete 8PM beta ZIP."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import zipfile

def extended(path):
    value = str(path.absolute())
    return value if value.startswith('\\\\?\\') else '\\\\?\\'+value

def inspect(root):
    for name in ('StrikersSetup.exe','StrikersRecomp.exe','strikers_native.exe',
                 'release-manifest.json','installer/portable-check.json'):
        if not (root/name).is_file():
            raise AssertionError('Missing checked file: '+name)
    for name in ('strikers_game.dll','strikers_sdk.dll','build/dump','installer/request.json'):
        if (root/name).exists():
            raise AssertionError('Dependency-only check created or contained game data: '+name)
    report = json.loads((root/'installer/portable-check.json').read_text())
    for key in ('bundled_dependencies','package_manifest','compiler_link_probe'):
        if report.get(key) != 'ok':
            raise AssertionError(key+' did not pass')
    return report

def run_check(root):
    exe = root/'StrikersSetup.exe'
    try:
        result = subprocess.run([str(exe),'--portable-check'], executable=str(exe), cwd=Path.cwd(), timeout=420)
        if result.returncode:
            raise RuntimeError('Portable check exited '+str(result.returncode))
        return inspect(root)
    finally:
        log = root/'installer/portable-check.log'
        if log.is_file():
            print(log.read_text(encoding='utf-8', errors='replace')[-5000:],flush=True)

def main(archive, proof):
    if os.name!='nt':
        raise RuntimeError('This package test must run on Windows')
    with tempfile.TemporaryDirectory(prefix='8PM-package-test-') as tmp:
        # Directory length above the old cap, with room for nested files
        # substantially exceeding MAX_PATH. Extended paths are used to extract.
        first = Path(tmp)/('a'*65)/('b'*65)/('c'*65)/'8PM Mario Strikers'
        root = Path(extended(first))
        root.mkdir(parents=True)
        seed = Path(tmp)/'extracted source'
        seed.mkdir()
        with zipfile.ZipFile(archive) as z:
            z.extractall(seed)
        exe = seed/'StrikersSetup.exe'
        # Exercise the exact native destination-copy path and dependency setup, with no game inputs.
        result = subprocess.run([str(exe),'--portable-check-to',str(first)], executable=str(exe), cwd=Path.cwd(), timeout=600)
        assert result.returncode == 0, f'Destination install preflight exited {result.returncode}'
        inspect(root)
        assert not (seed/'strikers_game.dll').exists()
        assert not (seed/'installer/request.json').exists()
        # A nonempty destination must be refused, leaving existing content unchanged.
        occupied = Path(tmp)/'occupied'
        occupied.mkdir()
        marker = occupied/'keep.txt'; marker.write_text('keep')
        result = subprocess.run([str(exe),'--portable-check-to',str(occupied)], executable=str(exe), cwd=Path.cwd(), timeout=420)
        assert result.returncode != 0 and marker.read_text() == 'keep' and list(occupied.iterdir()) == [marker]
        # A destination inside the source must also be refused.
        nested = seed/'nested'; nested.mkdir()
        result = subprocess.run([str(exe),'--portable-check-to',str(nested)], executable=str(exe), cwd=Path.cwd(), timeout=420)
        assert result.returncode != 0 and not list(nested.iterdir())
        print('Running native offline preflight at path length',len(str(first)),flush=True)
        before = run_check(root)
        # Same completed dependency installation, different actual location,
        # no absolute shortcut or surviving temporary drive assumption.
        second = Path(extended(Path(tmp)/'relocated copy'))
        root.rename(second)
        print('Running native offline preflight after relocation',flush=True)
        after = run_check(second)
        output = {'deep_path_length':len(str(first)),'deep_path_preflight':before,'destination_copy':'ok','nonempty_destination_refused':True,'nested_destination_refused':True,
                  'relocated_preflight':after,'game_inputs_used':False,
                  'gameplay_acceptance':'not run'}
        proof.write_text(json.dumps(output,indent=2),encoding='utf-8')
        print(json.dumps(output,indent=2),flush=True)
        # Cleanup explicitly via the extended path on all successful runs.
        shutil.rmtree(second)
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('archive',type=Path)
    p.add_argument('proof',type=Path)
    a=p.parse_args()
    main(a.archive,a.proof)
