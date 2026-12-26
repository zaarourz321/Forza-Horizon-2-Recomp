"""Produce one relocatable image per XEX. Keep each guest CRT and xstart private."""
from pathlib import Path
import subprocess as sp
out = Path('guest')
out.mkdir(exist_ok=True)
def run(tool,*args):
    sp.run(['aarch64-none-elf-'+tool,*args],check=True)
for name,label in [('default',''),('speechfacade_default','Speech'),('xmediafacade_default','XMedia')]:
    archive=Path('optimized')/(name+'.a')
    assert archive.is_file()
    obj=out/(name+'.o')
    sym=obj.with_suffix('.sym')
    if not obj.exists() or archive.stat().st_mtime > obj.stat().st_mtime:
        run('ld','-r','--whole-archive',archive,'--no-whole-archive','-o',obj)
        sym.write_bytes(sp.check_output(['aarch64-none-elf-nm','-g','--defined-only',obj]))
    if not label:continue
    local=obj.with_suffix('.local')
    names=[line.split()[-1] for line in sym.read_text().splitlines()]
    local.write_text('\n'.join(x for x in names if x != 'PPCImageConfig' and not x.startswith(('_Z','DW.')))+'\n')
    run('objcopy','--localize-symbols='+str(local),'--redefine-sym','PPCImageConfig='+label+'Image',obj,out/(label+'.o'))
