"""Isolate the generator's temporary PowerPC GPR handoffs in default.xex.

A local-register function may call a shared-register helper, with generated
stores of the caller's local variables into PPCContext followed by symmetric
reloads. The helper must see that input, and its results must reach the
locals. The *outer* shared-register caller still needs its own context on
return. Preserve only the slots temporarily borrowed by the generated call.
"""
from pathlib import Path
import re

REG = r'r(?:1[4-9]|2[0-9]|3[01])'
SAVE = re.compile(r'(?m)^[ \t]*ctx\.('+REG+r') = \1;[ \t]*$')
BLOCK = re.compile(
    r'(?m)^(?P<save>(?:[ \t]*ctx\.'+REG+r' = '+REG+r';[ \t]*\n)+)'
    r'(?P<call>[ \t]*sub_[0-9a-fA-F]{8}\(ctx, base\);[ \t]*\n)'
    r'(?P<load>(?:[ \t]*'+REG+r' = ctx\.'+REG+r';[ \t]*\n)+)')
LOAD = re.compile(r'(?m)^[ \t]*('+REG+r') = ctx\.\1;[ \t]*$')
MARKER = '// FH2 nested call frame'

def protect(text):
    if MARKER in text:
        raise ValueError('Already processed, use the original generated file')
    expected=SAVE.findall(text)
    if not expected:
        return text,0
    seen=[]
    def rewrite(m):
        saved=SAVE.findall(m['save'])
        if (saved!=LOAD.findall(m['load']) or len(saved)!=len(set(saved))
                or len(saved)!=m['save'].count('\n') or len(saved)!=m['load'].count('\n')):
            raise ValueError('Unexpected register handoff at '+m['call'].strip())
        seen.extend(saved)
        head=''.join(f'\t\tconst auto fh2_outer_{r} = ctx.{r};\n' for r in saved)
        tail=''.join(f'\t\tctx.{r} = fh2_outer_{r};\n' for r in saved)
        body=''.join('\t'+line for line in m[0].splitlines(keepends=True))
        return '\t{ '+MARKER+'\n'+head+body+tail+'\t}\n'
    out,n=BLOCK.subn(rewrite,text)
    if seen!=expected: raise ValueError('Unpaired nonvolatile spill in translated guest')
    return out,n

def stage_guest_abi(d:Path):
    if d.name!='default': return
    sites=files=0
    for path in sorted(d.glob('*_recomp.*.cpp')):
        source=path.read_text()
        if MARKER in source: raise ValueError(f'Unexpected staged input {path}')
        text,n=protect(source)
        if n:
            path.write_text(text)
            sites+=n
            files+=1
    if not sites: raise RuntimeError('Expected local/shared register transitions')
    print(f'Preserved outer guest registers at {sites} calls in {files} units',flush=True)
