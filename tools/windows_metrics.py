"""Read-only Windows process-tree and host counters for the local acceptance runner."""
import ctypes as c
from ctypes import wintypes as w
import mmap
import threading
import time


SIZE=c.c_size_t
kernel=c.WinDLL('kernel32',use_last_error=True)
psapi=c.WinDLL('psapi',use_last_error=True)
kernel.OpenProcess.argtypes=[w.DWORD,w.BOOL,w.DWORD];kernel.OpenProcess.restype=w.HANDLE
kernel.CloseHandle.argtypes=[w.HANDLE]
kernel.CreateToolhelp32Snapshot.argtypes=[w.DWORD,w.DWORD];kernel.CreateToolhelp32Snapshot.restype=w.HANDLE


class ProcessEntry(c.Structure):
    _fields_=[('size',w.DWORD),('usage',w.DWORD),('pid',w.DWORD),('heap',SIZE),('module',w.DWORD),
        ('threads',w.DWORD),('parent',w.DWORD),('priority',w.LONG),('flags',w.DWORD),('name',w.WCHAR*260)]


class Memory(c.Structure):
    _fields_=[('size',w.DWORD),('faults',w.DWORD)]+[(k,SIZE) for k in ['peak_working','working','peak_paged','paged',
        'peak_nonpaged','nonpaged','pagefile','peak_pagefile','private']]


class HostMemory(c.Structure):
    _fields_=[('size',w.DWORD),('load',w.DWORD)]+[(k,c.c_ulonglong) for k in ['total','available','commit_limit','commit_available',
        'virtual_total','virtual_available','extended']]


class Io(c.Structure):
    _fields_=[(k,c.c_ulonglong) for k in ['read_ops','write_ops','other_ops','read_bytes','write_bytes','other_bytes']]


class PageFile(c.Structure):
    _fields_=[('size',w.DWORD),('reserved',w.DWORD),('total',SIZE),('used',SIZE),('peak',SIZE)]


kernel.Process32FirstW.argtypes=[w.HANDLE,c.POINTER(ProcessEntry)]
kernel.Process32NextW.argtypes=[w.HANDLE,c.POINTER(ProcessEntry)]
kernel.GetProcessTimes.argtypes=[w.HANDLE,*([c.POINTER(w.FILETIME)]*4)]
kernel.GetProcessIoCounters.argtypes=[w.HANDLE,c.POINTER(Io)]
kernel.GlobalMemoryStatusEx.argtypes=[c.POINTER(HostMemory)]
kernel.GetSystemTimes.argtypes=[*([c.POINTER(w.FILETIME)]*3)]
psapi.GetProcessMemoryInfo.argtypes=[w.HANDLE,c.POINTER(Memory),w.DWORD]


def owned_pids(roots):
    handle=kernel.CreateToolhelp32Snapshot(2,0)
    if handle==c.c_void_p(-1).value:
        raise c.WinError(c.get_last_error())
    parents={}
    try:
        entry=ProcessEntry();entry.size=c.sizeof(entry)
        more=kernel.Process32FirstW(handle,c.byref(entry))
        while more:
            parents[entry.pid]=entry.parent
            more=kernel.Process32NextW(handle,c.byref(entry))
    finally:
        kernel.CloseHandle(handle)
    result=set(roots)&parents.keys()
    while True:
        found={pid for pid,parent in parents.items() if parent in result}
        if found<=result:
            return result
        result|=found


def ticks(value):
    return value.dwLowDateTime+(value.dwHighDateTime<<32)


def system_cpu():
    idle,kern,user=w.FILETIME(),w.FILETIME(),w.FILETIME()
    if not kernel.GetSystemTimes(c.byref(idle),c.byref(kern),c.byref(user)):
        raise c.WinError(c.get_last_error())
    return ticks(idle),ticks(kern)+ticks(user)


class Sampler:
    def __init__(self,roots):
        self.roots=roots;self.stop=threading.Event();self.samples=0;self.errors=[]
        self.peak_working=0;self.peak_private=0;self.host_peak_used=0;self.pagefile_peak_used=0
        self.counters={};self.seen=set();self.started=time.perf_counter();self.cpu_start=system_cpu()
        self.observations=[]
        self.thread=threading.Thread(target=self.loop,daemon=True)

    def sample(self):
        working=private=0
        for pid in owned_pids(self.roots):
            handle=kernel.OpenProcess(0x410,False,pid)
            if not handle:
                error=c.get_last_error()
                # A short-lived launcher may exit between enumeration and opening.
                # A live owned process must never be silently omitted from the sum.
                if pid not in owned_pids(self.roots):
                    continue
                raise c.WinError(error)
            try:
                memory=Memory();memory.size=c.sizeof(memory)
                io=Io();created,exited,kern,user=[w.FILETIME() for _ in range(4)]
                if not (psapi.GetProcessMemoryInfo(handle,c.byref(memory),memory.size)
                        and kernel.GetProcessTimes(handle,*[c.byref(v) for v in [created,exited,kern,user]])
                        and kernel.GetProcessIoCounters(handle,c.byref(io))):
                    raise c.WinError(c.get_last_error())
                working+=memory.working;private+=memory.private;self.seen.add(pid)
                self.counters[pid]={'cpu_seconds':(ticks(kern)+ticks(user))/10_000_000,
                    'io_read_bytes':io.read_bytes,'io_write_bytes':io.write_bytes,'io_other_bytes':io.other_bytes}
            finally:
                kernel.CloseHandle(handle)
        self.peak_working=max(self.peak_working,working);self.peak_private=max(self.peak_private,private)
        host=HostMemory();host.size=c.sizeof(host)
        if not kernel.GlobalMemoryStatusEx(c.byref(host)):
            raise c.WinError(c.get_last_error())
        self.host_total=host.total;self.host_peak_used=max(self.host_peak_used,host.total-host.available)
        used=[]
        callback_type=c.WINFUNCTYPE(w.BOOL,c.c_void_p,c.POINTER(PageFile),w.LPCWSTR)
        def collect(_,info,__):
            used.append(info.contents.used*mmap.PAGESIZE)
            return True
        callback=callback_type(collect)
        psapi.EnumPageFilesW.argtypes=[callback_type,c.c_void_p]
        if not psapi.EnumPageFilesW(callback,None):
            raise c.WinError(c.get_last_error())
        self.pagefile_peak_used=max(self.pagefile_peak_used,sum(used));self.samples+=1
        idle,total=system_cpu()
        self.observations.append({'monotonic':time.perf_counter(),'working_set_bytes':working,'private_commit_bytes':private,
            'host_used_physical_bytes':host.total-host.available,'host_pagefile_used_bytes':sum(used),
            'host_idle_ticks':idle,'host_total_ticks':total,
            **{key:sum(p[key] for p in self.counters.values()) for key in ['cpu_seconds','io_read_bytes','io_write_bytes','io_other_bytes']}})

    def window(self,started,finished):
        points=[p for p in list(self.observations) if started<=p['monotonic']<=finished]
        if len(points)<2:
            raise RuntimeError('Measurement window has fewer than two resource samples')
        first,last=points[0],points[-1]
        return {'samples':len(points),'working_set_sum_peak_bytes':max(p['working_set_bytes'] for p in points),
            'private_commit_sum_peak_bytes':max(p['private_commit_bytes'] for p in points),
            'host_used_physical_peak_bytes':max(p['host_used_physical_bytes'] for p in points),
            'host_pagefile_used_peak_bytes':max(p['host_pagefile_used_bytes'] for p in points),
            'host_cpu_mean_percent':round(100*(1-(last['host_idle_ticks']-first['host_idle_ticks'])/(last['host_total_ticks']-first['host_total_ticks'])),2),
            **{f'sampled_{key}':round(last[key]-first[key],4) for key in ['cpu_seconds','io_read_bytes','io_write_bytes','io_other_bytes']}}

    def loop(self):
        while not self.stop.is_set():
            try:
                self.sample()
            except OSError as error:
                self.errors.append(type(error).__name__)
            self.stop.wait(.1)

    def finish(self):
        self.stop.set();self.thread.join(5);self.sample()
        idle,total=system_cpu();before_idle,before_total=self.cpu_start
        duration=time.perf_counter()-self.started
        return {'wait_between_samples_seconds':.1,'mean_sample_interval_seconds':round(duration/max(1,self.samples-1),4),
            'samples':self.samples,'owned_pids':sorted(self.seen),
            'scope':'Web + business worker + AI worker, including Windows launcher descendants; browser/driver/build tools excluded',
            'working_set_sum_peak_bytes':self.peak_working,'private_commit_sum_peak_bytes':self.peak_private,
            'host_total_physical_bytes':self.host_total,'host_used_physical_peak_bytes':self.host_peak_used,
            'host_pagefile_used_peak_bytes':self.pagefile_peak_used,
            'host_cpu_mean_percent':round(100*(1-(idle-before_idle)/(total-before_total)),2),
            'process_totals':{key:round(sum(p[key] for p in self.counters.values()),4) for key in ['cpu_seconds','io_read_bytes','io_write_bytes','io_other_bytes']},
            'duration_seconds':round(duration,3),'counter_errors':self.errors,
            'limits':'Working-set sum double-counts shared pages; sampling is not an instantaneous maximum. Process IO includes files/devices, not disk-only attribution. Host pagefile usage is occupancy, not proof of swap stalls.'}
