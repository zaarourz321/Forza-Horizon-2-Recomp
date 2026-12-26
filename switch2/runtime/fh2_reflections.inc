// Included in DestinosVulkan. The existing mip scheduler has already
// established that the six faces are independent, come from one atlas and
// have unique destination addresses. We additionally check the actual images,
// source rectangle, conversion, offsets and descriptor lifetimes. If a level
// is incomplete, replay its queued copies in order with the single-image
// kernel. Never reuse guest or stack pointers.
#include "fh2_reflections_spv.inc"
struct ReflectionParams {
  int32_t x, y, dx, dy, w, h;
  float scale, peak;
};
static_assert(sizeof(ReflectionParams)==32);
struct ReflectionBatch {
  VkPipeline pipeline{}, single{};
  VkPipelineLayout layout{};
  VkDescriptorSet sets[6]{};
  VkImage dst[6]{}, src{};
  ReflectionParams first{};
  unsigned size=0, count=0;
  bool active=false, attempted=false;
  uint64_t submitted=0, fallback=0;
} reflection_;

void BeginReflectionLevel() override {
  reflection_.active=REXCVAR_GET(fh2_group_reflections);
}
void EndReflectionLevel() override {
  FlushReflection();
}
void InitReflection() {
  auto& b=reflection_;
  if(b.attempted) return;
  b.attempted=true;
  VkPhysicalDeviceProperties physical{};
  dispositivo_->vulkan_instance()->functions().vkGetPhysicalDeviceProperties(
      dispositivo_->physical_device(), &physical);
  const auto& l=physical.limits;
  const unsigned cap=std::min({l.maxBoundDescriptorSets,l.maxPerStageDescriptorStorageImages,
      l.maxPerStageDescriptorSampledImages,l.maxDescriptorSetStorageImages,
      l.maxDescriptorSetSampledImages,l.maxPerStageResources/2,l.maxComputeWorkGroupCount[2]});
  if(cap<3) return;
  const unsigned n=cap>=6?6:3;
  // Binding 0 of the first set is the atlas. Each set's binding 1 is the
  // face already assigned to it by the normal resolver. No descriptor update.
  VkDescriptorSetLayout layouts[6];
  std::fill_n(layouts,n,fh2_escala_layout_);
  const VkPushConstantRange range{VK_SHADER_STAGE_COMPUTE_BIT,0,sizeof(ReflectionParams)};
  VkPipelineLayoutCreateInfo li{VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO};
  li.setLayoutCount=n;
  li.pSetLayouts=layouts;
  li.pushConstantRangeCount=1;
  li.pPushConstantRanges=&range;
  if(dfn_.vkCreatePipelineLayout(device_,&li,nullptr,&b.layout)!=VK_SUCCESS) {
    b.layout=VK_NULL_HANDLE;
    return;
  }
  VkShaderModuleCreateInfo mi{VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO};
  mi.pCode=n==6?reflection6:reflection3;
  mi.codeSize=n==6?sizeof(reflection6):sizeof(reflection3);
  VkShaderModule module{};
  if(dfn_.vkCreateShaderModule(device_,&mi,nullptr,&module)!=VK_SUCCESS) return;
  VkComputePipelineCreateInfo ci{VK_STRUCTURE_TYPE_COMPUTE_PIPELINE_CREATE_INFO};
  ci.stage.sType=VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO;
  ci.stage.stage=VK_SHADER_STAGE_COMPUTE_BIT;
  ci.stage.module=module;
  ci.stage.pName="main";
  ci.layout=b.layout;
  const auto rc=dfn_.vkCreateComputePipelines(device_,VK_NULL_HANDLE,1,&ci,nullptr,&b.pipeline);
  dfn_.vkDestroyShaderModule(device_,module,nullptr);
  if(rc!=VK_SUCCESS || !b.pipeline) {
    b.pipeline=VK_NULL_HANDLE;
    REXLOG_WARN("[FH2] reflection group pipeline unavailable {}, using individual copies",int(rc));
    return;
  }
  b.size=n;
  REXLOG_INFO("[FH2] reflection copy width {} (all six faces)",n);
}
void DestroyReflection() {
  auto& b=reflection_;
  if(b.pipeline) dfn_.vkDestroyPipeline(device_,b.pipeline,nullptr);
  if(b.layout) dfn_.vkDestroyPipelineLayout(device_,b.layout,nullptr);
  b={};
}
void DispatchScale(VkPipeline pipeline,VkPipelineLayout layout,const VkDescriptorSet* sets,
                   const ReflectionParams& c,unsigned faces) {
  VkCommandBuffer cmd=DirectWork();
  VkMemoryBarrier sync{VK_STRUCTURE_TYPE_MEMORY_BARRIER};
  sync.srcAccessMask=VK_ACCESS_COLOR_ATTACHMENT_WRITE_BIT|VK_ACCESS_TRANSFER_WRITE_BIT|VK_ACCESS_SHADER_WRITE_BIT;
  sync.dstAccessMask=VK_ACCESS_SHADER_READ_BIT|VK_ACCESS_SHADER_WRITE_BIT;
  constexpr auto prior=VK_PIPELINE_STAGE_COLOR_ATTACHMENT_OUTPUT_BIT | VK_PIPELINE_STAGE_TRANSFER_BIT |
      VK_PIPELINE_STAGE_FRAGMENT_SHADER_BIT | VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT |
      VK_PIPELINE_STAGE_VERTEX_SHADER_BIT;
  dfn_.vkCmdPipelineBarrier(cmd,prior,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,0,1,&sync,0,nullptr,0,nullptr);
  dfn_.vkCmdBindPipeline(cmd,VK_PIPELINE_BIND_POINT_COMPUTE,pipeline);
  dfn_.vkCmdBindDescriptorSets(cmd,VK_PIPELINE_BIND_POINT_COMPUTE,layout,0,faces,sets,0,nullptr);
  dfn_.vkCmdPushConstants(cmd,layout,VK_SHADER_STAGE_COMPUTE_BIT,0,sizeof(c),&c);
  dfn_.vkCmdDispatch(cmd,(unsigned(c.w)+7)/8,(unsigned(c.h)+7)/8,faces);
  sync.srcAccessMask=VK_ACCESS_SHADER_WRITE_BIT;
  sync.dstAccessMask=VK_ACCESS_SHADER_READ_BIT | VK_ACCESS_TRANSFER_READ_BIT | VK_ACCESS_TRANSFER_WRITE_BIT |
      VK_ACCESS_COLOR_ATTACHMENT_READ_BIT | VK_ACCESS_COLOR_ATTACHMENT_WRITE_BIT;
  dfn_.vkCmdPipelineBarrier(cmd,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,prior,0,1,&sync,0,nullptr,0,nullptr);
}
void FlushReflection() {
  auto& b=reflection_;
  b.active=false;
  if(!b.count) return;
  for(unsigned j=0;j<b.count;++j) {
    auto p=b.first;
    p.x+=160*int32_t(j);
    DispatchScale(b.single,fh2_escala_pipeline_layout_,&b.sets[j],p,1);
  }
  b.fallback+=b.count;
  b.count=0;
}
bool QueueReflection(const Imagen& src,const Imagen& dst,VkPipeline pipeline,VkDescriptorSet set,
                     const ReflectionParams& p) {
  auto& b=reflection_;
  if(!b.active || src.ancho!=960 || dst.formato!=VK_FORMAT_A2B10G10R10_UNORM_PACK32 ||
     !src.imagen || !dst.imagen || src.imagen==dst.imagen || p.x<0 || p.x%160 || p.y || p.dx || p.dy ||
     p.w<=0 || p.h<=0 || p.w>128 || p.h>128 || p.peak!=31.875f || p.scale!=0.0625f ||
     p.x+p.w>960 || uint32_t(p.h)>src.alto || uint32_t(p.w)>dst.ancho || uint32_t(p.h)>dst.alto)
    return false;
  if(!b.attempted) InitReflection();
  if(!b.size) return false;
  if(!b.count) {
    b.src=src.imagen;
    b.first=p;
    b.single=pipeline;
  } else if(b.src!=src.imagen || b.single!=pipeline || b.first.x+int32_t(b.count)*160!=p.x ||
            b.first.w!=p.w || b.first.h!=p.h) return false;
  for(unsigned j=0;j<b.count;++j) if(dst.imagen==b.dst[j]) return false;
  b.sets[b.count]=set;
  b.dst[b.count++]=dst.imagen;
  if(b.count==b.size) {
    DispatchScale(b.pipeline,b.layout,b.sets,b.first,b.size);
    b.count=0;
    if((++b.submitted&0xffff)==1)
      REXLOG_INFO("[FH2] reflection groups {}, faces {}, fallback {}",b.submitted,b.submitted*b.size,b.fallback);
  }
  return true;
}
