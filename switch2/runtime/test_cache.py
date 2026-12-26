"""A/B the complete staged cache classes with the pre-hint renderer.
Inputs include frequent collisions, segment recycling, rewrites, overlapping
pages, bad fingerprints, transient geometry and deliberate notification races.
"""
import sys,subprocess as sp,os
from pathlib import Path
from tempfile import TemporaryDirectory
import watch
r=Path(__file__).resolve().parent
name='app/src/nativo/nfsmw_nativo_vertices_dedupe.h'
script=(r/'native.py').read_text()
code=script[script.index('def smaller_indices('):script.index("edit('nativo/nfsmw_nativo_vertices_dedupe.h'")]
ns={}
exec(code,ns)
original=ns['smaller_indices']((Path(os.environ.get('FH2_REFERENCE','/arm'))/name).read_text(encoding='utf-8-sig'))
candidate=watch.stage(original)
assert candidate.strip()==Path(name).read_text(encoding='utf-8-sig').strip()
def pair(s,namespace):
    return 'namespace '+namespace+' {\n'+s[s.index('class CacheVerticesEntreFotogramas {'):s.rindex('}  // namespace nfsmw::nativo')]+'\n}\n'
with TemporaryDirectory() as d:
    p=Path(d)
    (p/'pair.h').write_text(pair(original,'oldpath')+pair(candidate,'fast'))
    san=os.environ.get('SAN','')
    flags=['-O3'] if not san else ['-O1','-g0','-fno-omit-frame-pointer','-fno-pie','-no-pie','-fsanitize='+san]
    sp.run(['g++','-std=c++20','-pthread','-Wall','-Wextra','-Werror',*flags,'-I',str(p),str(r/'test_cache.cpp'),'-o',p/'verify'],check=True)
    sp.run([p/'verify'],check=True,timeout=100)
