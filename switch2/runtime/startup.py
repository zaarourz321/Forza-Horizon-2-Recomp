"""Ounce startup fixes on top of the pinned 0.3.0 SDK. Apply before compiling."""
from pathlib import Path
root=Path('sdk/src')
def edit(file,changes,trace=False):
    p=root/file
    s=p.read_text()
    for a,b in changes:
        if s.count(a)!=1: raise ValueError((file,a,s.count(a)))
        s=s.replace(a,b)
    if trace:
        s='extern "C" void FH2BootEvent(const char*);\nextern "C" void FH2BootStatus(const char*,unsigned);\n'+s
    p.write_text(s)

# Preserve the guest return PC and object alongside the native stack trace.
edit('system/function_dispatcher.cpp',[
 ('  REX_FATAL("Call to invalid or unregistered function at guest address 0x{:08X}",',
  '''  FH2BootStatus("Invalid guest callback", ctx.last_indirect_target);
  FH2BootStatus("Guest return PC", static_cast<uint32_t>(ctx.lr));
  FH2BootStatus("Guest r3", ctx.r3.u32);
  FH2BootStatus("Guest stack", ctx.r1.u32);
  REX_FATAL("Call to invalid or unregistered function at guest address 0x{:08X}",''')],True)

# No Switch 1 sampling thread before main or interception of the Ounce display calls.
edit('ui/switch_perf.cpp',[('__attribute__((constructor(102))) void StartProfiler()', '[[maybe_unused]] static void StartProfiler()')])
edit('core/timer_queue.cpp',[
 ('rex::thread::TimerQueue timer_queue_;','static TimerQueue& Timers() { static TimerQueue q; return q; }'),
 ('return timer_queue_.QueueTimer(std::make_shared<WaitItem>(', 'auto& timer_queue_ = Timers();\n  return timer_queue_.QueueTimer(std::make_shared<WaitItem>('),
 ('return timer_queue_.QueueTimer(\n','auto& timer_queue_ = Timers();\n  return timer_queue_.QueueTimer(\n')])
edit('ui/switch_crash_hooks.c',[
 ('    RexSwitchInitLogDir();','''    FILE* boot=fopen("sdmc:/switch/FH2/boot.log","w");
    if (boot) {
        fprintf(boot,"Ounce FH2 0.4.8 - constructors\\nHeap override %llu MiB, own handle %s\\n",
           (unsigned long long)(envHasHeapOverride()?envGetHeapOverrideSize()>>20:0),
           envGetOwnProcessHandle()!=INVALID_HANDLE?"yes":"no");
        fclose(boot);
    }
    RexSwitchInitLogDir();'''),
 ('    atexit(RexSwitchExitHook);','    /* An ordinary exit is not an abort. */')])
edit('ui/windowed_app_main_switch.cpp',[
 ('  auto remaining = rex::cvar::Init(argc, argv);','''  FH2BootEvent("Entered main");
  auto remaining = rex::cvar::Init(argc, argv);'''),
 ('    const bool initialized = app->OnInitialize();','''    bool initialized = false;
    try {
      initialized = app->OnInitialize();
    } catch (const std::exception& e) {
      FH2BootEvent("Startup exception");
      FH2BootEvent(e.what());
    }
    FH2BootEvent(initialized?"Starting UI loop":"Startup failed");'''),
 ('    app->InvokeOnDestroy();','''    FH2BootEvent("Tearing down");
    app->InvokeOnDestroy();
    FH2BootEvent("Teardown complete");''')],True)
edit('ui/rex_app.cpp',[
 ('  window_->Open();','''  if (!window_->Open() || !window_->HasActualState()) {
    FH2BootEvent("NWindow open failed");
    return false;
  }
  FH2BootEvent("NWindow ready");'''),
 ('    auto* provider = graphics_system->provider();','''    FH2BootEvent("Attaching game presenter");
    window_->SetPresenter(presenter);
    FH2BootEvent("Game presenter attached");
    auto* provider = graphics_system->provider();'''),
 ('    window_->SetPresenter(presenter);\n  } else if (!graphics_system)', '    FH2BootEvent("Display ready");\n  } else if (!graphics_system)'),
 ('      immediate_drawer_ = provider->CreateImmediateDrawer();','''      FH2BootEvent("Creating dialog renderer");
      immediate_drawer_ = provider->CreateImmediateDrawer();'''),
 ('        SetupOverlays(presenter, immediate_drawer_.get());','''        FH2BootEvent("Preparing dialogs");
        SetupOverlays(presenter, immediate_drawer_.get());'''),
 ('  auto status = runtime_->Setup(ppc_info_, std::move(config_));','''  FH2BootEvent("Runtime setup");
  auto status = runtime_->Setup(ppc_info_, std::move(config_));
  FH2BootStatus("Setup result",status);'''),
 ('  status = runtime_->LoadXexImage(xex_image);','''  FH2BootEvent("Loading default.xex");
  status = runtime_->LoadXexImage(xex_image);
  FH2BootStatus("Load result",status);''')],True)
# Runtime::Setup consumes config_.graphics and can destroy it on any error.
# FH2 has no UI wizard. Bind the Window and drawer only after ownership is settled.
file='ui/rex_app.cpp'
s=(root/file).read_text()
i=s.index('  auto* graphics_system = config_.graphics.get();')
j=s.index('\n  return true;\n}',i)
bind=s[i:j]
target='  if (window_ && runtime_->input_system()) {'
edit(file,[
 (bind,''),
 ('''  // Window and ImGui drawer already exist from SetupPresentation; publish them
  // to the runtime before Setup so hooks and native rendering see them.''',
  '  // The window is live. Delay attachment until the renderer survives startup.'),
 ('''  if (imgui_drawer_) {
    runtime_->set_imgui_drawer(imgui_drawer_.get());
  }''',''),
 (target, bind.replace('config_.graphics.get()', 'runtime_->graphics_system()')+
   '\n  runtime_->set_imgui_drawer(imgui_drawer_.get());\n\n'+target),
 ('  if (config_.graphics) {\n    X_STATUS status = config_.graphics->SetupPresentation(&app_context());',
  '''  if (config_.graphics) {
    FH2BootEvent("Creating Vulkan device and presenter");
    X_STATUS status = config_.graphics->SetupPresentation(&app_context());
    FH2BootStatus("Graphics initialization result", status);''')])

# Never proceed to the unconditional XEX header write on an unsuccessful allocation.
file='system/xmemory.cpp'
s=(root/file).read_text()
guards=[('v00000000.AllocFixed(0x00000000','zero page'),
        ('physical.AllocFixed(0x1FFF0000','upper physical reservation'),
        ('vC0000000.AllocFixed(0xC0000000','GPU writeback'),
        ('vA0000000.Alloc(0x340000','physical reservation'),
        ('v80000000.Alloc(0x40000,','XEX header')]
changes=[('bool Memory::Initialize() {','''bool Memory::Initialize() {
  auto allocation_failure = [](const char* name) {
    FH2BootEvent("Guest allocation failed");
    FH2BootEvent(name);
    FH2BootStatus("Last memory result", RexGmLastResult());
    return false;
  };''')]
for token,label in guards:
    i=s.index('  heaps_.'+token)
    expr=s[i+2:s.index(';',i)]
    changes.append(('  '+expr+';', '  if (!'+expr+') return allocation_failure("'+label+'");'))
changes.extend([
 ('  uint32_t value_to_write = rex::byte_swap(uint32_t(0x2a6e3f38));',
  '''  if (unknown_xex_range != 0x80000000) return allocation_failure("Unexpected XEX base");
  uint32_t value_to_write = rex::byte_swap(uint32_t(0x2a6e3f38));'''),
 ('  // Prepare virtual heaps.', '  FH2BootEvent("Guest views mapped");\n  // Prepare virtual heaps.'),
 ('  // Install MMIO handler for physical address translation and MMIO ranges',
  '  FH2BootEvent("Starting MMIO");\n  // Install MMIO handler for physical address translation and MMIO ranges')])
edit(file,changes,True)
p=root/file
p.write_text('#include "../core/guest_memory_switch.h"\n'+p.read_text())

# Keep game prompts available. The widget atlas uses embedded data. Upload only when needed.
edit('ui/imgui_drawer.cpp',[
 ('  bool extra_font_loaded = false;', '#if !REX_PLATFORM_SWITCH\n  bool extra_font_loaded = false;'),
 ('  for (ImFontConfig& source : io.Fonts->Sources) {\n    ImFontAtlasFontDestroySourceData(io.Fonts, &source);\n  }','  // Keep embedded font data owned by ImGui for the life of the atlas.'),
 ('#if REX_PLATFORM_WIN32\n  // TODO(benvanik): jp font', '#endif\n#if REX_PLATFORM_WIN32\n  // TODO(benvanik): jp font'),
 ('  if (immediate_drawer_ && presenter_) {\n    SetupFontTexture();\n  }','  // Draw() uploads the font texture on demand after the surface is ready.'),
 ('  io.Fonts->TexID = reinterpret_cast<ImTextureID>(font_texture_.get());','''  if (!font_texture_) {
    FH2BootEvent("Dialog texture upload failed");
    return;
  }
  io.Fonts->TexID = reinterpret_cast<ImTextureID>(font_texture_.get());'''),
 ('  SetupFontTexture();\n\n  if (dialogs_.empty()) {','  if (dialogs_.empty()) return;\n  SetupFontTexture();\n\n  if (!font_texture_) {')],True)
def stage(token,label):
    return (token,'  FH2BootEvent("'+label+'");\n'+token)
edit('system/runtime.cpp',[
 stage('  memory_ = std::make_unique<memory::Memory>();','Allocating guest memory'),
 stage('  export_resolver_ = std::make_unique<runtime::ExportResolver>();','Guest memory ready'),
 stage('  kernel_state_ = std::make_unique<system::KernelState>(this);','Starting kernel'),
 stage('  if (config.input_factory) {','Starting input'),
 stage('  if (config.audio_factory) {','Starting audio'),
 stage('  if (!SetupVfs()) {','Mounting game files'),
 stage('  if (config.graphics) {','Starting Xenos command processor'),
 stage('  codegen_flags_ = image_info.codegen_flags;','Registering game functions')],True)

edit('ui/vulkan/vulkan_presenter.cpp',[
 ('        Result dimensions_result =', '''        if (!vi_surface.window() || !nwindowIsValid(vi_surface.window()) ||
            !ifn.vkCreateViSurfaceNN) {
          FH2BootEvent("VI window or surface extension unavailable");
          return SurfacePaintConnectResult::kFailureSurfaceUnusable;
        }
        FH2BootEvent("Configuring VI window");
        Result dimensions_result ='''),
 ('        VkViSurfaceCreateInfoNN surface_create_info;', '''        FH2BootStatus("VI dimensions result", dimensions_result);
        VkViSurfaceCreateInfoNN surface_create_info;'''),
 ('        vulkan_surface_create_result = ifn.vkCreateViSurfaceNN(\n            instance, &surface_create_info, nullptr, &paint_context_.vulkan_surface);',
  '''        vulkan_surface_create_result = ifn.vkCreateViSurfaceNN(
            instance, &surface_create_info, nullptr, &paint_context_.vulkan_surface);
        FH2BootStatus("VI surface result", vulkan_surface_create_result);'''),
 ('''#if REX_PLATFORM_SWITCH
  // The VI surface reports the NWindow's current dimensions as both the
  // minimum and the maximum, so clamping would pin a resize to the old size.
  // Measured on console (vimodo): creating the new swapchain at the requested
  // size with oldSwapchain succeeds and the WSI resizes the NWindow itself.
  image_extent.width = std::min(width, max_framebuffer_extent.width);
  image_extent.height = std::min(height, max_framebuffer_extent.height);''', '''#if REX_PLATFORM_SWITCH
  image_extent = surface_capabilities.currentExtent;
  if (image_extent.width == UINT32_MAX || image_extent.height == UINT32_MAX) {
    image_extent.width = std::clamp(width, surface_capabilities.minImageExtent.width,
                                    surface_capabilities.maxImageExtent.width);
    image_extent.height = std::clamp(height, surface_capabilities.minImageExtent.height,
                                     surface_capabilities.maxImageExtent.height);
  }'''),
 ('std::max(kSubmissionCount + 1, surface_capabilities.minImageCount);','surface_capabilities.minImageCount;'),
 ('          : VK_SURFACE_TRANSFORM_INHERIT_BIT_KHR;', '          : surface_capabilities.currentTransform;'),
 ('  const VkResult create_result =\n      dfn.vkCreateSwapchainKHR(device, &swapchain_create_info, nullptr, &swapchain);',
 '''  if (!dfn.vkCreateSwapchainKHR) {
    FH2BootEvent("No swapchain entry point");
    return VK_NULL_HANDLE;
  }
  if (registrar) FH2BootEvent("Creating swapchain");
  const VkResult create_result =
      dfn.vkCreateSwapchainKHR(device, &swapchain_create_info, nullptr, &swapchain);
  if (registrar) FH2BootStatus("Swapchain result",create_result);''')],True)
