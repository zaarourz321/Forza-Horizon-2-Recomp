"""Capture worker identity and actual wait targets at the existing system calls."""
from pathlib import Path

def patch(file,*pairs):
    path=Path('sdk/src')/file
    source=path.read_text()
    for old,new in pairs:
        if source.count(old)!=1: raise ValueError((file,old,source.count(old)))
        source=source.replace(old,new)
    path.write_text(source)

patch('system/xthread.cpp',
      ('#include <rex/system/xthread.h>', '#include <rex/system/xthread.h>\n#include <fh2_stall.h>'),
      ('    running_ = true;\n    Execute();',
       '''    running_ = true;
    if(guest_thread_) fh2stall::startWorker(thread_state_->context()->r13.u32,
        creation_params_.start_address, RexSwitchCurrentThreadId());
    Execute();
    if(guest_thread_) fh2stall::endWorker();'''),
      ('  running_ = false;\n  ReleaseHandle();\n\n  // NOTE: this does not return!',
       '''  fh2stall::endWorker();
  running_ = false;
  ReleaseHandle();

  // NOTE: this does not return!'''))

# The two guest call sites pass wait mode in r5 and alertability in r6.
patch('kernel/xboxkrnl/xboxkrnl_threading.cpp',
    ('u32 signal_handle, u32 wait_handle, u32 alertable,\n                                           u32 r6, mapped_u64 timeout_ptr)',
     'u32 signal_handle, u32 wait_handle, u32 wait_mode,\n                                           u32 alertable, mapped_u64 timeout_ptr)'),
    ('result = XObject::SignalAndWait(signal_object.get(), wait_object.get(), 3, 1, alertable,',
     '''fh2stall::waitSet(1,false,wait_handle,0,0,signal_handle);
    fh2stall::event(signal_handle,1);
    result = XObject::SignalAndWait(signal_object.get(), wait_object.get(), 3, wait_mode, alertable,'''),
    ('  return xeNtWaitForMultipleObjectsEx(count, handles, wait_type, wait_mode, alertable,',
     '''  if (handles && count && count <= 64)
    fh2stall::waitSet(count,!wait_type,handles[0],count>1?uint32_t(handles[1]):0,count>2?uint32_t(handles[2]):0);
  return xeNtWaitForMultipleObjectsEx(count, handles, wait_type, wait_mode, alertable,'''),
    ('  rex::ppc::VerifyHostFpControl("KeWaitForMultipleObjects");',
     '''  rex::ppc::VerifyHostFpControl("KeWaitForMultipleObjects");
  if (objects_ptr && count && count <= 64)
    fh2stall::waitSet(count,!wait_type,objects_ptr[0],count>1?uint32_t(objects_ptr[1]):0,count>2?uint32_t(objects_ptr[2]):0);'''),
    ('  return xeNtSetEvent(handle, previous_state_ptr);',
     '  fh2stall::event(handle,1);\n  return xeNtSetEvent(handle, previous_state_ptr);'),
    ('  return xeNtClearEvent(handle);','  fh2stall::event(handle,2);\n  return xeNtClearEvent(handle);'),
    ('    rex::ppc::HostToGuestFunction<function>(ctx, base);    '+chr(92),
     '    rex::ppc::HostToGuestFunction<function>(ctx, base);    '+chr(92)+'\n    trace.returned(ctx.r3.u32);                            '+chr(92)))
