"""Run the exact staged Xbox track settings transformation locally, read-only."""
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET
from hashlib import sha256
import subprocess, sys
root=Path(__file__).resolve().parent
disc=Path(sys.argv[1] if len(sys.argv)>1 else '/game')
settings=disc/'media/tracks/Anthem/TrackSettings.xml'
before=sha256(settings.read_bytes()).digest()
for name in ['AMB_Amalfi.fsb','AMB_Festival.fsb','AMB_Castiglione.fsb']:
    assert (disc/'media/audio/tracks/Anthem'/name).stat().st_size>10000
source=Path('app/src/fh2_mundo.cpp').read_text()
driver=r"""
#include <algorithm>
#include <cassert>
#include <cmath>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <regex>
#include <string>
#include <vector>
#include <fh2_quality.h>
#include <iostream>
#define REXLOG_WARN(...) std::abort()
"""+source[source.index('template <typename Change>'):source.index('}  // namespace\n\n// Called from OnPostSetup')]+r"""
int main(int argc,char** argv) {
  fh2perf::Options o;
  o.parse(std::string("preset=")+argv[1]+"\nfps=on\n");
  assert(o.valid && o.fps);
  std::ifstream in(argv[2],std::ios::binary);
  std::string s((std::istreambuf_iterator<char>(in)),{});
  const auto& q=*o.quality;
  if (std::atof(q.objects)!=1 || std::atof(q.reflections)!=1 ||
      std::atof(q.shadows)!=1 || std::atof(q.crowd)!=1)
    ApplyFactors(s,std::atof(q.objects),std::atof(q.reflections),std::atof(q.shadows),std::atof(q.crowd));
  std::cout<<s;
}
"""
def props(data):
    result={}
    for i,node in enumerate(ET.fromstring(data).iter()):
        for key,value in node.attrib.items():
            result[(i,node.tag,key)]=value
    return result
stock=props(settings.read_bytes())
with TemporaryDirectory() as td:
    exe=Path(td)/'world'
    subprocess.run(['g++','-I'+str(root),'-std=c++23','-O2','-x','c++','-','-o',str(exe)],
                   input=driver,text=True,check=True)
    for preset,objs,refs,shadows,crowd in [('balanced',.75,.5,.7,.5),('performance',1,1,1,1),('original',1,1,1,1)]:
        data=subprocess.check_output([exe,preset,settings])
        if preset in ('original','performance'): assert data==settings.read_bytes()
        assert ET.fromstring(data).find('Performance').get('DynamicCubemap')=='1'
        after=props(data)
        assert after.keys()==stock.keys()
        changed={(k[1],k[2]):float(after[k]) for k in stock if after[k]!=stock[k]}
        expected={} if preset in ('original','performance') else {
          ('screenAreaDistances','mainScene'):350*objs,('screenAreaDistances','depth'):60*objs,
          ('ShadowEnds','InGameShadowEnd'):202*shadows,('ShadowEnds','TrackSegCamShadowEnd'):200*shadows,
          ('Performance','CrowdSize'):1024*crowd,('Crowds','SpriteDistance'):60*crowd,
          **{('Crowds','lod'+str(i)):v*crowd for i,v in enumerate([5,20,50,125])}}
        if preset=='balanced':
            expected.update({('Cubemap','MeshLimit'):150,('Cubemap','FarDistance'):100,
               ('Cubemap','MeshSizeThreshold'):.12,('screenAreaDistances','cubeMap'):35,
               ('screenAreaDistances','mirror'):4})
        assert set(expected)==set(changed),(preset,expected,changed)
        assert all(abs(changed[k]-v)<1e-5 for k,v in expected.items())
        print('PASS',preset, 'changed attributes',len(changed),'of',len(after))
assert sha256(settings.read_bytes()).digest()==before
print('PASS: source file unchanged, all three basenamed audio banks present')
