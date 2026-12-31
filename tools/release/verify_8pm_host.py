"""Downstream beta proof on a clean, game-less Windows CI checkout.

This does NOT perform the upstream private game-image fingerprint test or
grant upstream production acceptance. It validates the game-free build graph,
the exact source/object hashes and the two-export import-only shim.
"""
import argparse, json
from pathlib import Path
from common import ROOT, sha256
from make_release import private_binary_path, VENDORED_HOST_SOURCES
from pe import PE

def verify(host, provenance):
    proof=json.loads(provenance.read_text())
    manifest=ROOT/'runtime/runtime_sources.json'
    records=proof['sources']
    expected=json.loads(manifest.read_text())['host_sources']+['tools/release/sdk_host_bridge.c']
    if (ROOT/'build/dump').exists() or (ROOT/'build/gen/sdkdata.c').exists():
        raise ValueError('Downstream proof requires clean CI with no game inputs')
    if proof['runtime_manifest_sha256']!=sha256(manifest) or proof['generated_host_sources']!=[]:
        raise ValueError('Host manifest mismatch or generated game sources')
    if [r['source'] for r in records]!=expected or proof['local_group_test'] or proof['group_self_test']:
        raise ValueError('Unexpected build graph or test host')
    for r in records:
        name=r['source']
        if not (name.startswith(('runtime/','tools/release/')) or name in VENDORED_HOST_SOURCES) or '/gen/' in name or 'sdkdata' in name or 'sdklift_gen' in name:
            raise ValueError('Unexpected build input: '+name)
        for path,key in [(ROOT/name,'sha256'),(Path(r['compiled_source']),'compiled_sha256'),(Path(r['object']),'object_sha256')]:
            if sha256(path)!=r[key]:raise ValueError('Build input changed: '+str(path))
    if proof['layout_sha256']!=sha256(ROOT/'tools/release/host_layout.json') or proof['manifest_sha256']!=sha256(ROOT/'tools/release/host.manifest'):
        raise ValueError('Host metadata mismatch')
    directory=provenance.parent
    if (directory/'game-imports.def').read_text()!='LIBRARY strikers_game.dll\nEXPORTS\n game_bind\n game_eh_bind\n':
        raise ValueError('Import-only shim definition mismatch')
    if proof['main_import_lib']!=sha256(directory/'strikers_game.lib'):
        raise ValueError('Import-only shim hash mismatch')
    if sha256(host)!=proof['host_sha256'] or private_binary_path(host.read_bytes()):
        raise ValueError('Host hash or private path check failed')
    pe=PE(host)
    if set(pe.exports()) & {'game_bind','game_eh_bind','player_sdk_bind'}:
        raise ValueError('Game shim unexpectedly exported from host')
    return {'host':host.name,'sha256':sha256(host),'clean_source_build_verified':True,
            'private_game_fingerprint_scan':'not run: no private game data in CI',
            'upstream_production_accepted':False,'imports':pe.imports()}

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('host',type=Path);p.add_argument('provenance',type=Path)
    a=p.parse_args();print(json.dumps(verify(a.host,a.provenance),indent=2))
