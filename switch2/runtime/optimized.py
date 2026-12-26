"""Build all translated game code with the exact same headers as the runtime."""
from pathlib import Path
import os,sys
from guest_addresses import translate, stage_simd_reads
from guest_abi import stage_guest_abi
os.chdir('/job')
os.environ.setdefault('JOBS','7')
s=Path('/proj/switch2/guest-build.py').read_text()
s=s.replace('content=adapt(f.read_text())','content=translate(adapt(f.read_text()), d.name)')
assert s.count('        yield d,d/src.name')==1
s=s.replace('        yield d,d/src.name','        stage_guest_abi(d)\n        stage_simd_reads(d)\n        yield d,d/src.name')
s=s.replace("Path('/project/generated')","Path('/proj/switch2/build/full/generated')")
s=s.replace("Path('/output/guest')","Path('/job/optimized')")
Path('optimized').mkdir(exist_ok=True)
s=s.replace("'-O0'", "'-O2','-fno-align-functions','-fno-align-loops','-fno-align-jumps','-fno-align-labels','-ffp-contract=off','-fno-char8_t','-ftls-model=local-exec','-fno-math-errno'")
s=s.replace("'-I/job/include','-isystem','/job/simde-0.8.2'", """'-I/job/sdk/include','-I/job/build/sdk/include','-isystem','/job/sdk/thirdparty/simde','-isystem','/job/sdk/thirdparty/fmt/include','-isystem','/opt/devkitpro/libounce/include'""")
exec(compile(s,'guest-build.py','exec'))
