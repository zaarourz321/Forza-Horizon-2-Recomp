"""Connect the SDK's ZeroFG and depth interpolation to pacing and actual presentation counts."""
from pathlib import Path

def stage(console):
    # First picture reuses the camera search's CleanBuf header. ComputeBarrier
    # alone cannot order the two fills or the search reads before a transfer.
    df=Path("sdk/thirdparty/zerofg/src/df/df_context.cc")
    source=df.read_text(encoding="utf-8")
    anchor="      // In CleanBuf (df_common.glsl), the cut at word 14 belongs to the pair."
    fix="""      // FH2 Ounce modification: complete camera search and header fill before reuse.
      if (product_ && first) {
        MemoryBarrier(cmd, kCompute | VK_PIPELINE_STAGE_2_TRANSFER_BIT,
                      VK_ACCESS_2_SHADER_WRITE_BIT | VK_ACCESS_2_TRANSFER_WRITE_BIT,
                      VK_PIPELINE_STAGE_2_TRANSFER_BIT, VK_ACCESS_2_TRANSFER_WRITE_BIT);
      }
"""
    if fix not in source:
        assert source.count(anchor)==1
        df.write_bytes(source.replace(anchor,fix+anchor).encode("utf-8"))
    root=Path('sdk/src/ui')
    p=root/'vulkan/vulkan_presenter.cpp'
    s=p.read_text(encoding='utf-8')
    if '// FH2 interpolation accounting' not in s:
        # The original intermediate_painted_ is set only if the new image
        # replaced the normal one. Debug duplicate paints have no output.
        s='#include <fh2_fg.h>\n'+s
        marker='  const uint64_t real_sequence =' if console else '  dfn.vkCmdEndRenderPass(draw_command_buffer);'
        before=s.index(marker,s.index('    ExecuteUIDrawersFromUIThread(ui_draw_context);'))
        s=s[:before]+'''  // FH2 interpolation accounting
  const uint64_t synthetic_id = swapchain_image_pass_begun && intermediate_painted_ &&
      guest_output_image && guest_output_image==frame_gen_.output ? frame_gen_.output_sequence : 0;
'''+s[before:]
        if console:
            prev='''    FH2FrameAccepted(real_sequence, uint64_t(std::chrono::duration_cast<std::chrono::microseconds>(
        std::chrono::steady_clock::now().time_since_epoch()).count()));'''
            assert s.count(prev)==1
            s=s.replace(prev,'''    const auto now_us=uint64_t(std::chrono::duration_cast<std::chrono::microseconds>(
        std::chrono::steady_clock::now().time_since_epoch()).count());
    FH2FrameAccepted(real_sequence,now_us);
    fh2fg::accepted(synthetic_id,now_us);''')
        else:
            before=s.index('  /*\n   * Request the next frame')
            s=s[:before]+'''  if ((present_result == VK_SUCCESS || present_result == VK_SUBOPTIMAL_KHR) &&
      fh2fg::running()) {
    const auto now_us=uint64_t(std::chrono::duration_cast<std::chrono::microseconds>(
        std::chrono::steady_clock::now().time_since_epoch()).count());
    fh2fg::accepted(synthetic_id,now_us);
    static uint64_t lastReport{};
    if(now_us-lastReport>5000000) {
      REXLOG_INFO("[FH2 FG] {} unique extra, {} fps",fh2fg::sent.load(),fh2fg::exported.load());
      lastReport=now_us;
    }
  }
'''+s[before:]
        p.write_bytes(s.encode())
    p=root/'presenter.cpp'
    s=p.read_text(encoding='utf-8')
    if '#include <fh2_fg.h>' not in s:
        s='#include <fh2_fg.h>\n'+s
        start=s.index('void Presenter::StartPaintThreadFromUIThread()')
        pos=s.index('  if (!paint_thread_) {',start)+len('  if (!paint_thread_) {')
        s=s[:pos]+'''
    if(REXCVAR_GET(present_frame_gen))fh2fg::failed.store(true,std::memory_order_release);'''+s[pos:]
        if not console:
            # Host reference harness uses the existing SDK command line.
            pos=s.index('  paint_thread_activo_.store(true,',start)
            s=s[:pos]+'  if(REXCVAR_GET(present_frame_gen))fh2fg::requested.store(30);\n'+s[pos:]
        marker='  if (rendirse && paint_thread_activo_.exchange(false)) {'
        assert s.count(marker)==1
        s=s.replace(marker,marker+'''
    if(REXCVAR_GET(present_frame_gen))fh2fg::failed.store(true,std::memory_order_release);''')
        p.write_bytes(s.encode())
    p=root/'vulkan/vulkan_presenter_frame_gen.cpp'
    s=p.read_text(encoding='utf-8')
    if 'fh2fg::recordedEngine.store(' not in s:
        assert s.count('fg.output_sequence = sequence;')==2 and 'FrameGenRecordZeroFg' in s
        s=s.replace('fg.output_sequence = sequence;', 'fg.output_sequence = sequence;\n  fh2fg::recordedEngine.store(fg.zerofg_active?2u:1u,std::memory_order_relaxed);')
        p.write_bytes(s.encode())
    if '#include <fh2_fg.h>' not in s:
        assert s.count('    fg.failed = true;')==2
        s='#include <fh2_fg.h>\n'+s.replace('    fg.failed = true;',
            '    fg.failed = true;\n    fh2fg::failed.store(true,std::memory_order_release);')
        s=s.replace('return REXCVAR_GET(present_frame_gen) && !frame_gen_.failed;',
            'return REXCVAR_GET(present_frame_gen) && !fh2fg::failed.load(std::memory_order_acquire) && !frame_gen_.failed;')
        p.write_bytes(s.encode())
