"""Add FH2 kernel services to the private SDK copy. Run once after checkout."""
from pathlib import Path
sdk=Path("sdk/src")
kr=sdk/"kernel"
def change(path, old, new):
    s=path.read_text()
    if s.count(old)!=1: raise ValueError((path,old))
    path.write_text(s.replace(old,new))
def export(path,name,entry):
    change(kr/path, 'REX_EXPORT_STUB(__imp__'+name+');','REX_EXPORT(__imp__'+name+', rex::kernel::'+entry+')')

thread='xboxkrnl/xboxkrnl_threading.cpp'
change(sdk/'system/xmutant.cpp',"""  // Haven't seen this yet, but it's possible.
  assert_always();""","""  const bool owned = int32_t(header->signal_state) <= 0;
  Initialize(owned);
  if (owned) owning_thread_ = XThread::GetCurrentThread();""")
# Protect the owner check as well as the count update.
change(sdk/'core/threading_posix.cpp',"""    if (owner_ == std::this_thread::get_id() && count_ > 0) {
      auto lock = std::unique_lock<std::mutex>(mutex_);""","""    auto lock = std::unique_lock<std::mutex>(mutex_);
    if (owner_ == std::this_thread::get_id() && count_ > 0) {""")
change(kr/thread,'u32 NtCreateMutant_entry(','''void KeInitializeMutant_entry(ppc_ptr_t<X_DISPATCH_HEADER> h, u32 owner) {
  if (!h) return;
  h.Zero();
  h->type=2;
  h->signal_state=owner ? 0 : 1;
  auto m=XObject::GetNativeObject<XMutant>(REX_KERNEL_STATE(),h,2);
  if (!m) REXKRNL_ERROR("KeInitializeMutant failed");
}

u32 KeReleaseMutant_entry(ppc_ptr_t<X_DISPATCH_HEADER> h, u32 priority, u32 abandon, u32 wait) {
  if (!h || h->type!=2) return X_STATUS_INVALID_PARAMETER;
  auto m=XObject::GetNativeObject<XMutant>(REX_KERNEL_STATE(),h,2);
  if (!m) return X_STATUS_INVALID_HANDLE;
  return m->ReleaseMutant(priority,abandon!=0,wait!=0);
}

u32 NtCreateMutant_entry(''')
for n in ('KeInitializeMutant','KeReleaseMutant'):
    export(thread,n,'xboxkrnl::'+n+'_entry')

change(kr/'xam/xam_misc.cpp','REX_EXPORT_STUB(__imp__XNetLogonGetTitleID);','')
change(kr/'xam/xam_info.cpp','REX_EXPORT(__imp__XamGetCurrentTitleId,','REX_EXPORT(__imp__XNetLogonGetTitleID, rex::kernel::xam::XamGetCurrentTitleId_entry)\nREX_EXPORT(__imp__XamGetCurrentTitleId,')
change(kr/'xam/xam_locale.cpp','REX_EXPORT_STUB(__imp__XamGetLanguage);','')
change(kr/'xam/xam_user.cpp','i32 XamUserGetXUID_entry(','''u32 FH2Language() { return REXCVAR_GET(user_language); }
i32 FH2GetUserIndex(u64 id, u32 mask, mapped_u32 index) {
  if (!index) return X_E_INVALIDARG;
  *index = 0xFFFFFFFFu;
  const auto& p = REX_KERNEL_STATE()->user_profile();
  if (!p || p->xuid()!=id || !(p->type() & mask)) return X_E_NO_SUCH_USER;
  *index = 0;
  return X_E_SUCCESS;
}

i32 XamUserGetXUID_entry(''')
change(kr/'xam/xam_user.cpp','REX_EXPORT_STUB(__imp__XamUserGetIndexFromXUID);','''REX_EXPORT(__imp__XamUserGetIndexFromXUID, rex::kernel::xam::FH2GetUserIndex)
REX_EXPORT(__imp__XamGetLanguage, rex::kernel::xam::FH2Language)''')
rtl="xboxkrnl/xboxkrnl_rtl.cpp"
# Build compact, locale-independent one-code-unit lookup tables.
for name,fn in [('Upcase',str.upper),('Downcase',str.lower)]:
    pairs=[(i,ord(c)) for i in range(65536) if len(c:=fn(chr(i)))==1 and i!=ord(c) and ord(c)<65536]
    if name=='Downcase':pairs=sorted(pairs+[(0x130,0x69)])
    rows=','.join('{%d,%d}'%p for p in pairs)
    code='''u32 FH2%s(u32 ch) {
  struct Pair { uint16_t from, to; };
  static constexpr Pair map[]={%s};
  const uint16_t unit=uint16_t(ch);
  size_t first=0,last=sizeof(map)/sizeof(map[0]);
  while (first<last) {
    size_t mid=first+(last-first)/2;
    if(map[mid].from==unit) return map[mid].to;
    if(map[mid].from<unit) first=mid+1; else last=mid;
  }
  return unit;
}
'''%(name,rows)
    change(kr/rtl,'u32 RtlUpperChar_entry(',code+'u32 RtlUpperChar_entry(')
    export(rtl,'Rtl'+name+'UnicodeChar','xboxkrnl::FH2'+name)
