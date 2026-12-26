#!/bin/bash
set -e
cd /job
mkdir -p /out/licenses
cp /arm/{THIRD_PARTY_NOTICES.md,LICENSE} /out/licenses
cp /proj/switch2/runtime/{Roboto-Apache-2.0.txt,SMAA-LICENSE.txt} /out/licenses
cp sdk/LICENSE /out/licenses/ReXGlue.txt
cp -r /opt/devkitpro/libounce/licenses/* /opt/devkitpro/portlibs/switch2/share/licenses/ouncevk /out/licenses
cp sdk/src/ui/shaders/LICENSE-SGSR.txt /proj/switch2/runtime/GraphicsNotices.txt /out/licenses
cd sdk/thirdparty
cp --parents zerofg/LICENSE /out/licenses
cp --parents libmspack/libmspack/COPYING.LIB /out/licenses
for f in {aes_128,tomlplusplus,xxHash,spirv-tools,fmt,spirv-headers,simde,spdlog,utfcpp,vulkan-memory-allocator,o1heap,imgui,FFmpeg,vulkan-headers,glslang,tiny-aes-c,libmspack/cabextract}/{LICENSE*,COPYING*,license.txt}; do
    if test -f "$f"; then cp --parents "$f" /out/licenses;fi
done
