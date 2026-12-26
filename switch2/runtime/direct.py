"""FH2-only Ounce backend. Applied once on top of startup.py."""
from pathlib import Path
import shutil
r=Path(__file__).parent
inc=Path('sdk/include')
shutil.copyfile(r/'fh2_memory.h',inc/'fh2_memory.h')
shutil.copyfile(r/'direct.cpp','sdk/src/core/guest_memory_switch.cpp')
p=inc/'rex/system/xmemory.h'
s=p.read_text()
i=s.index('    uint8_t* host_address = virtual_membase_ + guest_address;')
j=s.index('\n  }',i)
s=s[:i]+'''    return reinterpret_cast<T>(virtual_membase_ + fh2mem::offset(guest_address));'''+s[j:]
s=s.replace('base + guest_address + detail::PhysicalHostOffset(guest_address)',
            'base + fh2mem::offset(guest_address)')
p.write_text('#include <fh2_memory.h>\n'+s)
p=inc/'rex/ppc/function.h'
s=p.read_text()
a='''        ctx.r3.u64 =
            static_cast<uint32_t>(reinterpret_cast<size_t>(v) - reinterpret_cast<size_t>(base));'''
assert a in s
p.write_text('#include <fh2_memory.h>\n'+s.replace(a,'''        const size_t pos=reinterpret_cast<size_t>(v) - reinterpret_cast<size_t>(base);
        ctx.r3.u64 = pos >= fh2mem::physical && pos < fh2mem::bytes
            ? 0xa0000000u + uint32_t(pos - fh2mem::physical) : uint32_t(pos);'''))
p=Path('app/src/fh2_correcoes.cpp')
s=p.read_text().replace('base + address,','base + fh2mem::offset(address),')
for addr in ('malla + 98','registro + 8','registro + 9'):
    s=s.replace('base['+addr+']','base[fh2mem::offset('+addr+')]')
p.write_text('#include <fh2_memory.h>\n'+s)
p=Path('sdk/src/system/xmemory.cpp')
s=p.read_text()
def update(a,b):
    global s
    assert s.count(a)==1,a
    s=s.replace(a,b)
update('  uint32_t vE0000000_host_offset = heaps_.vE0000000.host_address_offset();',
'''  // A physical host pointer no longer carries the choice of guest alias.
  if (virtual_address >= fh2mem::physical && virtual_address < fh2mem::bytes)
    return 0xa0000000u + uint32_t(virtual_address - fh2mem::physical);
  uint32_t vE0000000_host_offset = heaps_.vE0000000.host_address_offset();''')
update('          page_flags_block.notify_on_invalidation |= page_flags_bit;',
'''          page_flags_block.notify_on_invalidation |= page_flags_bit;
          const size_t physical_page = (physical_address_offset + i * system_page_size_) >> 12;
          if (physical_page < fh2mem::pages)
            __atomic_store_n(fh2mem::watched + physical_page, 1, __ATOMIC_RELEASE);''')
for token,label in [('  heaps_.physical.Initialize','Starting physical heaps'),
 ('  if (!heaps_.v00000000.AllocFixed','Initializing zero page'),
 ('  if (!heaps_.physical.AllocFixed','Reserving upper memory'),
 ('  if (!heaps_.vC0000000.AllocFixed','Allocating GPU writeback'),
 ('  if (!heaps_.v80000000.Alloc(0x40000,','Allocating XEX header')]:
    update(token,'  FH2BootEvent("'+label+'");\n'+token)
update('end_page_number > page_table_.size()) {\n    REXSYS_ERROR("BaseHeap::AllocFixed',
       'end_page_number >= page_table_.size()) {\n    REXSYS_ERROR("BaseHeap::AllocFixed')
s+='''
namespace fh2mem {
unsigned char watched[pages]{};
void notify(uint32_t page) {
  if (page >= pages || !__atomic_exchange_n(watched+page,0,__ATOMIC_ACQ_REL)) return;
  auto* memory = rex::memory::active_memory_;
  if (!memory) return;
  const uint32_t pa=page<<12;
  auto fire=[&](uint32_t va) {
    memory->TriggerPhysicalMemoryCallbacks(rex::thread::global_critical_region::AcquireDirect(),
                                            va, 4096, true, true);
  };
  fire(0xa0000000u+pa);
  fire(0xc0000000u+pa);
  if (pa>=4096 && pa-4096<0x1fd00000u) fire(0xe0000000u+(pa-4096));
}
}
'''
p.write_text(s)
