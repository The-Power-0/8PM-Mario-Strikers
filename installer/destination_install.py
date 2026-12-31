"""Copy the verified game-free release into a new empty installation folder."""
import hashlib
import json
from pathlib import Path, PurePosixPath
import shutil
import sys

ROOT = Path(__file__).absolute().parents[1]

def linked(path):
    return path.is_symlink() or (hasattr(path, 'is_junction') and path.is_junction())

def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()

def install(source, destination):
    source, destination = Path(source), Path(destination)
    if not destination.is_dir() or linked(destination):
        raise ValueError('Choose an empty local folder, not a symbolic link or junction')
    a, b = source.resolve(strict=True), destination.resolve(strict=True)
    if a == b or a in b.parents or b in a.parents:
        raise ValueError('Choose a separate empty folder, not inside or above the extracted package')
    if any(destination.iterdir()):
        raise ValueError('The installation destination is not empty; use a new empty folder or run setup inside the existing installation')
    manifest_path = source / 'release-manifest.json'
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    if manifest.get('game_free_host') is not True or manifest.get('version') != '0.9.3':
        raise ValueError('Expected the verified 0.9.3 game-free installer package')
    files = manifest['files']
    total = 0
    for name, expected in files.items():
        relative = PurePosixPath(name)
        if (relative.is_absolute() or not relative.parts or relative.as_posix() != name
                or any(p in ('.', '..') or ':' in p or '\\' in p for p in relative.parts)):
            raise ValueError('Invalid path in the package manifest')
        src = source.joinpath(*relative.parts)
        if any(linked(parent) for parent in (src, *src.parents) if parent != source and source in parent.parents):
            raise ValueError('Package contains a symbolic link or junction')
        if not src.is_file() or digest(src) != expected:
            raise ValueError('A package file is missing or modified: ' + name + '; use a fresh extracted release')
        total += src.stat().st_size
    if shutil.disk_usage(destination).free < total:
        raise ValueError('Not enough space to copy the portable package (game compilation needs additional space)')
    # Exclusive creation: never replace a file, even if another process creates it after the empty-folder check.
    # Write the release manifest last, so an incomplete copy cannot be mistaken for a finished package.
    for name, expected in files.items():
        relative = PurePosixPath(name)
        src, dst = source.joinpath(*relative.parts), destination.joinpath(*relative.parts)
        dst.parent.mkdir(parents=True, exist_ok=True)
        if any(linked(parent) for parent in (dst.parent, *dst.parent.parents) if parent == destination or destination in parent.parents):
            raise ValueError('Destination contains a symbolic link or junction')
        with src.open('rb') as inp, dst.open('xb') as out:
            shutil.copyfileobj(inp, out, length=1024*1024)
        if digest(dst) != expected:
            raise ValueError('Copied package file failed its integrity check: ' + name)
    with (destination/'release-manifest.json').open('xb') as out:
        out.write(manifest_path.read_bytes())
    print('Portable package copied and verified.', flush=True)

if __name__ == '__main__':
    try:
        install(ROOT, Path(sys.argv[1]))
    except (OSError, ValueError, KeyError) as error:
        print('@error ' + str(error).rstrip('.') + '. An incomplete destination must be replaced with a new empty folder.', flush=True)
        raise SystemExit(1)
