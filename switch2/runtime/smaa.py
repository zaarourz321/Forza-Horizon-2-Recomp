"""Three-pass SMAA in the existing native Vulkan output command buffer."""
from uniforms import apply

def targets(s):
    # The input must be a complete resolved image with true texture extents.
    # Compose in scene resolution, before the original gamma ramp and UI.
    return apply(s,
        ('#include "nfsmw_nativo_destinos.h"', '#include "nfsmw_nativo_destinos.h"\n#include "fh2_smaa_spv.inc"'),
        ('REXCVAR_DEFINE_INT32(fh2_nativo_escala,','''REXCVAR_DEFINE_BOOL(fh2_smaa, false, "FH2", "SMAA 1x Medium on the resolved frame")
    .lifecycle(rex::cvar::Lifecycle::kInitOnly);
REXCVAR_DEFINE_INT32(fh2_nativo_escala,'''),
        ('  ~DestinosVulkan() override {\n    WaitDraws();\n    EsperarGpu();',
         '  ~DestinosVulkan() override {\n    WaitDraws();\n    EsperarGpu();\n    SmaaFreeAll();'),
        ('rampa_gamma_ && !nfsmw::ajustes::AntialiasingFxaa() &&',
          'rampa_gamma_ && !useSmaa_ && !nfsmw::ajustes::AntialiasingFxaa() &&'),
        ('  bool PintarSalida(VulkanPresenter::VulkanGuestOutputRefreshContext& contexto, Imagen& origen,',
         '''#include "fh2_smaa.inc"
  bool PintarSalida(VulkanPresenter::VulkanGuestOutputRefreshContext& contexto, Imagen& origen,'''),
        ('''    if (dfn_.vkBeginCommandBuffer(comandos_salida_[s], &inicio) != VK_SUCCESS) {
      return false;
    }
    VkRenderPassBeginInfo pase{};''',
         '''    if (dfn_.vkBeginCommandBuffer(comandos_salida_[s], &inicio) != VK_SUCCESS) {
      return false;
    }
    if(useSmaa_ && !desde_destino && origen.ancho==ancho && origen.alto==alto){
      info_imagen.imageView=SmaaRun(s,origen.vista,ancho,alto);
      if(info_imagen.imageView!=origen.vista)dfn_.vkUpdateDescriptorSets(device_,1,&escritura,0,nullptr);
    }
    VkRenderPassBeginInfo pase{};'''))
