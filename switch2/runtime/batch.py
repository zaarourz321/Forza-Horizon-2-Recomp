"""Reduce per-mesh CPU work without changing shader code or frame fences."""
from pathlib import Path
import shutil
root=Path(__file__).parent
shutil.copyfile(root/'fh2_batch.h','sdk/include/fh2_batch.h')
vulkan=Path('sdk/src/graphics/vulkan')
stream=vulkan/'deferred_command_buffer.cpp'
header=Path('sdk/include/rex/graphics/vulkan/deferred_command_buffer.h')
cp=vulkan/'command_processor.cpp'

def replace(text,old,new):
    if text.count(old)!=1:
        raise ValueError((old,text.count(old)))
    return text.replace(old,new)

# Preserve the full existing serialized command format. Enable inlining
# and avoid vector resize + zero fill on every record/execute cycle.
c=stream.read_text()
h=header.read_text()
i=c.index('void* DeferredCommandBuffer::WriteCommand(')
j=c.index('\n}',i)+2
writer=replace(c[i:j],'void* DeferredCommandBuffer::','inline void* ')
writer=replace(writer,'''  size_t offset = command_stream_.size();
  command_stream_.resize(offset + kCommandHeaderSizeElements + arguments_size_elements);
  CommandHeader& header = *reinterpret_cast<CommandHeader*>(command_stream_.data() + offset);''',
'''  uintmax_t* storage=command_stream_.claim(kCommandHeaderSizeElements + arguments_size_elements);
  CommandHeader& header = *reinterpret_cast<CommandHeader*>(storage);''')
writer=replace(writer,'command_stream_.data() + (offset + kCommandHeaderSizeElements)',
                      'storage + kCommandHeaderSizeElements')
c=c[:i]+c[j:]
c=replace(c,'command_stream_.reserve(initial_size / sizeof(uintmax_t));',
            'command_stream_.init(initial_size / sizeof(uintmax_t));')
c=replace(c,'command_stream_.clear();','command_stream_.reset();\n  fh2_indices_.reset();')
c=replace(c,'command_stream_.data();','command_stream_.words.data();')
c=replace(c,'command_stream_.size();','command_stream_.used;')
h=replace(h,'#include <vector>','#include <vector>\n#include <fh2_batch.h>')
h=replace(h,'  std::vector<uintmax_t> command_stream_;',
            '  fh2batch::Stream command_stream_;\n  fh2batch::Indices<VkBuffer,VkIndexType> fh2_indices_;')
h=replace(h,'  void* WriteCommand(Command command, size_t arguments_size_bytes);',
            '  '+writer.replace('\n','\n  '))
h=replace(h,'    auto& args = *reinterpret_cast<ArgsVkBindIndexBuffer*>(',
            '''    if (!fh2_indices_.bind(buffer,index_type,offset)) return;
    auto& args = *reinterpret_cast<ArgsVkBindIndexBuffer*>(''')
stream.write_text(c)
header.write_text(h)

s=cp.read_text()
s=replace(s,'''    deferred_command_buffer_.CmdVkBindIndexBuffer(
        index_buffer.first, index_buffer.second,''',
'''    uint64_t byte_offset = index_buffer.second;
    const auto first_index=fh2batch::Indices<VkBuffer,VkIndexType>::first(
        byte_offset,primitive_processing_result.host_index_format == xenos::IndexFormat::kInt16 ? 2u : 4u,
        primitive_processing_result.host_draw_vertex_count);
    deferred_command_buffer_.CmdVkBindIndexBuffer(
        index_buffer.first, byte_offset,''')
s=replace(s,'''    deferred_command_buffer_.CmdVkDrawIndexed(primitive_processing_result.host_draw_vertex_count, 1,
                                              0, 0, 0);''',
'''    deferred_command_buffer_.CmdVkDrawIndexed(primitive_processing_result.host_draw_vertex_count, 1,
                                              first_index, 0, 0);''')
# This function also writes scratch, coherency and fetch registers. Preserve
# every write and restrict the test for unchanged data to pure shader constants.
s=replace(s,'''  CommandProcessor::WriteRegister(index, value);

  if (index >= XE_GPU_REG_SHADER_CONSTANT_000_X''',
'''  const bool same_constant=((index >= XE_GPU_REG_SHADER_CONSTANT_000_X &&
                             index <= XE_GPU_REG_SHADER_CONSTANT_511_W) ||
                            (index >= XE_GPU_REG_SHADER_CONSTANT_BOOL_000_031 &&
                             index <= XE_GPU_REG_SHADER_CONSTANT_LOOP_31)) &&
                           register_file_->values[index]==value;
  CommandProcessor::WriteRegister(index, value);
  if (same_constant) return;

  if (index >= XE_GPU_REG_SHADER_CONSTANT_000_X''')
for last in ['SHADER_CONSTANT_511_W','SHADER_CONSTANT_LOOP_31']:
    s=replace(s,f'''      end_index <= XE_GPU_REG_{last}) {{
    memory::copy_and_swap(register_file_->values + start_index, base, num_registers);''',
                f'''      end_index <= XE_GPU_REG_{last}) {{
    if (!fh2batch::upload(register_file_->values + start_index,base,num_registers)) return;''')
s=replace(s,'''  if (IsReadbackMemexportEnabled(REXCVAR_GET(vulkan_readback_memexport)) &&
      !memexport_ranges_.empty()) {''',
'''  if (!memexport_ranges_.empty() &&
      IsReadbackMemexportEnabled(REXCVAR_GET(vulkan_readback_memexport))) {''')
cp.write_text(s)

# At most one depth attachment plus four color attachments. Insert them
# directly in ascending order at collection time. Keys still break ties by
# slot, just as the original std::sort(pair) did.
targets=vulkan.parent/'pipeline/render_target/cache.cpp'
t=replace(targets.read_text(),'''    edram_bases_sorted[edram_bases_sorted_count++] =
        std::make_pair(edram_bases[rt_index], rt_index);
  }
  std::sort(edram_bases_sorted, edram_bases_sorted + edram_bases_sorted_count);''',
'''    if (rt_index > xenos::kMaxColorRenderTargets ||
        edram_bases_sorted_count > xenos::kMaxColorRenderTargets) return false;
    const auto key = std::make_pair(edram_bases[rt_index], rt_index);
    uint32_t at=edram_bases_sorted_count++;
    while (at && key < edram_bases_sorted[at-1]) {
      edram_bases_sorted[at]=edram_bases_sorted[at-1];
      --at;
    }
    edram_bases_sorted[at]=key;
  }''')
targets.write_text(t)

# Match the CPU draw extent estimator to the shader's packed attributes.
# The low component of each word starts at bit zero. The original unsigned
# path always read that component even for the higher positions.
interpreter=vulkan.parent/'pipeline/shader/interpreter.cpp'
i=replace(interpreter.read_text(),'uint32_t packed_widths[4], packed_offsets[4];',
          'uint32_t packed_widths[4]{}, packed_offsets[4]{};')
i=replace(i,'result[i] = float(packed_dwords[i >> 1] & ((UINT32_C(1) << packed_widths[i]) - 1));',
          'result[i] = float((packed_dwords[i >> 1] >> packed_offsets[i]) & ((UINT32_C(1) << packed_width) - 1));')
interpreter.write_text(i)
fetch=vulkan.parent/'pipeline/shader/spirv_translator_fetch.cpp'
t=replace(fetch.read_text(),'float packed_scales[4];','float packed_scales[4]{};')
t=replace(t,'packed_scales_same &= extracted_width != extracted_widths[0];',
          'packed_scales_same &= extracted_width == extracted_widths[0];')
fetch.write_text(t)

# A release build compiles out the diagnostic assertion. Fall back to a
# conservative barrier for any unrecognized state instead of undefined masks.
cache=vulkan/'render_target_cache.cpp'
cache.write_text(replace(cache.read_text(),'      assert_unhandled_case(usage);',
'''      assert_unhandled_case(usage);
      stage_mask_out = VK_PIPELINE_STAGE_ALL_COMMANDS_BIT;
      access_mask_out = VK_ACCESS_MEMORY_READ_BIT | VK_ACCESS_MEMORY_WRITE_BIT;
      break;'''))
