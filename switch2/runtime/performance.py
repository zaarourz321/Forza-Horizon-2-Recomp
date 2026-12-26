"""Switch 2 presentation, world data and CPU-side graphics optimizations.

Run once after waits.py. Only modify the private build tree, never the disc.
"""
from pathlib import Path
import shutil
root=Path(__file__).parent
for name in ['fh2_frames.h','fh2_hud.inc','fh2_quality.h']:
    shutil.copyfile(root/name,Path('sdk/include')/name)

def edit(file,*pairs):
    path=Path(file)
    text=path.read_text()
    for source,dest in pairs:
        if text.count(source)!=1:
            raise ValueError((file,source,text.count(source)))
        text=text.replace(source,dest)
    path.write_text(text)

# Register on the UI thread and let the last visible toast detach on expiry.
# AddDialog is idempotent. RemoveDialog supports detaching inside the Draw
# loop and does not delete the shared object, its glyphs or the icon cache.
edit('sdk/src/ui/rex_app.cpp',
     ('                achievement_notification_->Push(copia);',
      '''                imgui_drawer_->AddDialog(achievement_notification_.get());
                achievement_notification_->Push(copia);'''))
edit('sdk/src/ui/overlay/achievement_toast.cpp',
     ('''    if (queue_.empty()) {
      return;
    }
    toast = queue_.front();''',
      '''    if (queue_.empty()) {
      imgui_drawer()->RemoveDialog(this);
      return;
    }
    toast = queue_.front();'''))

# The guest mailbox already provides a monotonically increasing ID. Host UI
# paints can reuse the same ID. Do not count one until the driver accepts it.
edit('sdk/src/ui/vulkan/vulkan_presenter.cpp',
     ('#include <rex/ui/vulkan/util.h>',
      '#include <rex/ui/vulkan/util.h>\n#include <fh2_hud.inc>'),
     ('''    ExecuteUIDrawersFromUIThread(ui_draw_context);
  }

  dfn.vkCmdEndRenderPass(draw_command_buffer);''',
      '''    ExecuteUIDrawersFromUIThread(ui_draw_context);
  }

  const uint64_t real_sequence = swapchain_image_pass_begun && guest_output_image &&
      guest_output_image != frame_gen_.output ? guest_output_properties.sequence : 0;
  FH2DrawFPS(draw_command_buffer,dfn.vkCmdClearAttachments,paint_context_.swapchain_extent.width,
             paint_context_.swapchain_extent.height,fh2perf::meter.fps);
  dfn.vkCmdEndRenderPass(draw_command_buffer);'''),
     ('    fh2load::tick(fh2load::stats.presents);',
      '''    FH2FrameAccepted(real_sequence, uint64_t(std::chrono::duration_cast<std::chrono::microseconds>(
        std::chrono::steady_clock::now().time_since_epoch()).count()));
    fh2load::tick(fh2load::stats.presents);'''))

# Limit the alias to exact, read-only bank opens seen in the console logs.
edit('sdk/src/kernel/xboxkrnl/xboxkrnl_io.cpp',
     ('!root_entry && target_path == "AMB_Amalfi.fsb" &&',
      '!root_entry && (target_path == "AMB_Amalfi.fsb" || target_path == "AMB_Festival.fsb" || target_path == "AMB_Castiglione.fsb") &&'),
     (r'    target_path = "game:\\media\\audio\\tracks\\Anthem\\AMB_Amalfi.fsb";',
      r'''    target_path = target_path == "AMB_Castiglione.fsb"
        ? "game:\\media\\audio\\tracks\\Anthem\\AMB_Castiglione.fsb"
        : target_path == "AMB_Festival.fsb"
        ? "game:\\media\\audio\\tracks\\Anthem\\AMB_Festival.fsb"
        : "game:\\media\\audio\\tracks\\Anthem\\AMB_Amalfi.fsb";'''))

# Use the ARM port's world settings implementation. Do not write into game/.
# Read complete input, reuse a matching cached copy, and check close errors.
world=Path('app/src/fh2_mundo.cpp')
edit(world,('void Fh2MundoAplicar(', 'bool Fh2MundoAplicar('),
     ('  if (!vfs || !fh2::ReadGuestEntry(vfs->ResolvePath(kGamePath), xml)) {',
      '''  auto* entry=vfs ? vfs->ResolvePath(kGamePath) : nullptr;
  if (!entry || !entry->size() || entry->size()>1024*1024 ||
      !fh2::ReadGuestEntry(entry, xml) || xml.size()!=entry->size()) {'''),
     ('    return;\n  }\n  rex::filesystem::VirtualFileSystem* vfs',
      '    return runtime!=nullptr;\n  }\n  rex::filesystem::VirtualFileSystem* vfs'),
     ('  {\n    std::ofstream out(folder / kFileName, std::ios::binary | std::ios::trunc);',
      '''  if (ec) return false;
  const auto path=folder/kFileName;
  const auto current=[&]() {
    std::ifstream cache(path,std::ios::binary | std::ios::ate);
    if (!cache || cache.tellg()!=std::streamoff(xml.size())) return false;
    cache.seekg(0);
    std::string contents(xml.size(),' ');
    return cache.read(contents.data(),std::streamsize(contents.size())) && contents==xml;
  };
  if (!current()) {
    std::ofstream out(path, std::ios::binary | std::ios::trunc);'''),
     ('    out.write(xml.data(), std::streamsize(xml.size()));',
      '    out.write(xml.data(), std::streamsize(xml.size()));\n    out.close();'),
     ('              reflections, shadows, crowd, folder.string());',
      '              reflections, shadows, crowd, folder.string());\n  return true;'))
w=world.read_text()
assert w.count('  return;')==3
world.write_text(w.replace('  return;','  return false;'))
