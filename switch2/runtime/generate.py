"""Regenerate in a private build tree without changing the baseline generated code."""
import sys, subprocess, tomllib, re
from pathlib import Path
proj=Path(__file__).resolve().parents[2]
arm=Path(sys.argv[1]).resolve()/'app'
out=proj/'switch2/build/full'
out.mkdir(parents=True,exist_ok=True)
manifest=(proj/'fh2_local.toml').read_text()
for target,suffix in [('default',''),('speech','_speechfacade'),('xmedia','_xmediafacade')]:
    src='config_'+target+'.toml'
    base=(proj/src).read_text()
    extra=(arm/('overrides'+suffix+'.toml')).read_text()
    # These three short tails belong to the enclosing functions in overrides.toml.
    base=re.sub(r'\[functions\."(?:830453EC|8305E804|8305E91C)"\]\s*size = 0x08','',base)
    fs={int(k,16):v for k,v in tomllib.loads(base).get('functions',{}).items()}
    def keep(line):
        m=re.match(r'"(0x[0-9a-fA-F]+)"',line)
        return not m or int(m[1],16) not in fs
    extra='\n'.join(line for line in extra.splitlines() if keep(line))
    (out/src).write_text(base)
    (out/('extra_'+src)).write_text(extra+'\n')
    manifest=manifest.replace('"'+src+'"','"'+src+'", "extra_'+src+'"')
(out/'vtables.toml').write_text((proj/'vtables.toml').read_text())
(out/'full.toml').write_text(manifest)
with (out/'codegen.log').open('w') as log:
    subprocess.run([Path(sys.argv[2]).resolve(),'codegen','full.toml'],cwd=out,stdout=log,stderr=subprocess.STDOUT,check=True)
