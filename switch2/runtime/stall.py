"""Ounce: keep GPU interrupts independent of memory callbacks and instrument hangs."""
from pathlib import Path
import shutil
root=Path(__file__).parent
shutil.copyfile(root/'fh2_stall.h','sdk/include/fh2_stall.h')
def patch(file,*pairs):
    path=Path('sdk/src')/file
    text=path.read_text()
    for anchor,new in pairs:
        if text.count(anchor)!=1: raise ValueError((file,anchor,text.count(anchor)))
        text=text.replace(anchor,new)
    path.write_text('#include <fh2_stall.h>\n'+text)
def before(anchor,code):
    return anchor,code+'\n'+anchor

# Only GraphicsSystem calls ExecuteInterrupt. Serialize the two interrupt sources
# without holding the memory/kernel lock while the guest acquires its D3D spinlock.
patch('system/function_dispatcher.cpp',
    ('''  // Hold the global lock during interrupt dispatch.
  auto global_lock = global_critical_region_.Acquire();''',
     '''  ++fh2stall::irqWaiting;
  std::lock_guard<std::recursive_mutex> irqLock(fh2stall::interrupts);
  --fh2stall::irqWaiting;
  fh2stall::irqSource.store(arg_count ? uint32_t(args[0]) : UINT32_MAX);
  struct Active { Active(){++fh2stall::irqActive;} ~Active(){--fh2stall::irqActive;} } active;'''),
    ('''  if (!Execute(thread_state, address)) {
    return 0xDEADBABE;
  }

  // Restore TLS ptr.
  memory::store_and_swap<uint32_t>(pcr_address, old_tls_ptr);

  return ctx->r3.u64;''',
     '''  const bool completed = Execute(thread_state, address);
  memory::store_and_swap<uint32_t>(pcr_address, old_tls_ptr);
  return completed ? ctx->r3.u64 : 0xDEADBABE;'''))
patch('graphics/graphics_system.cpp',
    ('  DispatchInterruptCallback(0, 2);','''  ++fh2stall::vblank;
  DispatchInterruptCallback(0, 2);
  ++fh2stall::vblankDone;'''))

patch('graphics/command_processor.cpp',
    ('void FutexWake(std::atomic<uint32_t>& word) {\n#if defined(__linux__)',
     '''void FutexWake(std::atomic<uint32_t>& word) {
#if defined(__SWITCH__)
  fh2stall::wake(word);
#elif defined(__linux__)'''),
    ('void FutexWait(std::atomic<uint32_t>& word, uint32_t expected, int64_t nanoseconds) {\n#if defined(__linux__)',
     '''void FutexWait(std::atomic<uint32_t>& word, uint32_t expected, int64_t nanoseconds) {
#if defined(__SWITCH__)
  fh2stall::wait(word, expected, nanoseconds);
#elif defined(__linux__)'''),
    before('    while (!pending_fns_.empty()) {','    fh2stall::set(fh2stall::cp,"dispatch");'),
    before('      CpTimer idle_timer(g_cp_times.idle_ns);',
           '''      fh2stall::read.store(read_ptr_index_); fh2stall::write.store(write_ptr_index);
      fh2stall::set(fh2stall::cp,"empty-ring");'''),
    before('    read_ptr_index_ = ExecutePrimaryBuffer(read_ptr_index_, write_ptr_index);',
           '''    fh2stall::read.store(read_ptr_index_); fh2stall::write.store(write_ptr_index);
    fh2stall::set(fh2stall::cp,"commands");'''),
    before('  // Type-3 packet.\n  uint32_t opcode = (packet >> 8) & 0x7F;',
           '  fh2stall::packet.store(packet,std::memory_order_relaxed);'),
    before('  // Timed from the first check that fails.',
           '''  fh2stall::Stage scope(fh2stall::cp,is_memory ? "wait-memory" : "wait-register");
  fh2stall::waitAddress.store(poll_reg_addr); fh2stall::waitRef.store(ref); fh2stall::waitMask.store(mask);'''),
    ('*reinterpret_cast<uint32_t*>(memory_->TranslatePhysical(poll_reg_addr & ~uint32_t(0x3)));',
     '__atomic_load_n(reinterpret_cast<uint32_t*>(memory_->TranslatePhysical(poll_reg_addr & ~uint32_t(0x3))), __ATOMIC_ACQUIRE);'),
    before('    if (!matched && wait_since == std::chrono::steady_clock::time_point{}) {',
           '''    fh2stall::waitValue.store(value,std::memory_order_relaxed);
    if (!matched && !worker_running_) return false;'''))

patch('graphics/vulkan/command_processor.cpp',
    before('  fh2load::tick(fh2load::stats.swaps);', '  fh2stall::Stage sw(fh2stall::cp,"swap");'),
    before('  CpTimer draw_timer(g_cp_times.draw_ns);','  fh2stall::Stage ds(fh2stall::cp,"draw");'),
    before('  bool memexport_used_pixel = pixel_shader && (pixel_shader->memexport_eM_written() != 0);',
           '''  fh2stall::lastVS.store(vertex_shader->ucode_data_hash(),std::memory_order_relaxed);
  fh2stall::lastPS.store(pixel_shader ? pixel_shader->ucode_data_hash() : 0,std::memory_order_relaxed);'''),
    before('  texture_cache_->RequestTextures(used_texture_mask);','  fh2stall::set(fh2stall::cp,"textures");'),
    before('  if (memexport_used_pixel) {',
           '''  if (pixel_shader && fh2stall::omit(vertex_shader->ucode_data_hash(),
          pixel_shader->ucode_data_hash(),memexport_used_vertex || memexport_used_pixel)) return true;'''),
    before('  if (!render_target_cache_->Update(is_rasterization_done, normalized_depth_control,',
           '  fh2stall::set(fh2stall::cp,"targets");'),
    before('  if (!pipeline_cache_->ConfigurePipeline(vertex_shader_translation, pixel_shader_translation,',
           '  fh2stall::set(fh2stall::cp,"pipeline");'),
    before('  bool pipeline_is_placeholder = false;', '  fh2stall::set(fh2stall::cp,"bindings");'),
    before('  fh2load::tick(fh2load::stats.draws);','  fh2stall::set(fh2stall::cp,"draw-finish");'),
    ('''    VkResult wait_result =
        dfn.vkWaitForFences(device, uint32_t(await_submission - submission_completed_),
                            submissions_in_flight_fences_.data(), VK_TRUE, UINT64_MAX);''',
     '''    fh2stall::Stage waiting(fh2stall::cp,"fence");
    VkResult wait_result;
    do {
      wait_result = dfn.vkWaitForFences(device,uint32_t(await_submission - submission_completed_),
                                        submissions_in_flight_fences_.data(),VK_TRUE,500000000ull);
      if (wait_result == VK_TIMEOUT) ++fh2stall::fenceTimeouts;
    } while (wait_result == VK_TIMEOUT);'''),
    before('    VkResult submit_result;\n    {',
           '''    fh2stall::Stage submitScope(fh2stall::cp,"queue-lock");
    ++fh2stall::submits;'''),
    before('        submit_result = dfn.vkQueueSubmit(queue_acquisition.queue(), 1, &submit_info, fence);',
           '        fh2stall::set(fh2stall::cp,"queue-submit");'),
    before('      g_cp_times.submits.fetch_add(1, std::memory_order_relaxed);','      ++fh2stall::complete;'))
patch('ui/vulkan/vulkan_presenter.cpp',
    before('  VkResult acquire_result = VK_SUCCESS;', '  fh2stall::Stage paintScope(fh2stall::display,"acquire");'),
    before('  switch (acquire_result) {','  fh2stall::set(fh2stall::display,"paint");'),
    before('    present_result = dfn.vkQueuePresentKHR(queue_acquisition.queue(), &present_info);',
           '    fh2stall::set(fh2stall::display,"present");'))

# Sample wait-related imports on their own threads. Never inspect a live
# PPCContext from the reporting thread, and never suspend a worker.
observe=r'''
#define FH2_WAIT_EXPORT(subroutine, function)              \
  extern "C" REX_FUNC(subroutine) {                        \
    fh2stall::Observe trace(#subroutine,ctx.r13.u32,       \
                             uint32_t(ctx.lr),ctx.r3.u32); \
    rex::ppc::HostToGuestFunction<function>(ctx, base);    \
  }                                                       \
  static rex::ppc::detail::PPCFuncRegistrar _ppc_reg_##subroutine(#subroutine,&subroutine);
'''
for name,targets in [
    ('xboxkrnl_threading',('KeWaitForSingleObject','NtWaitForSingleObjectEx','KeWaitForMultipleObjects',
                          'NtWaitForMultipleObjectsEx','NtSignalAndWaitForSingleObjectEx','KeDelayExecutionThread')),
    ('xboxkrnl_io',('NtCreateFile','NtReadFile','NtReadFileScatter'))]:
    file='kernel/xboxkrnl/'+name+'.cpp'
    source=(Path('sdk/src')/file).read_text()
    edits=[]
    for target in targets:
        old='REX_EXPORT(__imp__'+target+','
        edits.append((old,old.replace('REX_EXPORT','FH2_WAIT_EXPORT')))
    source_position=min(source.index(old) for old,_ in edits)
    for i,(old,new) in enumerate(edits):
        if source.index(old)==source_position:
            edits[i]=(old,observe+new)
            break
    if name=='xboxkrnl_threading':
        edits.append(('''  while (!rex::thread::atomic_cas(0u, self, &lock->prcb_of_owner.value)) {
    rex::thread::MaybeYield();
  }''',
        '''  unsigned attempts = 0;
  while (!rex::thread::atomic_cas(0u, self, &lock->prcb_of_owner.value)) {
    if (++attempts == 32) {
      ++fh2stall::spins;
      fh2stall::spinOwner.store(rex::byte_swap(__atomic_load_n(&lock->prcb_of_owner.value,__ATOMIC_RELAXED)));
      fh2stall::spinWaiter.store(pcr_addr);
      fh2stall::spinPC.store(uint32_t(ctx->lr));
    }
    if (attempts >= 32 && !(attempts & 15)) fh2stall::pausePoll();
    else rex::thread::MaybeYield();
  }
  if (attempts >= 32) --fh2stall::spins;'''))
    patch(file,*edits)

patch('kernel/xboxkrnl/xboxkrnl_rtl.cpp',
  before('    xeKeWaitForSingleObject(reinterpret_cast<void*>(cs.host_address()), 8, 0, 0, nullptr);',
         '''    auto* regs = XThread::GetCurrentThread()->thread_state()->context();
    fh2stall::Observe blocked("RtlEnterCriticalSection",regs->r13.u32,uint32_t(regs->lr),cs.guest_address());'''))
