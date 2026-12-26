"""Verify the linked Switch application, pipeline recipes and distributable updates.
Run --spirv in the build image for per-program Vulkan validation.
"""
import argparse
import hashlib
import json
import struct
import subprocess
import sys
import zipfile
import zlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from pipeline_plan import require, shaders, records

VERSION = '0.4.8'
LIBRARY = 'c9ceca0c0f242c0eae23bf226d569276775e6165cab01b7ea2a126b32973dd21'
TITLE = b'Forza Horizon 2 - Ounce'
BASE = 'switch/FH2/'


def manifest(folder):
    image = (folder / 'FH2.nro').read_bytes()
    audit = json.loads((folder / 'audit.json').read_text())
    require(len(image) == audit['nro_length'] and image[16:20] == b'NRO0', 'NRO header')
    digest = hashlib.sha256(image).hexdigest()
    require(digest == audit['sha256'], 'NRO digest')
    end = struct.unpack_from('<I', image, 24)[0]
    require(end % 4096 == 0 and image[end:end+8] == b'ASET\0\0\0\0', 'asset header')
    icon, n, nacp, size, rom, length = struct.unpack_from('<6Q', image, end+8)
    require(icon >= 56 and n > 2 and icon+n <= nacp and not (rom or length), 'icon bounds')
    require(image[end+icon:end+icon+2] == b'\xff\xd8', 'icon JPEG marker')
    require(hashlib.sha256(image[end+icon:end+icon+n]).hexdigest()=='0b942950df9fb30f08336b681e24a3ceeeaa6f0915d7dd404d5ebb9bd4e15214','Ounce default icon')
    require(size == 16384 and end+nacp+size == len(image), 'NACP size')
    info = image[end+nacp:]
    require(info.split(b'\0', 1)[0] == TITLE, 'NACP title')
    require(info[0x3060:0x3070].split(b'\0', 1)[0] == VERSION.encode(), 'NACP version')
    require(b'Ounce FH2 '+VERSION.encode() in image[:end], 'runtime version')
    rows = (folder / 'imports.tsv').read_text().splitlines()[1:]
    require(len(rows) == audit['linked_imports'] == 413 and len(audit['modules']) == 3, 'imports')
    require(len({row.split('\t')[0] for row in rows}) == len(rows), 'duplicate import')
    require(sum(row.endswith('\thandler') for row in rows) == audit['other_exports'] == 304, 'handlers')
    require(audit['explicit_stubs'] == 109, 'stub count')
    print('OK', TITLE.decode(), VERSION, len(image), 'bytes', digest)
    return image


def validate(item):
    idx, module = item
    check = subprocess.run(['spirv-val', '--target-env', 'vulkan1.2',
                            '--scalar-block-layout', '-'], input=module,
                           capture_output=True, timeout=30)
    if check.returncode:
        raise ValueError(f'program {idx} failed validation: {check.stderr[:240]}')


def programs(lib, count):
    pos = 24
    for idx in range(count):
        name, words = struct.unpack_from('<II', lib, pos)
        pos += 16 + name
        program = lib[pos:pos + 4*words]
        require(len(program) == 4*words and program[:4] == b'\x03\x02\x23\x07', 'SPIR-V section')
        pos += 4*words
        yield idx, program
    require(pos == len(lib), 'shader file tail')


def library(folder, image, verify):
    lib = folder / 'fh2_shaders.nfsp'
    require(hashlib.sha256(lib.read_bytes()).hexdigest() == LIBRARY, 'shader library digest')
    keys = shaders(lib)
    data = zlib.decompress(Path(__file__).with_name('first_drive.nfpl.z').read_bytes())
    recipes = list(records(data, keys))
    require(len(keys)-1 == 3730 and len(recipes) == 331, 'pipeline plan counts')
    require(hashlib.sha256(data).hexdigest() == '83dd738188a92bd006ef982461ca58fae5d2ffaa0fc0a1ade9e3fdbe56af49dd', 'pipeline plan digest')
    require(len({row[:88] for row in recipes}) == len(recipes), 'duplicate pipeline keys')
    require(image.count(data) == 1, 'expected one complete shader plan in NRO')
    print('OK', len(recipes), 'embedded pipeline recipes matched', len(keys)-1, 'shader programs', flush=True)
    items = programs(lib.read_bytes(), len(keys)-1)
    if verify:
        with ThreadPoolExecutor(3) as workers:
            for _ in workers.map(validate, items):
                pass
        print('OK all SPIR-V programs passed Vulkan 1.2 validation')
    else:
        for _ in items:
            pass


def archives(out, image):
    prefix = 'FH2-Ounce-' + VERSION
    require((out / (prefix+'.nro')).read_bytes() == image, 'standalone NRO')
    for suffix in ['-App.zip', '-Performance-SD.zip']:
        path = out / (prefix+suffix)
        expected = [BASE+'FH2.nro']
        complete = 'Performance' in suffix
        if complete:
            expected += [BASE+'fh2_shaders.nfsp']
        with zipfile.ZipFile(path) as z:
            require(z.namelist() == expected, 'unexpected paths in '+suffix)
            require(z.read(expected[0]) == image, 'NRO in '+suffix)
            if complete:
                require(hashlib.sha256(z.read(expected[1])).hexdigest() == LIBRARY, 'shaders in SD zip')
                require(z.testzip() is None, 'damaged SD zip')
        print('OK', path.name, path.stat().st_size, 'bytes', hashlib.sha256(path.read_bytes()).hexdigest())


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('stage', type=Path)
    ap.add_argument('--out', type=Path, help='also check the final NRO and both ZIP files')
    ap.add_argument('--spirv', action='store_true', help='requires spirv-val')
    args = ap.parse_args()
    game = manifest(args.stage)
    library(args.stage, game, args.spirv)
    if args.out:
        archives(args.out, game)
