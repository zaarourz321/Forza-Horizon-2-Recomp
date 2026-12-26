"""Populate the SDK with upstream pinned sources in an isolated container."""
from pathlib import Path
import subprocess as sp,concurrent.futures,os
os.chdir('/job/upstream')
def git(*args): return sp.check_output(['git',*args],text=True).strip()
assert git('rev-parse','HEAD')=='c94f5ebdcb3c9d1a460ca48e04f9758448f8d518'
files=git('ls-tree','-r','HEAD','thirdparty').splitlines()
def fill(row):
    typ,_,sha,path=row.split(None,3)
    dst=Path('/job/sdk')/path
    if typ!='160000':return
    if dst.name in ['catch2','vulkan-loader','moltenvk','sdl3','tracy']:return
    repo=git('config','-f','.gitmodules','--get','submodule.'+path+'.url').removeprefix('https://github.com/').removesuffix('.git')
    tar=Path('/job')/(sha+'.tgz')
    if not tar.exists():
        sp.run(['curl','--retry','2','-fsSL','--max-time','90',f'https://codeload.github.com/{repo}/tar.gz/{sha}','-o',str(tar)+'.tmp'],check=True)
        os.rename(str(tar)+'.tmp',tar)
    dst.mkdir(exist_ok=True)
    sp.run(['tar','-xzf',tar,'--no-same-owner','--strip-components=1','-C',dst],check=True)
    print(repo,flush=True)
sp.run('git archive HEAD thirdparty | tar -x -C /job/sdk',shell=True,check=True)
with concurrent.futures.ThreadPoolExecutor(6) as pool:
    list(pool.map(fill,[x for x in files if x.startswith('160000')]))
sp.run(['cp','-r','/arm/sdk/thirdparty/.','/job/sdk/thirdparty/'],check=True)
print('ready')
