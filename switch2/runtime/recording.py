"""Stage an ordered draw stream without changing render passes or their data.

Both the PC verification build and Ounce run the same code. This adapter has
strict source assertions so changes in the pinned native backend need review.
"""
import re

def targets(text):
    # Every use of the primary for a direct Vulkan operation (including
    # timestamps, predication and end/submit) returns ownership to the ring.
    # Merely fetching its value in ComandosTrabajo does not touch the pool.
    s=text.replace('  ~DestinosVulkan() override {','''  void WaitDraws() {
    if (dibujos_) dibujos_->DrainDraws();
  }
  VkCommandBuffer DirectWork() {
    WaitDraws();
    return comandos_trabajo_;
  }
  ~DestinosVulkan() override {
    WaitDraws();''')
    before=s.count('comandos_trabajo_')
    s,n=re.subn(r'\bcomandos_trabajo_(?=[,)])','DirectWork()',s)
    assert n>48 and s.count('comandos_trabajo_')==before-n, n
    # Allocation and reset touch the same externally-synchronized command pool.
    s=s.replace('    dfn_.vkResetCommandPool(device_, ranura.pool_trabajo, 0);',
      '    WaitDraws();\n    dfn_.vkResetCommandPool(device_, ranura.pool_trabajo, 0);')
    s=s.replace('      reserva.commandPool = ranura.pool_trabajo;',
      '      WaitDraws();\n      reserva.commandPool = ranura.pool_trabajo;')
    return s

def draws(s,console):
    def replace(a,b,n=1):
        nonlocal s
        assert s.count(a)==n,(a,s.count(a))
        s=s.replace(a,b)
    replace('#include "nfsmw_nativo_dibujos.h"', '''#include "nfsmw_nativo_dibujos.h"
#include "fh2_record.h"
#include "fh2_schedule.h"''')
    replace('    dibujados_al_enviar_ = dibujados_;\n#endif',
            '    dibujados_al_enviar_ = dibujados_;\n    fh2_first_submit_=true;\n#endif')
    replace('  uint64_t dibujados_al_enviar_ = 0;',
            '  bool fh2_first_submit_=true;\n  uint64_t dibujados_al_enviar_ = 0;')
    replace('if (fh2_envio_parcial_ > 0 && dibujados_ - dibujados_al_enviar_ >= uint64_t(fh2_envio_parcial_)) {',
            'if (fh2sched::send(dibujados_-dibujados_al_enviar_,fh2_envio_parcial_,fh2_first_submit_'+(',fh2vk::firstBatch' if console else '')+')) {')
    replace('      if (contexto_->EnviarParcial()) {\n        dibujados_al_enviar_ = dibujados_;',
            '      if (contexto_->EnviarParcial()) {\n        fh2_first_submit_=false;\n        dibujados_al_enviar_ = dibujados_;')
    replace('REXCVAR_DEFINE_BOOL(fh2_nativo_cache_vertices,',
      '''REXCVAR_DEFINE_BOOL(fh2_record_worker, false, "FH2", "Record compatible Vulkan draws on a dedicated thread")
    .lifecycle(rex::cvar::Lifecycle::kInitOnly);
REXCVAR_DEFINE_BOOL(fh2_nativo_cache_vertices,''')
    replace('  ~DibujosVulkanImpl() override {','''  fh2record::Queue recording_;
  void DrainDraws() override { recording_.drain(); }
  VkCommandBuffer DirectDraw(VkCommandBuffer cb) {
    recording_.drain();
    return cb;
  }
  ~DibujosVulkanImpl() override {
    recording_.stop();''')
    replace('  bool Inicializar() {', '''  bool Inicializar() {
    if (REXCVAR_GET(fh2_record_worker)) {
      bool ok='''+('fh2vk::canRecord() && ' if console else '')+'''recording_.start(dfn_,[] {
        rex::thread::set_current_thread_name("FH2 VK commands");
'''+('        fh2vk::initRecorder();\n' if console else '')+'''      });
      REXLOG_INFO("[FH2] command recorder {}",ok?"ready":"unavailable, using inline driver");
    }''')
    replace('    precalentado_informe_ = ahora;', '''    precalentado_informe_ = ahora;
    if (recording_.enabled) {
      const auto& cc=recording_.total;
      REXLOG_INFO("[FH2] command recording queued={} batches={} waited={} largest={} drain={:.2f}ms local={}",
          cc.draws,cc.batches,cc.blocked,cc.largest,double(cc.waitNS)*1e-6,cc.inlineTail);
    }''')
    # Between here and the draw itself nothing can end or switch the pass.
    # Bindless heap rebinding, non-UBO pushes, all extended dynamic state,
    # the first few draws in each pass and any queries use inline calls.
    lo=s.index('    if (pipeline != pipeline_enlazado_) {')
    hi=s.index('    if (consulta_visibilidad != UINT32_MAX) {\n      contexto_->TerminarConsultaVisibilidad',lo)
    seg=s[lo:hi]
    assert seg.count('dfn_.vkCmd')==13,seg.count('dfn_.vkCmd')
    assert seg.count('if (!sets_enlazados_)')==1
    assert seg.count('if (eds_modo_')==1
    assert seg.count('if (!usar_ubo_)')==1
    assert seg.count('if (lee_reflejo)')==1
    assert seg.count('contexto_->')==4,seg.count('contexto_->')
    assert 'bufer_indices, 0, tipo_indices' in seg
    assert '1, uint32_t(offset_indices / (indices_de_16 ? 2 : 4))' in seg
    assert 'cmd, cuenta, 1, base_cero ? primer_vertice : 0, 0' in seg
    assert 'cmd, span.first, span.count,' in seg
    assert 'cmd, 0, 1, &viewport' in seg and 'cmd, 0, 1, &tijera_final' in seg
    assert 'cmd, VK_PIPELINE_BIND_POINT_GRAPHICS, layout_pipeline_, conjunto_ubo_, 1,' in seg
    assert '&sets_ubo_[ranura_actual_], 3, offsets_ubo.data()' in seg
    seg=seg.replace('dfn_.vkCmd','calls.vkCmd')
    seg=seg.replace('calls.vkCmdPushConstants','dfn_.vkCmdPushConstants')
    seg=seg.replace('calls.vkCmdBindDescriptorSets(cmd, VK_PIPELINE_BIND_POINT_GRAPHICS, layout_pipeline_, 0,',
                    'dfn_.vkCmdBindDescriptorSets(cmd, VK_PIPELINE_BIND_POINT_GRAPHICS, layout_pipeline_, 0,')
    seg=seg.replace('fh2draw::stencil(dfn_, cmd, frente','calls.stencil(cmd, frente')
    assert 'calls.stencil' in seg
    s=s[:lo]+'''    const bool canQueue = dibujos_en_pase_ >= 4 && !eds_modo_ && usar_ubo_ && sets_enlazados_
        && !oclusion_abierta_ && consulta_oclusion_==UINT32_MAX && !diag_estadisticas_dibujo_
        && !lee_reflejo && !(testigo_pendiente_ && ps && ps->shader && ps->shader->huella == kHuellaComposicion)
        && entrada->enlaces.size()<=16;
    fh2record::Writer calls(dfn_,recording_,cmd,canQueue);
'''+seg+s[hi:]
    # Direct render-pass calls, copies, sky, barriers. Uploads have their
    # own pool and never touch the work buffer. Extended state and the
    # manually loaded depth-clear entry point also pass this boundary.
    s,n=re.subn(r'(dfn_\.vkCmd\w+\(|borrar_profundidad_ms_\()((?:pase_)?comandos_?|cmd)(?=[,)])',
                r'\1DirectDraw(\2)',s)
    assert n>=18,n
    return s
