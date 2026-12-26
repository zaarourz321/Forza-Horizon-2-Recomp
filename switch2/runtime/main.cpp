#include <rex/rex_app.h>
#include <rex/cvar.h>
#include <rex/logging.h>
#include <rex/image_info.h>
#include <cstdio>
#include <mutex>
#include <filesystem>
#include <chrono>
#include <fh2_loading.h>
#include <fh2_stall.h>
#include <fh2_frames.h>
#include <fh2_fg.h>
#include "app/src/fh2_idle.h"
#include <fh2_tuning.h>
#include <rex/ui/imgui_dialog.h>
#include <fh2_menu_gate.h>
#include <fh2_panel.h>
#include "fh2_governor.h"
#include "fh2_lens.h"
#include <fh2_font.inc>
#include <rex/runtime.h>
#include <rex/system/interfaces/graphics.h>
#include <rex/ui/presenter.h>
#include <fh2_native.h>
#include "nfsmw_nativo_sistema.h"
#include "nfsmw_ajustes_graficos.h"
bool Fh2MundoAplicar(rex::Runtime*);
extern const rex::PPCImageInfo PPCImageConfig;
namespace fh2settings {
static MenuMetrics menuMetrics;
static uint64_t menuMicros(){
  return uint64_t(std::chrono::duration_cast<std::chrono::microseconds>(
      std::chrono::steady_clock::now().time_since_epoch()).count());
}
}
namespace {
void checkpoint(const char* label, bool start=false) {
  static std::mutex lock;
  std::lock_guard guard(lock);
  if (auto* log = std::fopen("sdmc:/switch/FH2/boot.log",start?"w":"a")) {
    std::fprintf(log,"%s\n",label);
    std::fclose(log);
  }
}
class FH2App final : public rex::ReXApp {
  fh2perf::Options options;
  fh2settings::Model bootModel;
  int external=-1;
  bool sampled=false;
  std::chrono::steady_clock::time_point nextPower=std::chrono::steady_clock::now()+std::chrono::seconds(4);
  void powerProfile(const fh2settings::Model& m){
    using namespace fh2settings;
    fh2vk::requestRefresh(activeLimit(m,external==0),m.on(variableRefresh));
    fh2vk::facePeriod.store(activePeriod(m,external==0,bootModel.token(preset)),std::memory_order_relaxed);
  }
  void updatePower() {
    auto now=std::chrono::steady_clock::now();
    if(now<nextPower)return;
    nextPower=now+std::chrono::seconds(2);
    unsigned rc=0;
    auto plugged=fh2vk::checkPower(rc);
    if(sampled && plugged==external)return;
    sampled=true;
    external=plugged;
    powerProfile(options.model);
    char line[142];
    std::snprintf(line,sizeof(line),"Power=%s rc=%08X frames=%llu requestedCap=%u reflectionPeriod=%u",
        external<0?"unknown":external?"plugged":"battery",rc,
        static_cast<unsigned long long>(fh2perf::delivered.load(std::memory_order_relaxed)),
        fh2settings::activeLimit(options.model,external==0),fh2vk::facePeriod.load(std::memory_order_relaxed));
    checkpoint(line);
  }
  void publish(const fh2settings::Model& m,bool initial=false){
    using namespace fh2settings;
    if(initial)bootModel=m;
    powerProfile(m);
    fh2scale::target.store(unsigned(m.value(adaptiveTarget)),std::memory_order_relaxed);
    fh2perf::hud.store(meterConfig(m),std::memory_order_relaxed);
    fh2perf::visible.store(m.token(frameMeter)!="off",std::memory_order_relaxed);
    if(initial){
      fh2lens::configure(m);
      fh2vk::firstBatch=unsigned(m.value(firstSubmit));
      fh2perf::sceneScale.store(unsigned(m.value(renderScale)),std::memory_order_relaxed);
      return;
    }
    const bool changeFilter=m.token(outputFilter)!=options.model.token(outputFilter);
    if((changeFilter || m.value(sharpness)!=options.model.value(sharpness)) &&
       live(outputFilter,bootModel,m) && runtime() && runtime()->graphics_system()){
      if(auto* output=runtime()->graphics_system()->presenter()){
        auto paint=output->GetGuestOutputPaintConfigFromUIThread();
        using Effect=rex::ui::Presenter::GuestOutputPaintConfig::Effect;
        paint.SetEffect(effect(m)=="sgsr"?Effect::kSgsr:effect(m)=="fsr"?Effect::kFsr:effect(m)=="cas"?Effect::kCas:Effect::kBilinear);
        paint.SetFh2Lite(m.token(outputFilter)=="fsr_lite");
        paint.SetFsrMaxUpsamplingPasses(1);
        paint.SetFsrSharpnessReduction(float(200-2*m.value(sharpness))*.01f);
        paint.SetCasAdditionalSharpness(float(m.value(sharpness))*.01f);
        output->SetGuestOutputPaintConfigFromUIThread(paint);
      }
    }
    options.model=m;
    options.sync();
  }
  using PanelClock=std::chrono::steady_clock;
  class Menu final : public rex::ui::ImGuiDialog {
    FH2App& owner;
    fh2settings::Panel view;
   public:
    PanelClock::time_point lastDraw=PanelClock::now();
    explicit Menu(FH2App& app):ImGuiDialog(app.imgui_drawer()),owner(app),
      view(app.options.model,app.bootModel,
        {fh2perf::exportedFps.load(std::memory_order_relaxed),
         fh2vk::realLimit.load(std::memory_order_relaxed),
         fh2perf::sceneScale.load(std::memory_order_relaxed),
         fh2vk::active.load(std::memory_order_relaxed),app.external,
         fh2fg::running()?fh2fg::exported.load(std::memory_order_relaxed):-2}){
      fh2settings::menuMetrics.enter(fh2settings::menuMicros());
    }
    ~Menu() override {
      fh2settings::menuMetrics.leave(fh2settings::menuMicros());
      owner.menu=nullptr;
      fh2settings::gate.close();
    }
    void OnDraw(ImGuiIO& io) override {
      lastDraw=PanelClock::now();
      ++fh2settings::menuMetrics.paints;
      auto apply=[this](const fh2settings::Model& m){
        auto result=fh2settings::save(fh2settings::settingsPath,m);
        if(result==fh2settings::Save::ok){
          owner.publish(m);
          checkpoint("Saved Video / Advanced settings");
        }else checkpoint("Could not save performance.ini");
        return result;
      };
      // The SDK may have rebuilt the atlas after an achievement. Resolve
      // the current font each paint, rather than retaining an atlas pointer.
      auto* font=owner.menuFace?owner.menuFace:ImGui::GetFont();
      if(!view.paint(io,font,apply)) Close();
    }
  };
  Menu* menu=nullptr; // self-deletes after Close(), see ImGuiDialog::Draw
  ImFont* menuFace=nullptr;
  inline static FH2App* activeApp=nullptr;
  void OnConfigureFonts(ImFontAtlas* atlas) override {
    menuFace=fh2settings::Panel::install(atlas,kFH2Face,sizeof(kFH2Face));
  }
  void OnCreateDialogs(rex::ui::ImGuiDrawer* drawer) override{
    if(!drawer)return;
    activeApp=this;
    fh2settings::gate.ready.store(true,std::memory_order_release);
    checkpoint("Video > X Advanced ready (L+R+Minus during play)");
  }
  void OnShutdown() override{
    fh2settings::gate.ready.store(false,std::memory_order_release);
    activeApp=nullptr;
    fh2vk::closePower();
    delete menu;
  }
 public:
  static void serviceMenu(){
    if(!activeApp)return;
    auto& app=*activeApp;
    app.updatePower();
    if(!app.menu){
      if(fh2settings::gate.state.load(std::memory_order_relaxed)==fh2settings::Gate::request &&
         fh2settings::gate.take()){
        app.menu=new Menu(app);
      }
    }else if(PanelClock::now()-app.menu->lastDraw>std::chrono::seconds(4)){
      // If the renderer never paints (e.g. surface recreation), remove the
      // dialog on its owning thread and return input to the game.
      delete app.menu;
      checkpoint("Released Video controls after a missing UI paint");
    }
  }
  using ReXApp::ReXApp;
  static std::unique_ptr<rex::ui::WindowedApp> Create(rex::ui::WindowedAppContext& ctx) {
    checkpoint("App context ready");
    return std::unique_ptr<FH2App>(new FH2App(ctx,"FH2",PPCImageConfig));
  }
  void OnConfigurePaths(rex::PathConfig& paths) override {
    const std::filesystem::path root("/switch/FH2");
    paths.game_data_root=root/"game";
    paths.user_data_root=root/"user";
    paths.cache_root=root/"cache";
    paths.config_path=root/"FH2.toml";
    options.read(fh2settings::settingsPath);
    publish(options.model,true);
    if (!options.valid) checkpoint("Ignored invalid performance.ini settings");
    checkpoint((std::string("Performance preset=")+options.quality->name+
                " HUD="+(options.fps ? "on" : "off")).c_str());
    std::error_code markerError;
    const bool omit=std::filesystem::is_regular_file(root/"isolate-billboard.flag",markerError);
    fh2stall::isolateBillboard.store(omit);
    checkpoint(omit ? "Billboard pair isolation enabled" : "Billboard pair isolation off");
    for (auto& path : {paths.user_data_root,paths.cache_root,root/"logs"}) {
      std::error_code ec;
      std::filesystem::create_directories(path,ec);
      if(ec) checkpoint("Could not create writable folder");
    }
    std::error_code ec;
    for (auto name: {"default.xex","SpeechFacade_default.xex","XMediaFacade_default.xex","media/db/gamedb.slt"}) {
      auto path=paths.game_data_root/name;
      checkpoint(((std::filesystem::is_regular_file(path,ec) ? "Found " : "Missing ")+path.string()).c_str());
    }
  }
  void OnPreSetup(rex::RuntimeConfig& cfg) override {
    // The runtime has loaded FH2.toml but has not created a Vulkan device.
    rex::cvar::SetFlagByName("mount_cache","true");
    // Preserve explicit settings in FH2.toml. With async shaders, a single
    // placeholder can suppress presentation of every frame during a new scene.
    auto setting=[](const char* name,const char* value) {
      if (rex::cvar::GetFlagSource(name)==rex::cvar::Source::kDefault &&
          !rex::cvar::SetFlagByName(name,value))
        checkpoint((std::string("Could not set ")+name).c_str());
    };
    setting("gpu_allow_invalid_fetch_constants","true");
    setting("async_shader_compilation","false");
    setting("gpu_sin_msaa","true");
    // Shortcut reads missed texture updates during Anthem loading.
    setting("gpu_atalho_resolve","false");
    // FH2 schedules a driving frame every *second* guest vblank. The
    // game integrates actual elapsed time. Leave the host screen at FIFO.
    setting("video_mode_refresh_rate","120");
    setting("fh2_ritmo_passos","true");
    setting("fh2_ritmo_passos_espera_max","250");
    setting("gpu_escala_render","100");
    const auto fgBase=unsigned(bootModel.value(fh2settings::frameGeneration));
    rex::cvar::SetFlagByName("present_frame_gen",fgBase?"true":"false");
    if(fgBase){
      setting("present_frame_gen_engine",bootModel.token(fh2settings::frameEngine)=="fh2"?"fh2":"zerofg");
      setting("present_frame_gen_min_fps","20");
      setting("present_frame_gen_every_frame","true");
      setting("present_frame_gen_margen_ms","1.0");
      setting("present_frame_gen_movimiento_autoritario","true");
    }
    fh2settings::setStartup(options,setting);
    checkpoint(("World settings  objects="+rex::cvar::GetFlagByName("fh2_mundo_objetos")+
      " reflections="+rex::cvar::GetFlagByName("fh2_mundo_reflexos")+
      " shadows="+rex::cvar::GetFlagByName("fh2_mundo_sombras")+
      " crowd="+rex::cvar::GetFlagByName("fh2_mundo_multidao")).c_str());
    setting("nfsmw_io_ventanas_max","64");
    checkpoint(("Scene settings  fetch="+rex::cvar::GetFlagByName("gpu_allow_invalid_fetch_constants")+
      " async="+rex::cvar::GetFlagByName("async_shader_compilation")+
      " singleSample="+rex::cvar::GetFlagByName("gpu_sin_msaa")+
      " resolve="+rex::cvar::GetFlagByName("gpu_atalho_resolve")+
      " reflectionFaces="+rex::cvar::GetFlagByName("fh2_reflexo_faces")+
      " readWindows="+rex::cvar::GetFlagByName("nfsmw_io_ventanas_max")).c_str());
    for (auto flag : {"vulkan_allow_present_mode_immediate","vulkan_allow_present_mode_mailbox",
                      "vulkan_allow_present_mode_fifo_relaxed","present_segunda_cola"})
      rex::cvar::SetFlagByName(flag,"false");
    const bool preferNative=options.renderer!=fh2perf::Renderer::Xenos;
    if (preferNative) {
      std::error_code error;
      const auto bytes=std::filesystem::file_size("/switch/FH2/fh2_shaders.nfsp",error);
      if (!error && bytes>1024*1024 && bytes<=256*1024*1024) {
        checkpoint("Validating FH2 native shader library");
        cfg.graphics=nfsmw::nativo::CrearSistemaGrafico();
        if (!cfg.graphics) checkpoint("Invalid native shader library, using Xenos");
      } else {
        checkpoint("Native shader library missing or incomplete, using Xenos");
      }
    }
    if (cfg.graphics) {
      if(fgBase && rex::cvar::GetFlagByName("present_frame_gen")=="true")
        fh2fg::requested.store(fgBase,std::memory_order_release);
      cfg.gpu_plugin.clear();
      rex::cvar::SetFlagByName("nfsmw_renderizador","nativo");
      rex::cvar::SetFlagByName("vulkan_native_shader_features","true");
      setting("nfsmw_resolucion_interna","1280x720");
      setting("nfsmw_limite_fps",options.refresh==90?"90":options.refresh==60?"60":"120");
      setting("nfsmw_nativo_informe_s","10");
      setting("fh2_nativo_log_fps_s","5.0");
      // A bottom-of-pipe timestamp between every resolve and every pass
      // truncates normal overlap on Ounce. Keep frame-level times and the
      // gameplay visibility queries, including the sun flare.
      setting("fh2_nativo_medir_gpu","false");
      setting("fh2_nativo_medir_gpu_uso","true");
      setting("nfsmw_nativo_marcas_precisas","false");
      // FH2 patches shader bytes without a version change, and streams
      // interior mip pages without changing the first or last page.
      // Compare actual bytes at each check instead of the partial shortcut.
      setting("nfsmw_nativo_im_load_sin_memcmp","false");
      setting("nfsmw_nativo_huellas_muestreo","0");
      checkpoint(("Renderer checks  passTimers="+rex::cvar::GetFlagByName("fh2_nativo_medir_gpu")+
          " frameTimer="+rex::cvar::GetFlagByName("fh2_nativo_medir_gpu_uso")+
          " skipShaderCompare="+rex::cvar::GetFlagByName("nfsmw_nativo_im_load_sin_memcmp")+
          " textureSampling="+rex::cvar::GetFlagByName("nfsmw_nativo_huellas_muestreo")).c_str());
      setting("fh2_nativo_cache_vertices","true");
      setting("fh2_nativo_cache_indices","true");
      setting("fh2_nativo_cache_buscas","true");
      setting("fh2_nativo_mips_reflejo_juntos","true");
      setting("fh2_nativo_lecturas_diferidas","true");
      // Keep the disc's shadow casters, filtering and final composite.
      setting("nfsmw_nativo_pcf_barato","false");
      setting("nfsmw_nativo_omitir_sombras","false");
      setting("fh2_nativo_omitir_categorias","0");
      // Group equivalent keys only under the fixed-function equality guard.
      setting("nfsmw_nativo_clave_canonica","true");
      setting("nfsmw_nativo_diag_reutilizar","false");
      setting("nfsmw_nativo_diag_memoria_subida","false");
      setting("fh2_record_worker",options.worker?"true":"false");
      fh2vk::configureCores(options.worker && options.split);
      nfsmw::ajustes::VigilarAjustesEnVivo();
      fh2vk::active.store(true,std::memory_order_release);
      checkpoint(("Starting native Vulkan  resolution="+rex::cvar::GetFlagByName("nfsmw_resolucion_interna")+
          " scale="+rex::cvar::GetFlagByName("fh2_nativo_escala")+
          " shadowScale="+rex::cvar::GetFlagByName("nfsmw_nativo_sombras_escala")+
          " refresh="+rex::cvar::GetFlagByName("video_mode_refresh_rate")+
          " frameGen="+rex::cvar::GetFlagByName("present_frame_gen")+" engineRequest="+rex::cvar::GetFlagByName("present_frame_gen_engine")).c_str());
    } else {
      rex::cvar::SetFlagByName("present_frame_gen","false");
      if(fgBase) checkpoint("Frame generation unavailable with Xenos");
      rex::cvar::SetFlagByName("nfsmw_renderizador","xenos");
      cfg.gpu_plugin="xenos";
      checkpoint("Starting Xenos with OunceVK");
    }
  }
  void OnPostSetup() override {
    if (!Fh2MundoAplicar(runtime())) checkpoint("World override unavailable, keeping disc settings");
    checkpoint("Runtime ready");
  }
  void OnPostLoadXexImage() override {checkpoint("Game image loaded");}
  void OnPreLaunchModule() override {checkpoint("Preparing game thread");}
  void OnPostLaunchModule(rex::system::XThread*) override {checkpoint("Resuming game thread");}
  void OnGuestThreadExit(rex::system::XThread*) override {checkpoint("Guest main thread exited");}
};
}
void fh2load::poll() {
  FH2App::serviceMenu();
  // A bounded heartbeat even when the guest or command processor isn't moving.
  // No extra thread or disk I/O in the shader, draw, or file-read paths.
  using Clock=std::chrono::steady_clock;
  static const auto start=Clock::now();
  static auto next=start+std::chrono::seconds(5);
  const auto now=Clock::now();
  if (now<next) return;
  const auto elapsed=std::chrono::duration_cast<std::chrono::seconds>(now-start).count();
  // Continue a lightweight sample after the verbose startup diagnostics end.
  next=now+std::chrono::seconds(elapsed<150 ? 5 : elapsed<=600 ? 30 : 60);
  auto count=[](const auto& value) {return static_cast<unsigned long long>(value.load(std::memory_order_relaxed));};
  char line[384];
  static auto previous=start;
  static unsigned long long lastFrames{},lastPresents{},lastDraws{},lastSlow{},lastLong{},lastSwaps{};
  const auto frames=count(fh2perf::delivered), presents=count(stats.presents), draws=count(stats.draws);
  const auto slow=count(fh2perf::slowFrames), hangs=count(fh2perf::longFrames), swaps=count(stats.swaps);
  const double seconds=std::chrono::duration<double>(now-previous).count();
  auto& menus=fh2settings::menuMetrics;
  const auto menuUs=menus.take(fh2settings::menuMicros());
  const auto amount=frames-lastFrames, requests=swaps-lastSwaps, host=presents-lastPresents;
  std::snprintf(line,sizeof(line),
      "FPS +%llds game=%.1f accepted=%.1f frames=%llu hostPresents=%llu drawsPerSwap=%.0f over50ms=%llu over100ms=%llu menuMs=%.1f menuPaints=%llu",
      static_cast<long long>(elapsed),requests/seconds,amount/seconds,amount,host,
      requests ? double(draws-lastDraws)/requests : 0.0,slow-lastSlow,hangs-lastLong,menuUs/1000.,(unsigned long long)menus.paints);
  menus.paints=0;
  previous=now; lastFrames=frames; lastPresents=presents; lastDraws=draws;
  lastSwaps=swaps; lastSlow=slow; lastLong=hangs;
  checkpoint(line);
  if(fh2fg::requested.load(std::memory_order_relaxed)){
    static unsigned long long lastExtra{};
    const auto extra=count(fh2fg::sent);
    std::snprintf(line,sizeof(line),"Interpolation state=%s real=%.1f added=%.1f combined=%.1f baseLimit=%u engine=%s",
      fh2fg::running()?"enabled":"fallback",amount/seconds,(extra-lastExtra)/seconds,
      (amount+extra-lastExtra)/seconds,fh2vk::realLimit.load(std::memory_order_relaxed),fh2fg::activeEngine());
    lastExtra=extra;
    checkpoint(line);
  }
  static fh2perf::FrameWindow window;
  auto sample=window.read();
  if(sample.count) {
    char times[3][20]{};
    auto printMs=[](char* target,unsigned us) {
      if(us>128000)std::snprintf(target,20,">128");
      else std::snprintf(target,20,"%u.%02u",us/1000,(us%1000)/10);
    };
    printMs(times[0],sample.p50);printMs(times[1],sample.p95);printMs(times[2],sample.p99);
    std::snprintf(line,sizeof(line),
        "Pacing samples=%u p50=%sms p95=%sms p99=%sms within17ms=%u over128ms=%u",
        sample.count,times[0],times[1],times[2],sample.within17,sample.over128);
    checkpoint(line);
  }
  if (fh2vk::active.load(std::memory_order_acquire)) {
    static char previousRate[220]{};
    fh2vk::describeRate(line,sizeof(line));
    if (std::string_view(line)!=previousRate) {
      std::snprintf(previousRate,sizeof(previousRate),"%.*s",int(sizeof(previousRate)-1),line);
      checkpoint(line);
    }
    static char previousPlan[224]{};
    fh2vk::describeCores(line,sizeof(line));
    if (std::string_view(line)!=previousPlan) {
      std::snprintf(previousPlan,sizeof(previousPlan),"%.*s",int(sizeof(previousPlan)-1),line);
      checkpoint(line);
    }
    auto& idle=fh2idle::gate;
    std::snprintf(line,sizeof(line),
        "Render queue activity=%llu idle=%llu submissions=%llu waits=%llu signalled=%llu",
        (unsigned long long)idle.busy.load(),(unsigned long long)idle.idle.load(),
        (unsigned long long)idle.signals.load(),(unsigned long long)idle.waits.load(),
        (unsigned long long)idle.wakes.load());
    checkpoint(line);
    static fh2vk::Packet before{};
    const auto& t=fh2vk::total;
    const fh2vk::Packet after{count(t.requests),count(t.draws),count(t.failed),
         count(t.commands),count(t.binds),count(t.reuse),count(t.cpu_ns)};
    const double div=requests?double(requests):1.;
    static uint64_t old_ring=0, old_wait=0, old_gpu=0, old_jobs=0;
    static unsigned long long old_missed=0;
    const auto ring=count(t.ring_ns), wait=count(t.guest_wait_ns);
    const auto gpu=count(t.gpu_ns), jobs=count(t.gpu_jobs), missed=count(t.missed);
    const auto delta=ring-old_ring, pending=wait-old_wait;
    const double per_swap=1.0/(div*1e6);
    if(requests) {
      std::snprintf(line,sizeof(line),
        "Cost per swap  ring=%.2fms guestWait=%.2fms ringExWait=%.2fms gpu=%.2fms measuredJobs=%llu skipped=%llu",
        delta*per_swap,pending*per_swap,(delta>pending?delta-pending:0)*per_swap,
        (gpu-old_gpu)*per_swap,jobs-old_jobs,missed-old_missed);
      checkpoint(line);
    }
    old_ring=ring; old_wait=wait; old_gpu=gpu; old_jobs=jobs; old_missed=missed;
    std::snprintf(line,sizeof(line),
      "Native draws=%.0f/%.0f rejects=%.1f drawSample=%.2fms misses=%llu stencilCalls=%.0f pipelineBinds=%.0f vbSlotsReused=%.0f warmed=%llu",
      (after.draws-before.draws)/div,(after.requests-before.requests)/div,
      (after.failed-before.failed)/div,(after.cpu_ns-before.cpu_ns)/(div*1e6),
      count(t.missed),(after.commands-before.commands)/div,(after.binds-before.binds)/div,
      (after.reuse-before.reuse)/div,count(t.warmed));
    checkpoint(line);
    before=after;
  }
  if (elapsed>600) return;
  std::snprintf(line,sizeof(line),
      "Load +%llds reads=%llu KiB=%llu errors=%llu pipelines=%llu/%llu draws=%llu merged=%llu swaps=%llu present=%llu skipped=%llu ringWaits=%llu",
      static_cast<long long>(elapsed), count(stats.reads),count(stats.bytes)/1024,count(stats.failed),
      count(stats.compiled),count(stats.compiling),count(stats.draws),count(stats.merged),
      count(stats.swaps),count(stats.presents),count(stats.placeholders),count(stats.waits));
  checkpoint(line);
  fh2stall::report();
}

void fh2stall::report() {
  static uint64_t lastPresent{},lastDraw{};
  static unsigned unchanged{};
  const auto present=fh2load::stats.presents.load();
  const auto draws=fh2load::stats.draws.load();
  unchanged=present==lastPresent && draws==lastDraw ? unchanged+1 : 0;
  lastPresent=present;
  lastDraw=draws;
  char line[512];
  std::snprintf(line,sizeof(line),
    "GPU %s display=%s ring=%X/%X packet=%08X submissions=%u/%u fenceTimeouts=%u vblank=%u/%u irq=%u+%u src=%u sim=%u/%u polls=%llu@%08X wakeErrors=%u billboardOmitted=%u/%u",
    cp.load(),display.load(),read.load(),write.load(),packet.load(),complete.load(),submits.load(),fenceTimeouts.load(),
    vblankDone.load(),vblank.load(),irqActive.load(),irqWaiting.load(),irqSource.load(),frameDone.load(),frameBegun.load(),
    (unsigned long long)polls.load(),pollPC.load(),wakeFailures.load(),pairSuppressed.load(),pairCalls.load());
  checkpoint(line);
  std::snprintf(line,sizeof(line),
      "Effects complete=%u/%u worker=%08X owner=%08X renderReturned=%u/%u event=%08X errors=%u",
      effects.complete.load(),effects.jobs.load(),effects.worker.load(),effects.owner.load(),
      effects.resumed.load(),effects.waited.load(),effects.waitEvent.load(),effects.waitFailures.load());
  checkpoint(line);
  if (!unchanged) return;
  std::snprintf(line,sizeof(line),
    "Scene game=%08X view=%08X device=%08X tick=%u dtBits=%08X heap=%04X retry=%u checks=%u step=%08X errors=%u update=%u upload=%u control=%u done=%u/%u queuedBytes=%u flags=%06X ready=%u checksReady=%u",
    scene.instance.load(),scene.view.load(),scene.device.load(),scene.guestMillis.load(),
    scene.elapsedBits.load(),scene.heapFlags.load(),scene.retries.load(),scene.heapChecks.load(),
    scene.lastStep.load(),scene.stepErrors.load(),scene.update.load(),scene.upload.load(),
    scene.control.load(),scene.done.load(),scene.finish.load(),scene.queueBytes.load(),
    scene.flags.load(),scene.ready.load(),scene.readyChecks.load());
  checkpoint(line);
  std::snprintf(line,sizeof(line),
    "Stream manager=%08X wake=%08X/%08X busy=%04X jobs=%u/%u/%u/%u",
    scene.manager.load(),scene.startA.load(),scene.startB.load(),scene.busy.load(),
    scene.queue[0].load(),scene.queue[1].load(),scene.queue[2].load(),scene.queue[3].load());
  checkpoint(line);
  std::snprintf(line,sizeof(line),
    "Stalled VS=%016llX PS=%016llX wait=%08X value=%08X mask=%08X ref=%08X locks=%u owner=%08X waiter=%08X lr=%08X",
    (unsigned long long)lastVS.load(),(unsigned long long)lastPS.load(),waitAddress.load(),waitValue.load(),
    waitMask.load(),waitRef.load(),spins.load(),spinOwner.load(),spinWaiter.load(),spinPC.load());
  checkpoint(line);
  if (unchanged!=1 && unchanged!=3) return;
  // Two bounded snapshots. One open/close for all thread rows.
  std::string text;
  for(auto& w:workers) {
    const auto active=w.pending.load(std::memory_order_acquire);
    const auto name=w.call.load();
    if((!name && !w.entry.load()) || w.exited.load()) continue;
    const auto n=w.count.load(std::memory_order_acquire);
    std::snprintf(line,sizeof(line),
      "Pcr=%08X hits=%u %s %s lr=%08X arg=%08X entry=%08X cpuPct=%d caller=%08X/%08X ticks=%u/%u last=%08X timeouts=%u events=%u lastEvent=%u:%08X@%08X",
      w.pcr.load(),w.hits.load(),active?"in":"left",name?name:"guest",w.pc.load(),w.arg.load(),
      w.entry.load(),cpuPercent(w,unchanged==1),w.caller.load(),w.outer.load(),w.entered.load(),
      w.finished.load(),w.result.load(),w.timeoutCount.load(),w.eventCount.load(),w.eventAction.load(),
      w.lastEvent.load(),w.lastEventPC.load());
    text.append(line);
    if(n) {
      std::snprintf(line,sizeof(line)," signal=%08X %s[%u]=%08X,%08X,%08X",
        w.signal.load(),w.all.load()?"all":"any",n,w.handles[0].load(),w.handles[1].load(),w.handles[2].load());
      text.append(line);
    }
    text.push_back('\n');
  }
  if (!text.empty()) checkpoint(text.c_str());
}
extern "C" void FH2BootEvent(const char* event) {checkpoint(event);}
extern "C" void FH2BootStatus(const char* name, unsigned value) {
  char line[160];
  std::snprintf(line,sizeof(line),"%s 0x%08X",name,value);
  checkpoint(line);
}
REX_DEFINE_APP(fh2,FH2App::Create)
