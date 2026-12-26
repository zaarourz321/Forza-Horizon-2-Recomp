// Offline smoke test of the SDK translator. No display or command queues.
#include <rex/graphics/pipeline/shader/spirv.h>
#include <rex/string/buffer.h>
#include <fstream>
#include <iostream>
namespace gx=rex::graphics;
int main(){
  gx::SpirvShaderTranslator translator(gx::SpirvShaderTranslator::Features(false),false,false,false);
  std::string path;
  while(std::cin>>path){
    std::ifstream src(path,std::ios::binary|std::ios::ate);
    size_t count=size_t(src.tellg())/4;
    if(!count || count>65536) return 2;
    std::vector<uint32_t> raw(count);
    src.seekg(0);
    src.read(reinterpret_cast<char*>(raw.data()),count*4);
    const bool vertex=path.find("/v_")!=std::string::npos;
    gx::SpirvShader shader(vertex?gx::xenos::ShaderType::kVertex:gx::xenos::ShaderType::kPixel,0,raw.data(),count);
    rex::string::StringBuffer dis;
    shader.AnalyzeUcode(dis);
    auto regs=shader.GetDynamicAddressableRegisterCount(63);
    auto* tx=shader.GetOrCreateTranslation(vertex?translator.GetDefaultVertexShaderModification(regs):translator.GetDefaultPixelShaderModification(regs));
    if(!translator.TranslateAnalyzedShader(*tx)) {std::cerr<<"Failed "<<path<<std::endl;continue;}
    const auto& bin=tx->translated_binary();
    std::ofstream dst(path+".spv",std::ios::binary);
    dst.write(reinterpret_cast<const char*>(bin.data()),bin.size());
  }
}
