"""Local private SD packaging. Never include Xbox updates or writable state."""
import argparse,hashlib,json,zipfile,shutil,struct
from pathlib import Path
import sys
def update(nro,out):
    """Repackage a verified executable without opening any game files."""
    report=json.loads((nro.parent/'audit.json').read_text())
    data=nro.read_bytes()
    if hashlib.sha256(data).hexdigest()!=report['sha256'] or b'Ounce FH2 0.4.8' not in data:
        raise ValueError("Unexpected NRO version or checksum")
    lib=nro.parent/'fh2_shaders.nfsp'
    package=lib.read_bytes()
    digest=hashlib.sha256(package).hexdigest()
    magic,version,entries=struct.unpack_from('<8sII',package)
    if (magic!=b'NFSSPV\x00\x00' or version!=1 or not 3700<=entries<=65535
            or digest!=(lib.with_suffix('.sha256')).read_text().split()[0]):
        raise ValueError('Unverified native shader library')
    pos=24
    for _ in range(entries):
        n,words=struct.unpack_from('<II',package,pos)
        pos+=16+n
        if n<24 or words<5 or package[pos:pos+4]!=b'\x03\x02\x23\x07':
            raise ValueError('Damaged program in native shader library')
        pos+=4*words
    if pos!=len(package):raise ValueError('Inconsistent size of native shader library')
    print(entries,'unique native shader programs',digest)
    out.mkdir(exist_ok=True,parents=True)
    name='switch/FH2/FH2.nro'
    dest=out/'FH2-Ounce-0.4.8-App.zip'
    tmp=dest.with_suffix('.zip.part')
    with zipfile.ZipFile(tmp,'w',zipfile.ZIP_DEFLATED,compresslevel=3) as z:
        z.writestr(zipfile.ZipInfo(name),data,compress_type=zipfile.ZIP_DEFLATED,compresslevel=3)
    with zipfile.ZipFile(tmp) as z:
        if z.namelist()!=[name] or z.read(name)!=data:
            raise ValueError("Update archive verification failed")
    tmp.replace(dest)
    print(dest.resolve(),dest.stat().st_size,hashlib.sha256(dest.read_bytes()).hexdigest())
    # The R + L + Minus panel writes performance.ini after a successful Save.
    # Leave the existing user's settings and backup completely untouched.
    lib_name='switch/FH2/fh2_shaders.nfsp'
    perf=out/'FH2-Ounce-0.4.8-Performance-SD.zip'
    pending=perf.with_suffix('.zip.part')
    shutil.copyfile(dest,pending)
    with zipfile.ZipFile(pending,'a') as z:
        z.writestr(zipfile.ZipInfo(lib_name),package,compress_type=zipfile.ZIP_DEFLATED,compresslevel=5)
    with zipfile.ZipFile(pending) as z:
        if (z.namelist()!=[name,lib_name] or z.read(name)!=data
                or z.read(lib_name)!=package):
            raise ValueError("Performance archive verification failed")
    pending.replace(perf)
    print(perf.resolve(),perf.stat().st_size,hashlib.sha256(perf.read_bytes()).hexdigest())
if sys.argv[1:2]==['--update']:
    if len(sys.argv)!=4:raise SystemExit('package.py --update NRO OUTPUT_DIRECTORY')
    update(Path(sys.argv[2]),Path(sys.argv[3]))
    raise SystemExit(0)
p=argparse.ArgumentParser()
p.add_argument('folder',type=Path)
p.add_argument('manifest',type=Path)
p.add_argument('out',type=Path)
p.add_argument('--nro',type=Path)
a=p.parse_args()
a.out.mkdir(exist_ok=True,parents=True)
root='switch/FH2/'
tmp=a.out/'FH2-game.zip.part'
expected={root+'game/'+k:(sz,h) for k,(sz,h) in json.loads(a.manifest.read_text()).items() if k.split('/')[0]!='$SystemUpdate'}
if not a.nro:
    with zipfile.ZipFile(tmp,'w',allowZip64=True) as z:
        for i,(name,(size,digest)) in enumerate(expected.items()):
            f=a.folder/name.removeprefix(root+'game/')
            if f.stat().st_size!=size or size>=2**32: raise ValueError(name)
            h=hashlib.sha256()
            with z.open(name,'w',force_zip64=size>=2147483647) as dst,f.open('rb') as src:
                while data:=src.read(1024*1024):
                    h.update(data)
                    dst.write(data)
            if h.hexdigest()!=digest:raise ValueError(name)
            if i%500==0:print(i,name,flush=True)
    print('Payload verified',len(expected),tmp.stat().st_size,flush=True)
else:
    def add(z):
        z.write(a.nro,root+'FH2.nro',compress_type=zipfile.ZIP_DEFLATED,compresslevel=3)
        z.write(Path(__file__).with_name('README.md'),'FH2-README.txt')
        for f in sorted((a.nro.parent/'licenses').rglob('*')):
            if f.is_file():z.write(f,'FH2-licenses/'+f.relative_to(a.nro.parent/'licenses').as_posix())
    with zipfile.ZipFile(a.out/'FH2-Ounce-0.4.8-App.zip','w') as z:add(z)
    with zipfile.ZipFile(tmp,'a') as z:
        assert set(z.namelist())==set(expected)
        add(z)
    with zipfile.ZipFile(tmp) as z:
        bad=z.testzip()
        if bad:raise ValueError(bad)
        print('Verified CRC',len(z.namelist()),tmp.stat().st_size,flush=True)
    tmp.replace(a.out/'FH2-Ounce-0.4.8-Full-SD.zip')
