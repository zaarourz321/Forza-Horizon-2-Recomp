// Standalone desktop Vulkan regression for the actual in-game copy recorder.
// No ROM or game assets are read. Input patterns include NaNs and infinities.
#include <vulkan/vulkan.h>
#include <algorithm>
#include <array>
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <random>
#include <vector>
#include "shaders/fh2_copia_escala_spv.h"

#define CHECK(f) do { VkResult r_=(f);if(r_!=VK_SUCCESS){std::fprintf(stderr,"%d failed at %d\n",r_,__LINE__);std::abort();} } while(0)
#define REXCVAR_GET(x) true
#define REXLOG_INFO(...) ((void)0)
#define REXLOG_WARN(...) ((void)0)
struct Driver {
#define ENTRY(f) static constexpr auto f=::f
  ENTRY(vkCreatePipelineLayout);
  ENTRY(vkCreateShaderModule);
  ENTRY(vkCreateComputePipelines);
  ENTRY(vkDestroyShaderModule);
  ENTRY(vkDestroyPipeline);
  ENTRY(vkDestroyPipelineLayout);
  ENTRY(vkCmdPipelineBarrier);
  ENTRY(vkCmdBindDescriptorSets);
  ENTRY(vkCmdBindPipeline);
  ENTRY(vkCmdPushConstants);
  ENTRY(vkCmdDispatch);
#undef ENTRY
  VkPhysicalDevice gpu{};
  uint32_t maxSets=6;
  Driver* vulkan_instance(){return this;}
  Driver& functions(){return *this;}
  VkPhysicalDevice physical_device(){return gpu;}
  void vkGetPhysicalDeviceProperties(VkPhysicalDevice dev,VkPhysicalDeviceProperties* props) const {
    ::vkGetPhysicalDeviceProperties(dev,props);
    props->limits.maxBoundDescriptorSets=std::min(props->limits.maxBoundDescriptorSets,maxSets);
  }
};
struct Group {
  virtual void BeginReflectionLevel()=0;
  virtual void EndReflectionLevel()=0;
};
struct Imagen {
  VkImage imagen{};
  VkImageView vista{};
  VkFormat formato{};
  uint32_t ancho{},alto{};
  VkDeviceMemory mem{};
};
struct Test : Group {
  Driver dfn_{};
  Driver* dispositivo_=&dfn_;
  VkDevice device_{};
  VkCommandBuffer cmd{};
  VkCommandBuffer DirectWork(){return cmd;}
  VkDescriptorSetLayout fh2_escala_layout_{};
  VkPipelineLayout fh2_escala_pipeline_layout_{};
#include "fh2_reflections.inc"

  uint32_t memory(uint32_t bits,VkMemoryPropertyFlags need) {
    VkPhysicalDeviceMemoryProperties p;
    vkGetPhysicalDeviceMemoryProperties(dfn_.gpu,&p);
    for(uint32_t j=0;j<p.memoryTypeCount;++j)
      if((bits&(1u<<j)) && (p.memoryTypes[j].propertyFlags&need)==need) return j;
    std::abort();
  }
  VkDeviceMemory allocate(VkMemoryRequirements req,VkMemoryPropertyFlags need) {
    VkMemoryAllocateInfo a{VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO};
    a.allocationSize=req.size;
    a.memoryTypeIndex=memory(req.memoryTypeBits,need);
    VkDeviceMemory m;
    CHECK(vkAllocateMemory(device_,&a,nullptr,&m));
    return m;
  }
  Imagen image(bool atlas) {
    Imagen im{};
    im.ancho=atlas?960:128;im.alto=128;
    im.formato=atlas?VK_FORMAT_R16G16B16A16_SFLOAT:VK_FORMAT_A2B10G10R10_UNORM_PACK32;
    VkImageCreateInfo c{VK_STRUCTURE_TYPE_IMAGE_CREATE_INFO};
    c.imageType=VK_IMAGE_TYPE_2D;c.format=im.formato;c.mipLevels=c.arrayLayers=1;
    c.extent={im.ancho,im.alto,1};c.samples=VK_SAMPLE_COUNT_1_BIT;
    c.usage=VK_IMAGE_USAGE_TRANSFER_DST_BIT|(atlas?VK_IMAGE_USAGE_SAMPLED_BIT:
                     VK_IMAGE_USAGE_STORAGE_BIT|VK_IMAGE_USAGE_TRANSFER_SRC_BIT);
    CHECK(vkCreateImage(device_,&c,nullptr,&im.imagen));
    VkMemoryRequirements req;
    vkGetImageMemoryRequirements(device_,im.imagen,&req);
    im.mem=allocate(req,VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT);
    CHECK(vkBindImageMemory(device_,im.imagen,im.mem,0));
    VkImageViewCreateInfo view{VK_STRUCTURE_TYPE_IMAGE_VIEW_CREATE_INFO};
    view.image=im.imagen;view.viewType=VK_IMAGE_VIEW_TYPE_2D;view.format=im.formato;
    view.subresourceRange={VK_IMAGE_ASPECT_COLOR_BIT,0,1,0,1};
    CHECK(vkCreateImageView(device_,&view,nullptr,&im.vista));
    return im;
  }
  void destroy(Imagen& im) {
    vkDestroyImageView(device_,im.vista,nullptr);
    vkDestroyImage(device_,im.imagen,nullptr);
    vkFreeMemory(device_,im.mem,nullptr);
  }
  void run(VkPhysicalDevice gpu) {
    dfn_.gpu=gpu;
    VkPhysicalDeviceProperties props;vkGetPhysicalDeviceProperties(gpu,&props);
    uint32_t count=0;vkGetPhysicalDeviceQueueFamilyProperties(gpu,&count,nullptr);
    std::vector<VkQueueFamilyProperties> families(count);
    vkGetPhysicalDeviceQueueFamilyProperties(gpu,&count,families.data());
    uint32_t family=0;
    for(;family<count;++family) if((families[family].queueFlags&(VK_QUEUE_GRAPHICS_BIT|VK_QUEUE_COMPUTE_BIT))==
                                    (VK_QUEUE_GRAPHICS_BIT|VK_QUEUE_COMPUTE_BIT)) break;
    VkPhysicalDeviceFeatures avail{};vkGetPhysicalDeviceFeatures(gpu,&avail);
    if(family==count || !avail.shaderStorageImageExtendedFormats) return;
    std::printf("GPU %s\n",props.deviceName);
    float one=1;
    VkDeviceQueueCreateInfo q{VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO};
    q.queueFamilyIndex=family;q.queueCount=1;q.pQueuePriorities=&one;
    VkDeviceCreateInfo dc{VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO};
    dc.queueCreateInfoCount=1;dc.pQueueCreateInfos=&q;
    VkPhysicalDeviceFeatures needed{};
    needed.shaderStorageImageExtendedFormats=VK_TRUE;
    dc.pEnabledFeatures=&needed;
    CHECK(vkCreateDevice(gpu,&dc,nullptr,&device_));
    VkQueue queue;vkGetDeviceQueue(device_,family,0,&queue);
    VkCommandPoolCreateInfo pool{VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO};
    pool.queueFamilyIndex=family;pool.flags=VK_COMMAND_POOL_CREATE_RESET_COMMAND_BUFFER_BIT;
    VkCommandPool commands;
    CHECK(vkCreateCommandPool(device_,&pool,nullptr,&commands));
    VkCommandBufferAllocateInfo ca{VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO};
    ca.commandPool=commands;ca.level=VK_COMMAND_BUFFER_LEVEL_PRIMARY;ca.commandBufferCount=1;
    CHECK(vkAllocateCommandBuffers(device_,&ca,&cmd));
    VkDescriptorSetLayoutBinding bindings[]={{0,VK_DESCRIPTOR_TYPE_SAMPLED_IMAGE,1,VK_SHADER_STAGE_COMPUTE_BIT,nullptr},
      {1,VK_DESCRIPTOR_TYPE_STORAGE_IMAGE,1,VK_SHADER_STAGE_COMPUTE_BIT,nullptr}};
    VkDescriptorSetLayoutCreateInfo lc{VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO};
    lc.bindingCount=2;lc.pBindings=bindings;
    CHECK(vkCreateDescriptorSetLayout(device_,&lc,nullptr,&fh2_escala_layout_));
    VkPushConstantRange range{VK_SHADER_STAGE_COMPUTE_BIT,0,32};
    VkPipelineLayoutCreateInfo pl{VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO};
    pl.setLayoutCount=1;pl.pSetLayouts=&fh2_escala_layout_;
    pl.pushConstantRangeCount=1;pl.pPushConstantRanges=&range;
    CHECK(vkCreatePipelineLayout(device_,&pl,nullptr,&fh2_escala_pipeline_layout_));
    VkShaderModuleCreateInfo sm{VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO};
    sm.codeSize=sizeof(kFh2CopiaEscala_rgb10_a2);sm.pCode=kFh2CopiaEscala_rgb10_a2;
    VkShaderModule module;
    CHECK(vkCreateShaderModule(device_,&sm,nullptr,&module));
    VkComputePipelineCreateInfo pc{VK_STRUCTURE_TYPE_COMPUTE_PIPELINE_CREATE_INFO};
    pc.stage.sType=VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO;
    pc.stage.stage=VK_SHADER_STAGE_COMPUTE_BIT;pc.stage.module=module;pc.stage.pName="main";
    pc.layout=fh2_escala_pipeline_layout_;
    VkPipeline original;
    CHECK(vkCreateComputePipelines(device_,VK_NULL_HANDLE,1,&pc,nullptr,&original));
    vkDestroyShaderModule(device_,module,nullptr);

    VkDescriptorPoolSize sizes[]={{VK_DESCRIPTOR_TYPE_SAMPLED_IMAGE,12},{VK_DESCRIPTOR_TYPE_STORAGE_IMAGE,12}};
    VkDescriptorPoolCreateInfo di{VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO};
    di.maxSets=12;di.poolSizeCount=2;di.pPoolSizes=sizes;
    VkDescriptorPool dp;
    CHECK(vkCreateDescriptorPool(device_,&di,nullptr,&dp));
    Imagen atlas=image(true),dst[12]{};
    VkDescriptorSet sets[12]{};
    for(unsigned j=0;j<12;++j) {
      dst[j]=image(false);
      VkDescriptorSetAllocateInfo da{VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO};
      da.descriptorPool=dp;da.descriptorSetCount=1;da.pSetLayouts=&fh2_escala_layout_;
      CHECK(vkAllocateDescriptorSets(device_,&da,&sets[j]));
      VkDescriptorImageInfo images[]={{VK_NULL_HANDLE,atlas.vista,VK_IMAGE_LAYOUT_GENERAL},
                                      {VK_NULL_HANDLE,dst[j].vista,VK_IMAGE_LAYOUT_GENERAL}};
      for(unsigned slot=0;slot<2;++slot) {
        VkWriteDescriptorSet w{VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET};
        w.dstSet=sets[j];w.dstBinding=slot;w.descriptorCount=1;
        w.descriptorType=bindings[slot].descriptorType;w.pImageInfo=&images[slot];
        vkUpdateDescriptorSets(device_,1,&w,0,nullptr);
      }
    }
    constexpr unsigned plane=128*128*4,input=960*128*8;
    VkBufferCreateInfo bc{VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO};
    bc.size=input+12*plane;bc.usage=VK_BUFFER_USAGE_TRANSFER_SRC_BIT|VK_BUFFER_USAGE_TRANSFER_DST_BIT;
    VkBuffer io;
    CHECK(vkCreateBuffer(device_,&bc,nullptr,&io));
    VkMemoryRequirements req;vkGetBufferMemoryRequirements(device_,io,&req);
    auto m=allocate(req,VK_MEMORY_PROPERTY_HOST_COHERENT_BIT|VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT);
    CHECK(vkBindBufferMemory(device_,io,m,0));
    void* ptr;
    CHECK(vkMapMemory(device_,m,0,VK_WHOLE_SIZE,0,&ptr));
    auto bytes=static_cast<uint8_t*>(ptr);
    std::mt19937 rnd(781);
    bool first=true;
    unsigned compared=0;
    for(unsigned cap:{6u,3u}) {
      dfn_.maxSets=cap;
      InitReflection();
      assert(reflection_.size>0);
      for(int level=0;level<10;++level) {
        for(unsigned i=0;i<input/2;++i) static_cast<uint16_t*>(ptr)[i]=uint16_t(rnd());
        VkCommandBufferBeginInfo b{VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};
        CHECK(vkBeginCommandBuffer(cmd,&b));
        auto begin=[&](VkImage image) {
          if(!first)return;
          VkImageMemoryBarrier im{VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER};
          im.image=image;im.newLayout=VK_IMAGE_LAYOUT_GENERAL;im.dstAccessMask=VK_ACCESS_TRANSFER_WRITE_BIT;
          im.srcQueueFamilyIndex=im.dstQueueFamilyIndex=VK_QUEUE_FAMILY_IGNORED;
          im.subresourceRange={VK_IMAGE_ASPECT_COLOR_BIT,0,1,0,1};
          vkCmdPipelineBarrier(cmd,VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT,VK_PIPELINE_STAGE_TRANSFER_BIT,
                               0,0,nullptr,0,nullptr,1,&im);
        };
        begin(atlas.imagen);
        VkBufferImageCopy bi{};bi.imageExtent={960,128,1};bi.imageSubresource={VK_IMAGE_ASPECT_COLOR_BIT,0,0,1};
        vkCmdCopyBufferToImage(cmd,io,atlas.imagen,VK_IMAGE_LAYOUT_GENERAL,1,&bi);
        VkClearColorValue clear{{0.25f,0.75f,0.5f,1.0f}};
        VkImageSubresourceRange full{VK_IMAGE_ASPECT_COLOR_BIT,0,1,0,1};
        for(auto& im:dst) {
          begin(im.imagen);
          vkCmdClearColorImage(cmd,im.imagen,VK_IMAGE_LAYOUT_GENERAL,&clear,1,&full);
        }
        first=false;

        unsigned faces=level==8?5:6;
        auto request=[&](unsigned j){
          int y=level<=7?128>>level:61;
          return ReflectionParams{int(j)*160,0,0,0,std::max(y,8),y,
              level==9&&j==1?0.25f:0.0625f,31.875f};
        };
        for(unsigned j=0;j<faces;++j)
          DispatchScale(original,fh2_escala_pipeline_layout_,sets+j,request(j),1);
        BeginReflectionLevel();
        for(unsigned j=0;j<faces;++j) {
          const auto p=request(j);
          if(!QueueReflection(atlas,dst[6+j],original,sets[6+j],p)) {
            FlushReflection();
            DispatchScale(original,fh2_escala_pipeline_layout_,sets+6+j,p,1);
          }
        }
        EndReflectionLevel();
        assert(!reflection_.count);
        for(unsigned j=0;j<12;++j) {
          bi.bufferOffset=input+plane*j;bi.imageExtent={128,128,1};
          vkCmdCopyImageToBuffer(cmd,dst[j].imagen,VK_IMAGE_LAYOUT_GENERAL,io,1,&bi);
        }
        VkMemoryBarrier bar{VK_STRUCTURE_TYPE_MEMORY_BARRIER};
        bar.srcAccessMask=VK_ACCESS_TRANSFER_WRITE_BIT;bar.dstAccessMask=VK_ACCESS_HOST_READ_BIT;
        vkCmdPipelineBarrier(cmd,VK_PIPELINE_STAGE_TRANSFER_BIT,VK_PIPELINE_STAGE_HOST_BIT,0,
                             1,&bar,0,nullptr,0,nullptr);
        CHECK(vkEndCommandBuffer(cmd));
        VkSubmitInfo submit{VK_STRUCTURE_TYPE_SUBMIT_INFO};
        submit.commandBufferCount=1;submit.pCommandBuffers=&cmd;
        CHECK(vkQueueSubmit(queue,1,&submit,VK_NULL_HANDLE));
        CHECK(vkQueueWaitIdle(queue));
        assert(std::memcmp(bytes+input,bytes+input+6*plane,6*plane)==0);
        compared+=6*plane/4;
      }
      assert(reflection_.submitted>0 && reflection_.fallback>0);
      std::printf("width %u, groups %llu, partial/mismatch copies %llu\n",reflection_.size,
             (unsigned long long)reflection_.submitted,(unsigned long long)reflection_.fallback);
      DestroyReflection();
    }
    std::printf("equal RGBA pixels including guard area: %u\n",compared);
    vkUnmapMemory(device_,m);vkDestroyBuffer(device_,io,nullptr);vkFreeMemory(device_,m,nullptr);
    vkDestroyDescriptorPool(device_,dp,nullptr);
    destroy(atlas);
    for(auto& im:dst)destroy(im);
    vkDestroyPipeline(device_,original,nullptr);
    vkDestroyPipelineLayout(device_,fh2_escala_pipeline_layout_,nullptr);
    vkDestroyDescriptorSetLayout(device_,fh2_escala_layout_,nullptr);
    vkDestroyCommandPool(device_,commands,nullptr);
    vkDestroyDevice(device_,nullptr);
  }
};
int main(){
  VkApplicationInfo app{VK_STRUCTURE_TYPE_APPLICATION_INFO};
  app.apiVersion=VK_API_VERSION_1_1;
  VkInstanceCreateInfo i{VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO};i.pApplicationInfo=&app;
  VkInstance instance;
  CHECK(vkCreateInstance(&i,nullptr,&instance));
  uint32_t count=0;
  CHECK(vkEnumeratePhysicalDevices(instance,&count,nullptr));
  assert(count);
  std::vector<VkPhysicalDevice> list(count);
  CHECK(vkEnumeratePhysicalDevices(instance,&count,list.data()));
  for(auto d:list)Test{}.run(d);
  vkDestroyInstance(instance,nullptr);
}
