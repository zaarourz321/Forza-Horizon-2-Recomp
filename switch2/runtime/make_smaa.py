"""Bake MIT SMAA 2.8 for the Vulkan output. Takes the thirdparty/smaa directory
from HDErick/fh1-nx2 58db2195ff2f41296790b4e9361775b78e4989f4. See SMAA-LICENSE.txt.
No shader compiler is needed when using the generated header.
"""
from pathlib import Path
import sys
import re
import struct
import subprocess
import tempfile

source = Path(sys.argv[1])
header = Path(sys.argv[2]) if len(sys.argv)>2 else Path(__file__).with_name('fh2_smaa_spv.inc')
preamble = """
#version 450
#define SMAA_GLSL_3 1
#define SMAA_PRESET_MEDIUM 1
#define SMAA_RT_METRICS pc.metrics
layout(push_constant) uniform Scale { vec4 metrics; } pc;
layout(local_size_x=8,local_size_y=8) in;
layout(set=0,binding=0) uniform sampler2D src;
layout(set=0,binding=1) uniform sampler2D aux;
layout(set=0,binding=2) uniform sampler2D lut;
layout(set=0,binding=3,rgba8) writeonly uniform image2D dst;
vec4 samplePoint(sampler2D t,vec2 pos){
  ivec2 size=textureSize(t,0);
  return texelFetch(t,clamp(ivec2(floor(pos*vec2(size))),ivec2(0),size-1),0);
}
"""
smaa = (source/'SMAA.hlsl').read_text(encoding='latin-1')
assert smaa.count('discard;')==3
# No derivatives in a compute invocation. Non-edges must clear last frame's
# mask rather than discarding the write. Use the reference's point taps.
smaa=smaa.replace('discard;','return vec2(0.0);')
smaa=smaa.replace('SMAASampleLevelZeroPoint(tex, coord) textureLod(tex, coord, 0.0)',
                  'SMAASampleLevelZeroPoint(tex, coord) samplePoint(tex, coord)')
smaa=smaa.replace('SMAASamplePoint(tex, coord) texture(tex, coord)',
                  'SMAASamplePoint(tex, coord) samplePoint(tex, coord)')
smaa=smaa.replace('SMAASample(tex, coord) texture(tex, coord)',
                  'SMAASample(tex, coord) textureLod(tex, coord, 0.0)')
smaa=smaa.replace('SMAASampleOffset(tex, coord, offset) texture(tex, coord, offset)',
                  'SMAASampleOffset(tex, coord, offset) textureLodOffset(tex, coord, 0.0, offset)')
entry="""
void main(){
  ivec2 p=ivec2(gl_GlobalInvocationID.xy);
  if(any(greaterThanEqual(p,ivec2(pc.metrics.zw))))return;
  vec2 uv=(vec2(p)+.5)*pc.metrics.xy;
  vec4 o[3];vec2 pos;
  SELECT_PASS
  imageStore(dst,p,value);
}
"""
passes={
'edges':'''SMAAEdgeDetectionVS(uv,o);
  vec4 value=vec4(SMAALumaEdgeDetectionPS(uv,o,src),0.,0.);''',
'weights':'''SMAABlendingWeightCalculationVS(uv,pos,o);
  vec4 value=SMAABlendingWeightCalculationPS(uv,pos,o,src,aux,lut,vec4(0.));''',
'blend':'''SMAANeighborhoodBlendingVS(uv,o[0]);
  vec4 value=SMAANeighborhoodBlendingPS(uv,o[0],src,aux);'''
}

def emit(name,data):
    assert len(data)%4==0
    words=[n for (n,) in struct.iter_unpack('<I',data)]
    yield 'static constexpr uint32_t '+name+'[]={\n'
    for n in range(0,len(words),12):
        yield ''.join('0x%Xu,'%v if v else '0,' for v in words[n:n+12])+'\n'
    yield '};\n'

out=['// MIT SMAA 2.8, see SMAA-LICENSE.txt. Generated with make_smaa.py.\n',
     '#pragma once\n#include <cstdint>\nnamespace fh2aa {\n']
with tempfile.TemporaryDirectory() as folder:
    for kind,body in passes.items():
        p=Path(folder)/(kind+'.comp')
        p.write_text(preamble+smaa+'\n'+entry.replace('SELECT_PASS',body))
        b=p.with_suffix('.spv')
        subprocess.run(['glslangValidator','--target-env','vulkan1.1','-Os',p,'-o',b],check=True)
        subprocess.run(['spirv-val','--target-env','vulkan1.1',b],check=True)
        out.extend(emit(kind,b.read_bytes()))
for name,size in [('Area',160*560*2),('Search',64*16)]:
    text=(source/(name+'Tex.h')).read_text(encoding='latin-1').split('Bytes[] = {',1)[1].split('};',1)[0]
    data=bytes(int(h,16) for h in re.findall(r'0x(..)',text))
    assert len(data)==size
    out.extend(emit(name.lower(),data))
out.append('}\n')
header.write_bytes(''.join(out).encode('ascii'))
print(header,header.stat().st_size)
