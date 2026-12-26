"""Build ReXGlue translation units separately for each module. Never edit generated/."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed
import subprocess as sp, os, sys, re, shutil
base=Path('/project/generated')
out=Path('/output/guest')
build=Path('/job')
flags=['aarch64-none-elf-g++','-mcpu=cortex-a78c+crypto','-mtp=soft','-fPIE','-std=gnu++23','-ffunction-sections','-fdata-sections','-fno-strict-aliasing','-fwrapv','-O0','-g0','-DNDEBUG','-D__SWITCH__','-D__SWITCH2__','-I/job/include','-isystem','/job/simde-0.8.2','-Wno-attributes','-Wno-deprecated-declarations','-fmax-errors=6']
header=r"""
#include <rex/ppc/context.h>
#include <rex/ppc/intrinsics.h>
#include <cstdio>
#include <bit>
#include <limits>
#include <cmath>
#include <algorithm>
#include <rex/chrono/clock.h>
#define REXCPU_WARN(msg,...) std::fprintf(stderr, "%s\n",msg)
#define REXCPU_DEBUG(msg,...) std::fprintf(stderr, "%s\n",msg)
#define REX_FATAL(msg,...) do { std::fprintf(stderr,"%s\n",msg); std::abort(); } while(0)
"""
def adapt(s):
    s=re.sub(r'#include <rex/(logging|chrono/clock|perf/counter)\.h>', '', s)
    s=s.replace('#include <rex/ppc.h>',header)
    start=s.index('#define DEFINE_REX_FUNC(name)',s.index('#else\n#define DEFINE_REX_FUNC(name)'))
    end=s.index('#endif',start)
    s=s[:start]+r'''#define DEFINE_REX_FUNC(name) \
    extern "C" void name(PPCContext&,uint8_t*) __attribute__((weak,noinline,alias("__imp__" #name))); \
    REX_EXTERN(__imp__##name)
'''+s[end:]
    return s
def stage():
    for src in sorted(base.glob('*/*_pch.h')):
        d=build/'gen'/src.parent.name
        d.mkdir(parents=True,exist_ok=True)
        for f in src.parent.glob('*'):
            if f.suffix not in ('.cpp','.h'):continue
            to=d/f.name
            if f==src:
                content=adapt(f.read_text())
                if not to.exists() or to.read_text()!=content: to.write_text(content)
            elif not to.exists() or to.stat().st_mtime_ns!=f.stat().st_mtime_ns or f.stat().st_size!=to.stat().st_size:
                shutil.copy2(f,to)
        yield d,d/src.name
def compile_one(f):
    dest=f.with_suffix('.o')
    err=f.with_suffix('.err')
    decl=f.parent/f.name.replace('recomp.','funcs.').replace('.cpp','.h')
    if '--resume' in sys.argv and dest.exists() and dest.stat().st_mtime > max(f.stat().st_mtime,decl.stat().st_mtime,(f.parent/'forzahorizon2_pch.h.gch').stat().st_mtime):
        return f,None
    cmd=flags+['-c',f,'-o',dest]
    with err.open('w') as log: rc=sp.call(cmd,stderr=log)
    if rc: return f,err.read_text()[:1500]
    return f,None
targets=[]
for d,h in stage():
    print('PCH',h,flush=True)
    pch=Path(str(h)+'.gch')
    if not pch.exists() or h.stat().st_mtime>pch.stat().st_mtime:
        sp.run(flags+['-x','c++-header',h,'-o',pch],check=True)
    files=sorted((d/f.name for f in (base/d.name).glob('*_recomp.*.cpp')),key=lambda f:int(f.name.split('.')[1]))
    if '--probe' in sys.argv: files=files[:1]
    if not files:raise RuntimeError(d)
    targets.extend(files)
errors=[]
with ThreadPoolExecutor(max_workers=int(os.environ.get('JOBS','6'))) as pool:
    todo=[pool.submit(compile_one,f) for f in targets]
    for n,job in enumerate(as_completed(todo),1):
        f,err=job.result()
        if err:
            errors.append(f)
            if len(errors)<5: print(f,err,flush=True)
        if n%20==0:print(n,'/',len(todo),'failed',len(errors),flush=True)
print('Compiled',len(targets)-len(errors),'of',len(targets),'files',flush=True)
if errors:sys.exit(1)
if '--probe' not in sys.argv:
    for name in sorted({f.parent.name for f in targets}):
        objs=[str(f.with_suffix('.o')) for f in targets if f.parent.name==name]
        archive=build/(name+'.a')
        init=build/'gen'/name/'forzahorizon2_init.cpp'
        sp.run(flags+['-c',init,'-o',init.with_suffix('.o')],check=True)
        objs.append(str(init.with_suffix('.o')))
        archive.unlink(missing_ok=True)
        sp.run(['aarch64-none-elf-ar','rcs',archive,*objs],check=True)
        shutil.copyfile(archive,out/archive.name)
