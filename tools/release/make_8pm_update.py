"""Generate a version-pinned update from two verified game-free package manifests."""
import argparse, hashlib, json, zipfile
from pathlib import Path
from assemble_8pm_player import check_name, sha256, ROOT
OLD_SHA = 'a988e9fc57e3955959d71669bea86212ad8fc352f08648f9097a5edacc1e75c3'
def main(old, stage, output):
    if sha256(old)!=OLD_SHA: raise ValueError('0.9.3 archive hash mismatch')
    with zipfile.ZipFile(old) as z:
        previous=json.loads(z.read('release-manifest.json'))
        previous_manifest_hash=hashlib.sha256(z.read('release-manifest.json')).hexdigest()
    current=json.loads((stage/'release-manifest.json').read_text())
    if previous['version']!='0.9.3' or current['version']!='0.9.4': raise ValueError('Unexpected version')
    if set(previous['files'])-set(current['files']): raise ValueError('Update would require deleting files')
    changes={}
    for name,digest in current['files'].items():
        check_name(name)
        before=previous['files'].get(name)
        if before==digest: continue
        if name=='strikers.ini' or name.startswith(('build/','cache/','userdata/','toolchain/','installer/cache/')) or name.endswith(('.dll','.nsp','.xci')):
            raise ValueError('Update unexpectedly changes user data/dependencies: '+name)
        if sha256(stage/name)!=digest: raise ValueError('Staging hash mismatch')
        changes[name]={'old':before,'new':digest}
    changes['release-manifest.json']={'old':previous_manifest_hash,'new':sha256(stage/'release-manifest.json')}
    with zipfile.ZipFile(output,'x',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        z.writestr('update.json',json.dumps({'from':'0.9.3','to':'0.9.4','files':changes},indent=2))
        z.write(ROOT/'tools/release/Apply-8PM-Update.ps1','Apply-8PM-Update.ps1')
        z.writestr('READ-ME.txt','Close Strikers. Extract this update to a separate folder. Right-click Apply-8PM-Update.ps1 and Run with PowerShell, then choose your existing installation. Alternatively, after checking the installed version is 0.9.3, copy the CONTENTS of payload into the existing game folder, replacing files. Do not run setup again. Saves, settings, game DLLs, build and cache are not included or modified.\n')
        for name in changes:z.write(stage/name,'payload/'+name)
    with zipfile.ZipFile(output) as z:
        for name,entry in changes.items():
            if hashlib.sha256(z.read('payload/'+name)).hexdigest()!=entry['new']:raise ValueError('Update ZIP mismatch: '+name)
    with (output.parent/'SHA256SUMS.txt').open('a',encoding='ascii') as f:f.write(sha256(output)+'  '+output.name+'\n')
    print('Verified update:',len(changes),'files')
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('old',type=Path);p.add_argument('stage',type=Path);p.add_argument('output',type=Path)
    a=p.parse_args();main(a.old,a.stage,a.output)
