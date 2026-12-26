// SMAA 1x Medium, before the display gamma ramp. Dispatch into slot-private
// images. All resources in a slot are retired by its existing output fence.
// Never use an image while it is also an attachment of the output pass.
struct SmaaTexture {
  VkImage image{};
  VkImageView view{};
  VkDeviceMemory memory{};
};
struct SmaaSlot {
  SmaaTexture planes[3]{};
  uint32_t width{},height{};
};
struct Smaa {
  SmaaSlot slots[kRanurasSalida]{};
  SmaaTexture table[2]{};
  VkDescriptorSet descriptors[kRanurasSalida*3]{};
  VkDescriptorSetLayout setLayout{};
  VkDescriptorPool pool{};
  VkPipelineLayout layout{};
  VkPipeline pipelines[3]{};
  VkBuffer upload{};
  VkDeviceMemory source{};
  VkSampler sampler{};
  bool tried{},ready{},loaded{};
} smaa_;
bool useSmaa_=REXCVAR_GET(fh2_smaa);
void SmaaFree(SmaaTexture& tex) {
  if(tex.view)dfn_.vkDestroyImageView(device_,tex.view,nullptr);
  if(tex.image)dfn_.vkDestroyImage(device_,tex.image,nullptr);
  if(tex.memory)dfn_.vkFreeMemory(device_,tex.memory,nullptr);
  tex={};
}
void SmaaFreeAll(){
  auto& a=smaa_;
  for(auto pipeline:a.pipelines)if(pipeline)dfn_.vkDestroyPipeline(device_,pipeline,nullptr);
  if(a.layout)dfn_.vkDestroyPipelineLayout(device_,a.layout,nullptr);
  if(a.pool)dfn_.vkDestroyDescriptorPool(device_,a.pool,nullptr);
  if(a.setLayout)dfn_.vkDestroyDescriptorSetLayout(device_,a.setLayout,nullptr);
  if(a.sampler)dfn_.vkDestroySampler(device_,a.sampler,nullptr);
  if(a.upload)dfn_.vkDestroyBuffer(device_,a.upload,nullptr);
  if(a.source)dfn_.vkFreeMemory(device_,a.source,nullptr);
  for(auto& slot:a.slots)for(auto& image:slot.planes)SmaaFree(image);
  for(auto& tab:a.table)SmaaFree(tab);
  a={};
}
bool SmaaCreate(SmaaTexture& tex,VkFormat format,uint32_t w,uint32_t h,bool storage){
  VkImageCreateInfo img{VK_STRUCTURE_TYPE_IMAGE_CREATE_INFO};
  img.imageType=VK_IMAGE_TYPE_2D;
  img.format=format;img.extent={w,h,1};img.mipLevels=img.arrayLayers=1;
  img.samples=VK_SAMPLE_COUNT_1_BIT;
  img.tiling=VK_IMAGE_TILING_OPTIMAL;
  img.usage=VK_IMAGE_USAGE_SAMPLED_BIT|(storage?VK_IMAGE_USAGE_STORAGE_BIT:VK_IMAGE_USAGE_TRANSFER_DST_BIT);
  if(!rex::ui::vulkan::util::CreateDedicatedAllocationImage(dispositivo_,img,
       rex::ui::vulkan::util::MemoryPurpose::kDeviceLocal,tex.image,tex.memory))return false;
  VkImageViewCreateInfo view{VK_STRUCTURE_TYPE_IMAGE_VIEW_CREATE_INFO};
  view.image=tex.image;view.viewType=VK_IMAGE_VIEW_TYPE_2D;
  view.format=format;view.subresourceRange=kRangoColor;
  return dfn_.vkCreateImageView(device_,&view,nullptr,&tex.view)==VK_SUCCESS;
}
bool SmaaInit(){
  auto& a=smaa_;
  a.tried=true;
  const auto sampled=VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER;
  const auto storage=VK_DESCRIPTOR_TYPE_STORAGE_IMAGE;
  constexpr auto compute=VK_SHADER_STAGE_COMPUTE_BIT;
  VkDescriptorSetLayoutBinding bindings[4]{};
  for(unsigned i=0;i<4;++i)bindings[i]={i,i==3?storage:sampled,1,compute,nullptr};
  VkDescriptorSetLayoutCreateInfo desc{VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO};
  desc.bindingCount=4;desc.pBindings=bindings;
  if(dfn_.vkCreateDescriptorSetLayout(device_,&desc,nullptr,&a.setLayout))return false;
  VkPushConstantRange range{compute,0,16};
  VkPipelineLayoutCreateInfo pl{VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO};
  pl.setLayoutCount=1;pl.pSetLayouts=&a.setLayout;
  pl.pushConstantRangeCount=1;pl.pPushConstantRanges=&range;
  if(dfn_.vkCreatePipelineLayout(device_,&pl,nullptr,&a.layout))return false;
  constexpr unsigned sets=kRanurasSalida*3;
  VkDescriptorPoolSize sizes[2]={{sampled,sets*3},{storage,sets}};
  VkDescriptorPoolCreateInfo dp{VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO};
  dp.maxSets=sets;dp.poolSizeCount=2;dp.pPoolSizes=sizes;
  if(dfn_.vkCreateDescriptorPool(device_,&dp,nullptr,&a.pool))return false;
  std::array<VkDescriptorSetLayout,sets> layouts{};
  layouts.fill(a.setLayout);
  VkDescriptorSetAllocateInfo sa{VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO};
  sa.descriptorPool=a.pool;sa.descriptorSetCount=sets;sa.pSetLayouts=layouts.data();
  if(dfn_.vkAllocateDescriptorSets(device_,&sa,a.descriptors))return false;
  VkSamplerCreateInfo sp{VK_STRUCTURE_TYPE_SAMPLER_CREATE_INFO};
  sp.magFilter=sp.minFilter=VK_FILTER_LINEAR;
  sp.addressModeU=sp.addressModeV=sp.addressModeW=VK_SAMPLER_ADDRESS_MODE_CLAMP_TO_EDGE;
  if(dfn_.vkCreateSampler(device_,&sp,nullptr,&a.sampler))return false;
  auto make=[&](const auto& code,VkPipeline& out){
    VkShaderModuleCreateInfo mi{VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO};
    mi.codeSize=sizeof(code);mi.pCode=code;
    VkShaderModule module{};
    if(dfn_.vkCreateShaderModule(device_,&mi,nullptr,&module))return false;
    VkComputePipelineCreateInfo pipe{VK_STRUCTURE_TYPE_COMPUTE_PIPELINE_CREATE_INFO};
    pipe.stage.sType=VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO;
    pipe.stage.stage=compute;pipe.stage.module=module;pipe.stage.pName="main";
    pipe.layout=a.layout;
    auto rc=dfn_.vkCreateComputePipelines(device_,VK_NULL_HANDLE,1,&pipe,nullptr,&out);
    dfn_.vkDestroyShaderModule(device_,module,nullptr);
    return rc==VK_SUCCESS;
  };
  if(!make(fh2aa::edges,a.pipelines[0])||!make(fh2aa::weights,a.pipelines[1])||
     !make(fh2aa::blend,a.pipelines[2]))return false;
  if(!SmaaCreate(a.table[0],VK_FORMAT_R8G8_UNORM,160,560,false)||
     !SmaaCreate(a.table[1],VK_FORMAT_R8_UNORM,64,16,false))return false;
  constexpr size_t bytes=sizeof(fh2aa::area)+sizeof(fh2aa::search);
  void* mapped=nullptr;
  uint32_t type=0;
  if(!rex::ui::vulkan::util::CreateDedicatedAllocationBuffer(dispositivo_,bytes,VK_BUFFER_USAGE_TRANSFER_SRC_BIT,
       rex::ui::vulkan::util::MemoryPurpose::kUpload,a.upload,a.source,&type)||
       dfn_.vkMapMemory(device_,a.source,0,VK_WHOLE_SIZE,0,&mapped))return false;
  std::memcpy(mapped,fh2aa::area,sizeof(fh2aa::area));
  std::memcpy(static_cast<uint8_t*>(mapped)+sizeof(fh2aa::area),fh2aa::search,sizeof(fh2aa::search));
  rex::ui::vulkan::util::FlushMappedMemoryRange(dispositivo_,a.source,type);
  dfn_.vkUnmapMemory(device_,a.source);
  a.ready=true;
  return true;
}
VkImageView SmaaRun(unsigned slotIndex,VkImageView input,uint32_t w,uint32_t h){
  auto& a=smaa_;
  if(!a.tried&&!SmaaInit()){
    REXLOG_WARN("[SMAA] initialization unavailable, using original frame");
    SmaaFreeAll();useSmaa_=false;return input;
  }
  if(!a.ready||!input||!w||!h||w>1920||h>1080)return input;
  auto& slot=a.slots[slotIndex];
  if(w!=slot.width||h!=slot.height){
    for(auto& image:slot.planes)SmaaFree(image);
    for(auto& image:slot.planes){
      if(!SmaaCreate(image,VK_FORMAT_R8G8B8A8_UNORM,w,h,true)){
        REXLOG_WARN("[SMAA] workspace unavailable, using original frame");
        useSmaa_=false;return input;
      }
    }
    slot.width=w;slot.height=h;
  }
  VkCommandBuffer cmd=comandos_salida_[slotIndex];
  constexpr VkPipelineStageFlags compute=VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT;
  constexpr auto gen=VK_IMAGE_LAYOUT_GENERAL;
  auto start=[&](SmaaTexture& t,bool tab){
    VkImageMemoryBarrier b{VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER};
    b.image=t.image;b.subresourceRange=kRangoColor;
    b.srcQueueFamilyIndex=b.dstQueueFamilyIndex=VK_QUEUE_FAMILY_IGNORED;
    b.oldLayout=VK_IMAGE_LAYOUT_UNDEFINED;b.newLayout=gen;
    b.dstAccessMask=tab?VK_ACCESS_TRANSFER_WRITE_BIT:VK_ACCESS_SHADER_WRITE_BIT;
    dfn_.vkCmdPipelineBarrier(cmd,VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT,
                  tab?VkPipelineStageFlags(VK_PIPELINE_STAGE_TRANSFER_BIT):compute,0,0,nullptr,0,nullptr,1,&b);
  };
  auto fence=[&](VkPipelineStageFlags from,VkPipelineStageFlags to){
    VkMemoryBarrier b{VK_STRUCTURE_TYPE_MEMORY_BARRIER};
    b.srcAccessMask=VK_ACCESS_MEMORY_WRITE_BIT;b.dstAccessMask=VK_ACCESS_SHADER_READ_BIT;
    dfn_.vkCmdPipelineBarrier(cmd,from,to,0,1,&b,0,nullptr,0,nullptr);
  };
  if(!a.loaded){
    for(unsigned i=0;i<2;++i){
      start(a.table[i],true);
      VkBufferImageCopy op{};
      op.bufferOffset=i?sizeof(fh2aa::area):0;
      op.imageSubresource={VK_IMAGE_ASPECT_COLOR_BIT,0,0,1};
      op.imageExtent=i?VkExtent3D{64,16,1}:VkExtent3D{160,560,1};
      dfn_.vkCmdCopyBufferToImage(cmd,a.upload,a.table[i].image,gen,1,&op);
    }
    REXLOG_INFO("[SMAA] 1x Medium, luma / weights / neighbourhood, {}x{}",w,h);
    a.loaded=true;
  }
  for(auto& t:slot.planes)start(t,false);
  auto& v=slot.planes;
  const VkImageView views[3][4]={
    {input,input,input,v[0].view},
    {v[0].view,a.table[0].view,a.table[1].view,v[1].view},
    {input,v[1].view,v[1].view,v[2].view}
  };
  VkDescriptorImageInfo infos[12]{};
  VkWriteDescriptorSet writes[12]{};
  auto* sets=a.descriptors+slotIndex*3;
  for(unsigned i=0;i<12;i++){
    auto& d=writes[i];unsigned slot=i%4;
    d.sType=VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET;
    d.dstSet=sets[i/4];d.dstBinding=slot;d.descriptorCount=1;
    d.descriptorType=slot==3?VK_DESCRIPTOR_TYPE_STORAGE_IMAGE:VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER;
    infos[i]={slot==3?VK_NULL_HANDLE:a.sampler,views[i/4][slot],gen};
    d.pImageInfo=&infos[i];
  }
  dfn_.vkUpdateDescriptorSets(device_,12,writes,0,nullptr);
  const float params[]={1.f/w,1.f/h,float(w),float(h)};
  for(unsigned i=0;i<3;i++){
    fence(i?compute:VkPipelineStageFlags(VK_PIPELINE_STAGE_ALL_COMMANDS_BIT),compute);
    dfn_.vkCmdBindPipeline(cmd,VK_PIPELINE_BIND_POINT_COMPUTE,a.pipelines[i]);
    dfn_.vkCmdBindDescriptorSets(cmd,VK_PIPELINE_BIND_POINT_COMPUTE,a.layout,0,1,sets+i,0,nullptr);
    dfn_.vkCmdPushConstants(cmd,a.layout,VK_SHADER_STAGE_COMPUTE_BIT,0,16,params);
    dfn_.vkCmdDispatch(cmd,(w+7)/8,(h+7)/8,1);
  }
  fence(compute,VK_PIPELINE_STAGE_FRAGMENT_SHADER_BIT);
  return v[2].view;
}
