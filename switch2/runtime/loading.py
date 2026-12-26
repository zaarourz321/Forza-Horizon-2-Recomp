"""Apply the FH2 loading and rendering changes after the Ounce memory port."""
from pathlib import Path
import shutil

root=Path(__file__).parent
shutil.copyfile(root/'fh2_loading.h','sdk/include/fh2_loading.h')
shutil.copyfile(root/'stream.cpp','stream.cpp')

# Adapt the three related FH2 one-tile hooks together. The Android shared
# library discovery and Linux futex path are replaced in stream.cpp.
src=Path('app/src/fh2_desempenho.cpp').read_text()
# stream.cpp supplies the display-only adaptation of upstream fh2_pow.
if '// POW (sub_82448CA8)' in src:
    assert src.rstrip().endswith('}') and src.count('REX_HOOK_RAW(sub_82448CA8)')==1
    src=src.split('// POW (sub_82448CA8)',1)[0].rstrip()+'\n'
a=src.index('struct ReadPointerSignal')
b=src.index('// ONE TILE INSTEAD OF THREE')
src=src[:a]+'} // namespace\n\n'+src[b:]
src=src.replace('#include <dlfcn.h>','#include <fh2_memory.h>\n#include <fh2_loading.h>')
src=src.replace('base + address, sizeof(value)', 'base + fh2mem::offset(address), sizeof(value)')
src=src.replace('base + address, &value','fh2mem::store<4>(base, address), &value')
assert 'base + address' not in src
src=src.replace('  uint32_t saved[4];', '  fh2load::tick(fh2load::stats.merged);\n  uint32_t saved[4];')
assert src.count('fh2load::tick')==1
# No render-mode override. Keeping the game's setup avoids changing its depth layout.
src=src[:src.index('// RENDER MODE (investigation)')]+src[src.index('REXCVAR_DEFINE_INT32(fh2_reflexo_faces'):]
Path('fh2_render.inc').write_text(src)

def patch(file,*pairs):
    path=Path('sdk/src')/file
    text=path.read_text()
    for anchor,new in pairs:
        if text.count(anchor)!=1: raise ValueError((file,anchor,text.count(anchor)))
        text=text.replace(anchor,new)
    path.write_text('#include <fh2_loading.h>\n'+text)

patch('system/xfile.cpp',
    ('''            if (byte_offset) {
              position_ = byte_offset;
            }
            position_ += bytes_read;''',
     '''            // ReadInternal already resolved the current-position sentinel above.
            position_ = byte_offset + bytes_read;'''))
patch('graphics/command_processor.cpp',
    ('  rex_cp_rptr_seq.fetch_add(1, std::memory_order_seq_cst);',
     '''  rex_cp_rptr_seq.fetch_add(1, std::memory_order_seq_cst);
  if (rex_cp_rptr_waiters.load(std::memory_order_seq_cst)) fh2load::wakeRing();'''))
patch('graphics/vulkan/command_processor.cpp',
    ('  static const bool firstSwap =','  fh2load::tick(fh2load::stats.swaps);\n  static const bool firstSwap ='),
    ('  static const bool firstDraw =','  fh2load::tick(fh2load::stats.draws);\n  static const bool firstDraw ='),
    ('  if (skip_present_due_async_placeholder) {','  if (skip_present_due_async_placeholder) {\n    fh2load::tick(fh2load::stats.placeholders);'))
patch('ui/vulkan/vulkan_presenter.cpp',
    ('    static const bool first = (FH2BootEvent("OunceVK accepted first present")',
     '    fh2load::tick(fh2load::stats.presents);\n    static const bool first = (FH2BootEvent("OunceVK accepted first present")'))
patch('graphics/vulkan/pipeline_cache.cpp',
    ('  VkResult create_result = dfn.vkCreateGraphicsPipelines(device, VK_NULL_HANDLE, 1,',
     '''  fh2load::tick(fh2load::stats.compiling);
  VkResult create_result = dfn.vkCreateGraphicsPipelines(device, VK_NULL_HANDLE, 1,'''),
    ('  if (create_result != VK_SUCCESS) {','  fh2load::tick(fh2load::stats.compiled);\n  if (create_result != VK_SUCCESS) {'))
patch('ui/windowed_app_context_switch.cpp',
    ('  while (!HasQuitFromUIThread()) {','  while (!HasQuitFromUIThread()) {\n    fh2load::poll();'))
patch('kernel/xboxkrnl/xboxkrnl_io.cpp',
    ('  // Attempt open (or create).\n  rex::filesystem::File* vfs_file;',
     r'''  // First-run intro asks for the bank by basename without a root handle.
  using FA = rex::filesystem::FileAccess;
  if (!root_entry && target_path == "AMB_Amalfi.fsb" &&
      creation_disposition == static_cast<uint32_t>(rex::filesystem::FileDisposition::kOpen) &&
      !(desired_access & (FA::kGenericWrite | FA::kGenericAll | FA::kFileWriteData | FA::kFileAppendData))) {
    target_path = "game:\\media\\audio\\tracks\\Anthem\\AMB_Amalfi.fsb";
  }
  // Attempt open (or create).
  rex::filesystem::File* vfs_file;'''),
    ('      AnotarLectura(io_fin_us - io_inicio_us, bytes_read, file->path(), desplazamiento);',
     '''      fh2load::tick(fh2load::stats.reads);
      fh2load::tick(fh2load::stats.bytes, bytes_read);
      if (!XSUCCEEDED(result) && result != X_STATUS_END_OF_FILE) fh2load::tick(fh2load::stats.failed);
      AnotarLectura(io_fin_us - io_inicio_us, bytes_read, file->path(), desplazamiento);'''))
