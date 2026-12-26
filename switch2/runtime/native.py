"""Adapt the ARM project's native renderer to the Ounce build and memory layout.

Inputs are always the pinned reference sources, keeping repeated staging identical.
Only --host uses the Linux reference's memory mapping for the off-device test.
"""
from pathlib import Path
import sys
sys.dont_write_bytecode=True
import recording
import pm4
import uniforms
import formats
import transfer
import texture_epochs
import resolve_pool
import reflections
import materials
import movie_planes
import interstage
import governor
import smaa
import gamma
import samplers
import watch
import pipeline_plan
import present
present.upgrade()
import scalers
scalers.stage()
root=Path(__file__).resolve().parent
src=Path(sys.argv[sys.argv.index('--sources')+1]) if '--sources' in sys.argv else Path('/arm/app/src')
dst=Path('app/src')
console='--host' not in sys.argv
def edit(name,*rules,prefix=''):
    reference=(src/name).read_text(encoding='utf-8-sig')
    text=reference
    for rule in rules:
        if callable(rule):
            text=rule(text)
        elif rule:
            old,new,*n=rule
            assert text.count(old)==(n[0] if n else 1),(name,old,text.count(old))
            text=text.replace(old,new)
    target=dst/name
    staged=(prefix+text).encode('utf-8')
    if not target.exists() or target.read_bytes()!=staged:
        target.write_bytes(staged)
def block(start,end,replacement):
    def change(text):
        i=text.index(start)
        j=text.index(end,i)
        return text[:i]+replacement+text[j:]
    return change

def copy(name):
    p=Path('sdk/include')/name
    text=(root/name).read_text()
    if not p.exists() or p.read_text()!=text: p.write_text(text)
copy('fh2_fg.h')
import frame_generation
frame_generation.stage(console)
if console:
    for header in ('fh2_native.h','fh2_quality.h','fh2_schedule.h','fh2_controls.h','fh2_hud.inc','fh2_frames.h','fh2_saved.h','fh2_tuning.h','fh2_menu_gate.h','fh2_panel.h','fh2_editor.h'):
        copy(header)
    copy('fh2_native_video.inc')
    copy('fh2_battery.inc')
    import panel
    panel.stage()
    path=Path('fh2_render.inc')
    code=path.read_text()
    if "fh2sched::FacePattern" not in code:
        anchor="    return faces;"
        assert code.count(anchor)==1
        code=code.replace(anchor,"""    static thread_local fh2sched::FacePattern sequence{};
    return sequence.count(fh2vk::facePeriod.load(std::memory_order_relaxed),faces);""")
        path.write_text('#include <fh2_native.h>\n'+code)
    # The event is shared with the crash diagnostics in stream.cpp. Keep
    # the single wait wrapper there and notify the gate after a valid wait.
    def one_wait(s):
        return s[:s.index('// The wait for the step event in the main loop:')]+'''
void FH2NoteStepReturn() { g_steps.fetch_add(1, std::memory_order_release); }
'''
    edit('fh2_passos.cpp',one_wait,
         ('__builtin_memcpy(&value, base + address, sizeof(value));',
          'value = __atomic_load_n(reinterpret_cast<const uint32_t*>(base + fh2mem::offset(address)),__ATOMIC_ACQUIRE);'),
         ('__builtin_memcpy(base + address, &value, sizeof(value));',
          '__atomic_store_n(reinterpret_cast<uint32_t*>(fh2mem::store<4>(base,address)),value,__ATOMIC_RELEASE);'),
         ('base[settings + kSettingsEverySecond]', 'base[fh2mem::offset(settings + kSettingsEverySecond)]'),
         ('base[settings + kSettingsEverySecondUnless]', 'base[fh2mem::offset(settings + kSettingsEverySecondUnless)]'),
         ('base[kStepEveryVblankOff]', 'base[fh2mem::offset(kStepEveryVblankOff)]'),
         prefix='#include <fh2_memory.h>\n')

t=dst/'fh2_gamma.h'
h=(root/'fh2_gamma.h').read_bytes()
if not t.exists() or t.read_bytes()!=h: t.write_bytes(h)
for h in ('fh2_controls.h','fh2_lens.h','fh2_lens.inc'):copy(h)
for name in ('fh2_idle.h','fh2_idle.inc'):
    path=dst/name
    content=(root/name).read_bytes()
    if not path.exists() or path.read_bytes()!=content:path.write_bytes(content)
edit('fh2_correcoes.cpp',
     block('// Convex-against-convex contact','// sub_82ECEB88 is the GJK test',
           (root/'fh2_contact.inc').read_text()+'\n\n'),
     ('base + address,','base + fh2mem::offset(address),') if console else None,
     lambda s:s+gamma.emit(console)+'\n'+(root/'fh2_hot.inc').read_text()+'\n',
     lambda s:s+'\n'+(root/'fh2_commands.inc').read_text()+'\n#include <fh2_native_video.inc>\n' if console else s,
     lambda s:s+'\n#include <fh2_lens.inc>\n#include "fh2_idle.inc"\n',
     prefix='#include <fh2_memory.h>\n' if console else '')
for h in ('fh2_draw.h','fh2_warm.h','fh2_channel.h','fh2_record.h','fh2_indices.h','fh2_pm4.h','fh2_progress.h','fh2_uniforms.h','fh2_schedule.h','fh2_live.h','fh2_formats.h','fh2_formats.inc','fh2_samplers.h','fh2_reflections.inc','fh2_reflections_spv.inc','fh2_materials.h','fh2_link.h','fh2_governor.h','fh2_smaa.inc','fh2_smaa_spv.inc'):
    target=dst/'nativo'/h
    data=(root/h).read_bytes()
    if not target.exists() or target.read_bytes()!=data: target.write_bytes(data)
pipeline_plan.stage(dst/'nativo')

# The GPU work on the ring thread and the vblank callback run concurrently.
# Only the ring may even examine the queue of outstanding texture readbacks.
native='#include <fh2_native.h>\n#include <fh2_memory.h>\n#include <fh2_stall.h>\n' if console else ''
thread='fh2vk::consumer' if console else 'fh2_host_consumer'
edit('nativo/nfsmw_esperas_tiron.h')
edit('nativo/nfsmw_nativo_sistema.cpp',
    pm4.stage,
    reflections.system,
     console and ('    nucleo_anillo_ = RexSwitchCurrentCore();\n    }\n#endif\n    uint32_t leido',
                  '    fh2vk::assign(fh2sched::Role::decode);\n      nucleo_anillo_ = RexSwitchCurrentCore();\n    }\n#endif\n    uint32_t leido'),
    console and ('        tiempo_anillo_ns_ += ns_anillo;',
      '''        tiempo_anillo_ns_ += ns_anillo;
        fh2vk::total.ring_ns.fetch_add(ns_anillo,std::memory_order_relaxed);
        fh2vk::total.guest_wait_ns.fetch_add(fh2_wait_ns_,std::memory_order_relaxed);
        fh2_wait_ns_=0;'''),
    console and ('            tiempo_opcode_ns_[opcode] += NanosegundosDesde(inicio_op);',
      '''            const uint64_t dt=NanosegundosDesde(inicio_op);
            tiempo_opcode_ns_[opcode] += dt;
            fh2_wait_ns_+=dt;'''),
    console and ('  fh2pm4::Progress progress_;',
                 '  fh2pm4::Progress progress_;\n  uint64_t fh2_wait_ns_{};'),
    ('!fh2_diferidas_.empty() && std::this_thread::get_id() == hilo_anillo_id_',
     thread+' && !fh2_diferidas_.empty()',2),
    ('hilo_anillo_id_ = std::this_thread::get_id();',thread+' = true;'),
    ('  std::thread::id hilo_anillo_id_{};',''),
    console and ('  ~SistemaGraficoNativo() override { Shutdown(); }',
      '''  ~SistemaGraficoNativo() override { Shutdown(); }
  bool LoadOunceLibrary() {
    return shaders_.Cargar("/switch/FH2/fh2_shaders.nfsp") && shaders_.cargada();
  }'''),
    console and block('    // Step C5a: the NFSSPV library','    ultimo_informe_ = Reloj::now();',
      '''    if (!shaders_.cargada()) return X_STATUS_UNSUCCESSFUL;
    ActivarGanchos(&shaders_);
'''),
    console and ('  return std::make_unique<SistemaGraficoNativo>();',
      '''  // Validate before the SDK commits to a device or starts a thread.
  auto gpu = std::make_unique<SistemaGraficoNativo>();
  if (!gpu->LoadOunceLibrary()) return {};
  return gpu;'''),
    console and ('kernel_state_, 128 * 1024, 0, [this]() { return BucleAnillo(); }',
                 'kernel_state_, 1024 * 1024, 0, [this]() { return BucleAnillo(); }'),
    console and ('base_virtual + d, sizeof(v)', 'base_virtual + fh2mem::offset(d), sizeof(v)'),
    console and block('    rex::system::X_VIDEO_MODE modo;\n    rex::kernel::xboxkrnl::VdQueryVideoMode(&modo);',
                      '      // After a long pause (debugger, loading)',
'''    // FH2 uses two vblank callbacks per step. Presentation confirms
    // the active screen rate. A mode change must not replay old ticks.
    auto duration=[](unsigned hz) {
      return std::chrono::duration_cast<Reloj::duration>(std::chrono::duration<double>(0.5/hz));
    };
    unsigned cap=fh2vk::realLimit.load(std::memory_order_acquire);
    auto intervalo=duration(cap);
    auto siguiente=Reloj::now()+intervalo;
    while (activo_.load(std::memory_order_acquire)) {
      const auto ahora=Reloj::now();
      const unsigned current=fh2vk::realLimit.load(std::memory_order_acquire);
      if (current!=cap) {
        cap=current;
        intervalo=duration(cap);
        siguiente=ahora+intervalo;
      }
'''),
    console and ('        Interrupcion(0, 2);','''        ++fh2stall::vblank;
        Interrupcion(0, 2);
        ++fh2stall::vblankDone;'''),
    console and ('    ++dibujos_medidos_;','    ++fh2vk::frame.requests;\n    ++dibujos_medidos_;'),
    console and block('      rex::thread::Sleep(std::chrono::milliseconds(1));\n    }\n    return 0;\n  }\n\n  int BucleAnillo()',
                      '  int BucleAnillo()', '''      // Keep the absolute guest clock. The old 1ms loop woke a core
      // about 1000 times a second and added a variable delay to input.
      const auto left=std::chrono::duration_cast<std::chrono::nanoseconds>(siguiente-Reloj::now()).count();
      fh2vk::sleepVblank(left);
    }
    return 0;
  }

'''),
    console and ('      tiempo_dibujos_ns_ += NanosegundosDesde(inicio) * kCronometroDibujosCada;',
                 '''      const auto ns=NanosegundosDesde(inicio) * kCronometroDibujosCada;
      tiempo_dibujos_ns_ += ns;
      fh2vk::frame.cpu_ns += ns;'''),
    console and ('    g_swaps_nativos.fetch_add(1, std::memory_order_relaxed);',
                 '    fh2vk::swap();\n    g_swaps_nativos.fetch_add(1, std::memory_order_relaxed);'),
    console and block('    presenter_->RefreshGuestOutput(\n        kSalidaAncho, kSalidaAlto,',
                       '  bool LimpiarSalida(','''    // Keep the last complete picture on a failed swap. Never send the
    // renderer's diagnostic clear as gameplay or count it on the HUD.
    ++fh2vk::total.missed;
  }

'''),
    prefix=native if console else 'static thread_local bool fh2_host_consumer=false;\n')

edit('nativo/nfsmw_nativo_dibujos.h',
     texture_epochs.header,
     resolve_pool.header,
     ('  virtual ~ContextoDestinos() = default;',
      '  virtual ~ContextoDestinos() = default;\n  virtual VkFormat ActiveDepthFormat() const = 0;'),
     ('  virtual ~DibujosVulkan() = default;',
      '  virtual ~DibujosVulkan() = default;\n  virtual void DrainDraws() = 0;'))
edit('nativo/nfsmw_nativo_destinos.h',
     ('  virtual bool Copiar(const RegistrosCopia& registros) = 0;',
      '  virtual void BeginReflectionLevel() = 0;\n  virtual void EndReflectionLevel() = 0;\n  virtual bool Copiar(const RegistrosCopia& registros) = 0;'))
edit('nativo/nfsmw_nativo_destinos.cpp',recording.targets,transfer.targets,texture_epochs.targets,
     resolve_pool.targets,reflections.targets,lambda s:governor.targets(s,console),smaa.targets,
     ('''      dfn_.vkCmdResetQueryPool(DirectWork(), consultas_, ranura_ * kMarcasPorRanura,
                               kMarcasPorRanura);''',
      '''      // In frame-only mode only slot 0 (start) and 1 (end) are read.
      dfn_.vkCmdResetQueryPool(DirectWork(), consultas_, ranura_ * kMarcasPorRanura,
                               solo_uso_gpu_ ? 2u : kMarcasPorRanura);'''),
     console and ('        ++gpu_trabajos_;','''        ++gpu_trabajos_;
        fh2vk::total.gpu_ns.store(gpu_ns_,std::memory_order_relaxed);
        fh2vk::total.gpu_jobs.store(gpu_trabajos_,std::memory_order_relaxed);'''),
     console and ('#include "nfsmw_nativo_destinos.h"','#include "nfsmw_nativo_destinos.h"\n#include <fh2_native.h>'),
     ('  void WaitDraws() {','  VkFormat ActiveDepthFormat() const override {return formato_profundidad_;}\n  void WaitDraws() {'))
def smaller_indices(s):
    # On the driving route a single hot mesh could pin a whole 4 MiB
    # segment. Keep the 1 MiB object limit, halve the eviction granularity,
    # and avoid repeating failed LRU walks within one submission. A segment
    # only becomes reusable when NuevaRanura advances the completion fence.
    for old,new,n in (
        ('kMaxSegmentos = 48;', 'kMaxSegmentos = 96;',1),
        ('kMaxSegmentos = 8;', 'kMaxSegmentos = 16;',1),
        ('kTamanoSegmento = uint64_t(4) << 20;', 'kTamanoSegmento = uint64_t(2) << 20;',2),
        ('kMaxBytes = uint32_t(kTamanoSegmento / 4);','kMaxBytes = 1u << 20;',2),
        ('uint32_t segmentos_ = 16;', 'uint32_t segmentos_ = 32;',1),
        ('uint32_t segmentos_ = 4;', 'uint32_t segmentos_ = 8;',1),
        ('uint64_t serie_ = 0, completado_ = 0;', 'uint64_t serie_ = 0, completado_ = 0, llena_ = ~uint64_t(0);',2),
        ('if (!SiguienteSegmento()) {','if (llena_ == serie_ || !SiguienteSegmento()) {\n        llena_ = serie_;',2),
    ):
        assert s.count(old)==n,(old,s.count(old))
        s=s.replace(old,new)
    pos=s.index('class CacheIndicesEntreFotogramas')
    before,after=s[:pos],s[pos:]
    old='static constexpr uint32_t kMinBytes = 4096;'
    assert old in after
    return before+after.replace(old,'static constexpr uint32_t kMinBytes = 256;',1)
edit('nativo/nfsmw_nativo_vertices_dedupe.h',smaller_indices,watch.stage)

def cache_budget(s):
    # Use the space granted by the application host, not system-wide RAM.
    # Leave room for the texture budget, depth/color, guest and driver.
    old='''#if defined(__linux__)
    const uint64_t ram = uint64_t(sysconf(_SC_PHYS_PAGES)) * uint64_t(sysconf(_SC_PAGESIZE));
#else
    const uint64_t ram = 0;
#endif'''
    assert s.count(old)==3
    if console:
        s=s.replace(old,'''    const uint64_t available = heapGetFreeSize();
    const bool large = heapGetTotalSize() >= (uint64_t(8) << 30) &&
                       available >= (uint64_t(2) << 30);''')
    else:
        # Dedicated QA drivers run the high-memory path on both PC platforms.
        s=s.replace(old,'    constexpr bool large = true;')
    s=s.replace('ram >= (uint64_t(7) << 30) ? 48 : 16','large ? 96 : 32')
    s=s.replace('ram >= (uint64_t(7) << 30) ? 8 : 4','large ? 16 : 8')
    s=s.replace('ram >= (uint64_t(7) << 30) ? 2 * kSegmentosCacheBuscas','large ? 40')
    assert 'cache_vertices_.Configurar(large ? 96 : 32);' in s
    assert 'cache_indices_.Configurar(large ? 16 : 8);' in s
    return s

# FH2 declarations use NORMAL1, where the other game's layout used COLOR1.
# TEXCOORD8 is at 21 in the paired translator. Keep all 22 remap entries.
edit('nativo/nfsmw_nativo_dibujos.cpp',
    cache_budget, samplers.apply, lambda s:watch.budget(s,console), uniforms.draws,
    ('offset + bytes <= tamano_bufer;', 'fh2draw::fits(offset,bytes,enlace_en_cache_[0]?cache_vertices_.Tamano():kTamanoSubida,tamano_bufer);'),
    ('fb_vistas_olvidadas_ & 63', 'fb_vistas_olvidadas_ & 8191'),
    # A 256x256 format-49 texture streams single-page changes. Counting its
    # 64 KiB mip tail made the 64 KiB base look eligible for sparse checks.
    # Fully check small bases at every due recheck, including their mips.
    # Keep the two-hash guard enabled for large textures and every session.
    ('const bool con_muestra = muestreo_huellas_ > 0 &&', 'const bool con_muestra = extension > 65536 && muestreo_huellas_ > 0 &&'),
    ('    bool indices_de_16 = false;  // in indices16_', '    uint32_t index_bias=0;\n    bool indices_de_16 = false;  // in indices16_'),
    block('      const bool salida_de_16 = !indices32 && (!reinicio || reinicio_de_16) && !desplazamiento && !cuadrilateros &&',
          '      if (cache_indices_activo_ && !cuadrilateros && cache_indices_.Admite',
          '''      const bool salida_de_16 = fh2index::compact(indices32,reinicio && !reinicio_de_16,cuadrilateros,
                                                     desplazamiento,uint32_t(orden));
      index_bias=salida_de_16?desplazamiento:0;
'''),
    ('        const uint64_t huella = cache_indices_comprobar_ ? XXH3_64bits(datos, size_t(bytes_cache)) : 0;',
     '''        // Small ranges can share pages with other data. Retain the original write
        // watch and verify the contents on every hit of the extended range.
        const uint64_t huella = (cache_indices_comprobar_ || bytes_cache<4096)
                                    ? XXH3_64bits(datos,size_t(bytes_cache)) : 0;'''),
    ('        vmin = minimo;\n        vmax = maximo;\n        indices_de_16 = true;',
     '''        vmin = minimo + index_bias;
        vmax = maximo + index_bias;
        indices_de_16 = true;'''),
    block('        uint32_t* salida = indices_.data();\n        for (uint32_t i = 0; i < cuenta; ++i) {',
          '      }\n      if (vmin > vmax) {',
          '''        const auto range=fh2index::expand(datos,cuenta,indices32,uint32_t(orden),
                        desplazamiento,reinicio,indice_reinicio,indices_.data());
        vmin=range.min;
        vmax=range.max;
'''),
    # The guest vertex ID in the constant buffer remains in the original
    # coordinate system. Only the Vulkan draw's address correction changes.
    ('      c.vmin = vmin;','      c.vmin = vmin - index_bias;'),
    ('      const int32_t desplazamiento_vertices =\n          base_cero ? int32_t(int64_t(primer_vertice) - int64_t(vmin)) : -int32_t(vmin);',
     '''      const int32_t desplazamiento_vertices =
          fh2index::offset(base_cero?primer_vertice:0u,vmin,index_bias);'''),
    ('  void CargarListaPipelines() {','''  void CargarListaPipelines() {
    #include "fh2_plan.inc"
    static_assert(sizeof(RegistroPipeline)==432);
    if (sizeof(kFH2Plan)>kCabeceraLista && lista_leida_.empty()) {
      // The embedded list contains descriptions only. All driver objects
      // are created by this device and rechecked against its shaders.
      const uint8_t* first=reinterpret_cast<const uint8_t*>(kFH2Plan);
      lista_leida_.assign(first,first+sizeof(kFH2Plan));
      ++lista_sin_guardar_;
      REXLOG_INFO("[FH2] First launch. Loaded {} draw descriptions",kFH2Plan[3]);
    }
    std::array<VkFormatProperties,185> caps{};
    std::array<bool,185> checked{};
    auto accepts = [&](uint32_t format,VkFormatFeatureFlags feature) {
      if (!format || format>=caps.size()) return false;
      if (!checked[format]) {
        dispositivo_->vulkan_instance()->functions().vkGetPhysicalDeviceFormatProperties(
          dispositivo_->physical_device(),VkFormat(format),&caps[format]);
        checked[format]=true;
      }
      const auto& c=caps[format];
      const auto available=feature==VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT?
                                     c.bufferFeatures:c.optimalTilingFeatures;
      return (available & feature)==feature;
    };'''),
    ('        if (indice_lista_.emplace(XXH3_64bits(&r.clave, sizeof(r.clave)), lista_archivo_.size()).second) {',
     '''        auto& z=r.clave.formatos[4];
        if (z==VK_FORMAT_D24_UNORM_S8_UINT || z==VK_FORMAT_D32_SFLOAT_S8_UINT) {
          if (!contexto_ || !contexto_->ActiveDepthFormat()) continue;
          z=uint32_t(contexto_->ActiveDepthFormat());
        }
        bool supported=r.clave.vs && r.clave.topologia<=VK_PRIMITIVE_TOPOLOGY_TRIANGLE_FAN;
        for (uint32_t k=0;k<5;++k) {
          const auto fmt=r.clave.formatos[k];
          if (fmt) supported &= accepts(fmt,k==4?VK_FORMAT_FEATURE_DEPTH_STENCIL_ATTACHMENT_BIT:
                                                 VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT);
        }
        for (uint32_t k=0;k<r.n_atributos;++k) {
          const auto& a=r.atributos[k];
          supported &= a.ubicacion<32 && a.enlace<r.n_enlaces && a.offset<2048 &&
                       accepts(a.formato,VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT);
        }
        for (uint32_t k=0;k<r.n_enlaces;++k) supported &= r.zancadas[k]<=2048;
        if (!supported) continue;
        if (indice_lista_.emplace(XXH3_64bits(&r.clave, sizeof(r.clave)), lista_archivo_.size()).second) {'''),
    ('    for (const int32_t candidata : {0x3F, 0x3E, 0x3D, 0x3C, 0x3B}) {',
     '    for (int32_t candidata=0x3F; candidata>=0x30; --candidata) {'),
    ('el sistema no acepta ninguna prioridad de 0x3B a 0x3F', 'el sistema no acepta ninguna prioridad de 0x30 a 0x3F'),
    # On a cold start Vulkan may not have a persistent native cache. Keep
    # the worker's real objects as well as its serialized driver cache.
    ('  std::thread precalentado_hilo_;',
     '''  fh2draw::Ready<VkPipeline,384> ready_;
  uint64_t warm_hits_=0, warm_mismatch_=0;
  std::thread precalentado_hilo_;'''),
    ('      precalentado_hilo_ = std::thread([this] { BuclePrecalentado(); });',
     '''      ready_.init(lista_archivo_.size());
      precalentado_hilo_ = std::thread([this] { BuclePrecalentado(); });'''),
    ('      const RegistroPipeline& r = lista_archivo_[i];\n      uint8_t estado = kListaFallido;',
     '''      const RegistroPipeline& r = lista_archivo_[i];
      if (!ready_.wanted(i)) {
        estado_lista_[i]=kListaOtroModo;
        precalentado_hasta_.store(i+1, std::memory_order_release);
        continue;
      }
      uint8_t estado = kListaFallido;'''),
    ('            dfn_.vkDestroyPipeline(device_, pipeline, nullptr);\n            estado = kListaPrecalentado;',
     '''            if (!ready_.publish(i,pipeline)) dfn_.vkDestroyPipeline(device_, pipeline, nullptr);
            estado = kListaPrecalentado;'''),
    ('    const VkShaderModule vs = ModuloDe(*p.vs);',
     '''    // Only a miss in the regular live map reaches this lookup. A hash
    // match is insufficient. Validate the full pipeline key, both shader
    // identities and every element of the actual vertex declaration.
    if (const auto it=indice_lista_.find(huella); it!=indice_lista_.end()) {
      const size_t index=it->second;
      if (const auto warm=ready_.take(index)) {
        if (fh2draw::compatible(clave,lista_archivo_[index],entrada,p)) {
          pipelines_.emplace(huella,std::make_pair(clave,warm));
          ++pipelines_por_modo_[clave.relleno2 & 3];
          if (pipelines_directa_) {
            casilla.clave=clave;
            casilla.pipeline=warm;
          }
          ultima_clave_=clave;
          ultima_pipeline_=warm;
          ultima_clave_valida_=true;
          ++warm_hits_;
'''+('          ++fh2vk::total.warmed;\n' if console else '')+'''          return warm;
        }
        ++warm_mismatch_;
        dfn_.vkDestroyPipeline(device_,warm,nullptr);
      }
    }
    const VkShaderModule vs = ModuloDe(*p.vs);'''),
    ('    precalentado_informe_ = ahora;',
     '''    precalentado_informe_ = ahora;
    REXLOG_INFO("[FH2] Vulkan pipelines reused={} ready={} mismatch={}",warm_hits_,ready_.count(),warm_mismatch_);'''),
    ('    PararPrecalentado();  // uses the pipeline cache and the layout: first',
     '''    PararPrecalentado();
    ready_.clear([this](VkPipeline v) { dfn_.vkDestroyPipeline(device_,v,nullptr); });'''),
    block('          dfn_.vkCmdSetStencilReference(cmd, VK_STENCIL_FACE_FRONT_BIT, frente & 0xFF);',
          '        });\n        stencil_grabado_[0] = frente;',
          '          '+('fh2vk::frame.commands += ' if console else '')+
          'fh2draw::stencil(dfn_, cmd, frente, dorso, stencil_grabado_valido_, stencil_grabado_);\n'),
    block('      dfn_.vkCmdSetStencilReference(cmd, VK_STENCIL_FACE_FRONT_BIT, c.stencil[0] & 0xFF);',
          '    }\n    if (c.n_enlaces) {',
          '      '+('fh2vk::frame.commands += ' if console else '')+
          'fh2draw::stencil(dfn_, cmd, c.stencil[0], c.stencil[1]);\n'),
    block('      bool igual = n_enlaces == enlaces_grabados_;','      ++base_cero_total_;',
          '''      const auto span = fh2draw::changed(n_enlaces, buferes_enlazar, a_enlazar, enlaces_grabados_,
                                           bufers_vertices_.data(), offsets_grabados_.data());
'''+('      fh2vk::frame.reuse += n_enlaces - span.count;\n' if console else '')+'''      if (span.count) {
        NFSMW_SUB(8, dfn_.vkCmdBindVertexBuffers(cmd, span.first, span.count, buferes_enlazar + span.first, a_enlazar + span.first));
        ++base_cero_enlaces_grabados_;
      } else {
        ++enlaces_ahorrados_;
      }
'''),
    console and ('      NFSMW_SUB(0, dfn_.vkCmdBindPipeline(cmd, VK_PIPELINE_BIND_POINT_GRAPHICS, pipeline));',
                 '      ++fh2vk::frame.binds;\n      NFSMW_SUB(0, dfn_.vkCmdBindPipeline(cmd, VK_PIPELINE_BIND_POINT_GRAPHICS, pipeline));',2),
    console and ('    dfn_.vkCmdBindPipeline(cmd, VK_PIPELINE_BIND_POINT_GRAPHICS, c.pipeline);',
                 '    ++fh2vk::frame.binds;\n    dfn_.vkCmdBindPipeline(cmd, VK_PIPELINE_BIND_POINT_GRAPHICS, c.pipeline);'),
    ('    case 3:  // normal\n      return indice == 0 ? 1 : -1;',
     '    case 3:  // normal\n      return indice == 0 ? 1 : (indice == 1 ? 11 : -1);'),
    ('''          for (uint32_t k = 0; k < palabras && at.offset / 4 + k < tipos_fh2.size(); ++k) {
            tipos_fh2[at.offset / 4 + k] = tipo;
          }''','''          const size_t start = at.offset / 4;
          if (start < tipos_fh2.size()) {
            const size_t n = std::min<size_t>(palabras, tipos_fh2.size() - start);
            std::fill_n(tipos_fh2.data() + start, n, tipo);
          }'''),
    # Fixed 16:9. The reference phone's variable aspect ratio hooks are unnecessary.
    console and ('float Fh2TelaFactorHud();','static constexpr float Fh2TelaFactorHud() { return 1.f; }'),
    console and ('rex::filesystem::GetExecutableFolder()', 'std::filesystem::path("/switch/FH2")',3),
    console and ('"nfsmw_nativo_pipelines.bin"','"fh2-native-v1.bin"',2),
    console and ('  bool Rechazar(uint32_t causa, const char* texto) {',
                '  bool Rechazar(uint32_t causa, const char* texto) {\n    ++fh2vk::frame.failed;'),
    console and ('    ++dibujados_;','    ++fh2vk::frame.draws;\n    ++dibujados_;',2),
    console and ('    return dfn_.vkCreateGraphicsPipelines(device_, cache_pipelines_, 1, &info, nullptr, &pipeline);',
       '''    fh2load::tick(fh2load::stats.compiling);
    const auto rc=dfn_.vkCreateGraphicsPipelines(device_, cache_pipelines_, 1, &info, nullptr, &pipeline);
    if (rc==VK_SUCCESS) fh2load::tick(fh2load::stats.compiled);
    return rc;'''),
    lambda s:recording.draws(s,console),transfer.draws,
    formats.draws,
    texture_epochs.draws,
    materials.draws,
    movie_planes.draws,
    interstage.draws,
    prefix=native+('extern "C" {\n#include <switch2/memory/heap.h>\n}\n' if console else '')+
           '#include "fh2_draw.h"\n#include "fh2_warm.h"\n#include "fh2_indices.h"\n')

if console:
    # The native interpreter uses the exact same read-pointer signal as the
    # Xenos implementation. A waiter registers, snapshots the sequence and
    # rechecks the guest pointer before entering svcWaitForAddress.
    edit('nativo/nfsmw_espera_anillo.cpp',
         block('void AvisarProgresoAnillo() {','bool EsperarProgresoAnillo(',
              '''extern "C" std::atomic<uint32_t> rex_cp_rptr_seq, rex_cp_rptr_waiters;
void AvisarProgresoAnillo() {
  rex_cp_rptr_seq.fetch_add(1, std::memory_order_seq_cst);
  if (rex_cp_rptr_waiters.load(std::memory_order_seq_cst)) fh2load::wakeRing();
}

'''),prefix='#include <fh2_loading.h>\n')
    edit('nativo/nfsmw_nativo_ganchos.cpp',
         ('  const uint8_t* p = base + direccion;', '''  const auto start=fh2mem::offset(direccion);
  if (start > fh2mem::bytes - 24 || fh2mem::offset(direccion+23)!=start+23) return nullptr;
  const uint8_t* p = base + start;'''),
         ('if (total < 24 || total > 65536 ||', 'if (total < 24 || total > 65536 || total > fh2mem::bytes - start ||'),
         ('  const uint32_t fisico = (destino & 0x1FFFFFFFu) + (destino >= 0xE0000000u ? 0x1000u : 0u);',
          '''  if (!objeto || !destino) return;
  const uint32_t fisico = ((destino & 0x1FFFFFFFu) + (destino >= 0xE0000000u ? 0x1000u : 0u)) & 0x1FFFFFFFu;'''),
          prefix='#include <fh2_memory.h>\n')
    def strip_diagnostics(s):
        s=s[:s.index('// Diagnostics: the words of a bound VS object')]
        s=s[:s.index('  // Diagnostics: the object')]+'}\n\n'+s[s.index('// The vertex fetch patcher'):]
        s=s.replace('  const uint32_t contenedor = ctx.r3.u32;\n','')
        for n in ('82B70280','82B70468','8241ACA0'):
            m='REX_HOOK_RAW(sub_'+n+') {'
            assert s.count(m)==1
            s=s.replace(m,m+'\n  if (!fh2vk::active.load(std::memory_order_relaxed)) { __imp__sub_'+n+'(ctx,base); return; }')
        return s
    edit('fh2_nativo_ganchos.cpp',strip_diagnostics,prefix=native)
edit('nativo/nfsmw_nativo_shaders.h',uniforms.header,formats.header,materials.header)
edit('nativo/nfsmw_nativo_shaders.cpp',lambda s:uniforms.shaders(s,console),formats.shaders,materials.shaders)
print('Staged FH2 native renderer for', 'Ounce' if console else 'host')
