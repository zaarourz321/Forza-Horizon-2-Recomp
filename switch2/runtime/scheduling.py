"""Libc's hardware_concurrency can describe a Switch 1 host. Read the process grant."""
from pathlib import Path
root=Path('sdk/src/core')

def edit(name,a,b):
    p=root/name
    s=p.read_text()
    if b in s: return
    if s.count(a)!=1: raise ValueError((p,s.count(a)))
    p.write_text(s.replace(a,b))
p=root/'threading_switch.cpp'
s=p.read_text()
if 'Fh2GrantedCores' not in s:
    anchor='int pthread_getaffinity_np('
    assert s.count(anchor)==1
    s=s.replace(anchor,'''static u64 Fh2GrantedCores() {
  static const u64 cores=[]()->u64 {
    u64 mask=0;
    if (R_FAILED(svcGetInfo(&mask,InfoType_CoreMask,CUR_PROCESS_HANDLE,0))) return 0;
    return mask;
  }();
  return cores;
}
extern "C" unsigned Fh2ProcessorCount() {
  return __builtin_popcountll(Fh2GrantedCores());
}

'''+anchor)
    a=s.index('  /*\n   * Horizon also wants a preferred core.')
    b=s.index('  if (R_FAILED(svcSetThreadCoreMask(h, preferido, mascara)))',a)
    s=s[:a]+'''  // Only request CPUs granted to this process. Do not silently
  // truncate a legal preferred processor 4 or 5 to the old 4-bit mask.
  const u64 granted=Fh2GrantedCores();
  const u64 mascara=set->bits & granted;
  if (!mascara) return EINVAL;
  const s32 preferido=__builtin_ctzll(mascara);
'''+s[b:]
    p.write_text(s)
edit('threading.cpp','namespace rex::thread {',
'''extern "C" unsigned Fh2ProcessorCount();

namespace rex::thread {''')
edit('threading.cpp','''  static uint32_t value = 0;
  if (!value) {
    value = std::thread::hardware_concurrency();
  }
  return value;''','''  static const uint32_t value = [] {
    const unsigned granted=Fh2ProcessorCount();
    return granted ? granted : std::thread::hardware_concurrency();
  }();
  return value;''')
