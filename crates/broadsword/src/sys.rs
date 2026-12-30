//! All OS calls live here so other platforms can be added later.
//! Windows implementation uses kernel32 directly (no external crates).

#[derive(Debug, Clone, Copy)]
pub struct Disk {
    pub free: u64,
    pub total: u64,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct Ram {
    pub avail: u64,
    pub total: u64,
}

impl Ram {
    fn used_percent(self) -> f64 {
        if self.total == 0 {
            return 100.0;
        }
        self.total.saturating_sub(self.avail) as f64 * 100.0 / self.total as f64
    }
}

/// The smallest byte budget and the highest utilization can come from different
/// scopes. A small, idle cgroup must not hide a low-memory warning on the host.
#[derive(Debug)]
pub(crate) struct RamStatus {
    pub effective: Ram,
    pub max_used_percent: f64,
}

impl From<Ram> for RamStatus {
    fn from(ram: Ram) -> Self {
        Self {
            effective: ram,
            max_used_percent: ram.used_percent(),
        }
    }
}

#[cfg(target_os = "linux")]
mod linux_memory;

#[cfg(target_os = "linux")]
pub(crate) use linux_memory::ram_status;

#[cfg(not(target_os = "linux"))]
pub(crate) fn ram_status() -> Result<RamStatus, String> {
    ram().map(RamStatus::from)
}

/// Allocation headroom in bytes. Linux has a hard system commit budget only
/// in overcommit mode 2. In modes 0 and 1 this reports effective available RAM.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct Commit {
    pub avail: u64,
    pub total: u64,
}

/// What the OS says about a process id.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum ProcState {
    /// No such process (never existed, or it has exited).
    Gone,
    /// Running. `start` is its creation time (100ns ticks since 1601) when it could be read.
    Alive { start: Option<u64> },
}

#[cfg(windows)]
mod imp {
    use super::{Commit, Disk, ProcState, Ram};
    use std::os::windows::ffi::OsStrExt;
    use std::path::Path;

    #[repr(C)]
    struct MemoryStatusEx {
        length: u32,
        memory_load: u32,
        total_phys: u64,
        avail_phys: u64,
        total_page_file: u64,
        avail_page_file: u64,
        total_virtual: u64,
        avail_virtual: u64,
        avail_extended_virtual: u64,
    }

    #[link(name = "kernel32")]
    extern "system" {
        fn GetDiskFreeSpaceExW(
            dir: *const u16,
            avail: *mut u64,
            total: *mut u64,
            total_free: *mut u64,
        ) -> i32;
        fn GlobalMemoryStatusEx(buf: *mut MemoryStatusEx) -> i32;
        // FILETIME is two u32 (low, high) = one little-endian u64.
        fn GetSystemTimes(idle: *mut u64, kernel: *mut u64, user: *mut u64) -> i32;
        fn OpenProcess(access: u32, inherit: i32, pid: u32) -> isize;
        fn CloseHandle(h: isize) -> i32;
        fn GetExitCodeProcess(h: isize, code: *mut u32) -> i32;
        fn GetProcessTimes(
            h: isize,
            creation: *mut u64,
            exit: *mut u64,
            kernel: *mut u64,
            user: *mut u64,
        ) -> i32;
        fn GetLastError() -> u32;
        fn CreateToolhelp32Snapshot(flags: u32, pid: u32) -> isize;
        fn Process32FirstW(snapshot: isize, entry: *mut ProcessEntry) -> i32;
        fn Process32NextW(snapshot: isize, entry: *mut ProcessEntry) -> i32;
        fn WaitForSingleObject(h: isize, ms: u32) -> u32;
        fn TerminateProcess(h: isize, exit_code: u32) -> i32;
    }

    #[link(name = "ntdll")]
    extern "system" {
        fn NtQueryInformationProcess(
            h: isize,
            class: u32,
            info: *mut ProcessBasicInformation,
            len: u32,
            ret_len: *mut u32,
        ) -> i32;
    }

    /// `PROCESS_BASIC_INFORMATION` (winternl.h).
    #[repr(C)]
    struct ProcessBasicInformation {
        exit_status: i32,
        peb_base_address: usize,
        affinity_mask: usize,
        base_priority: i32,
        unique_process_id: usize,
        inherited_from_unique_process_id: usize,
    }

    const PROCESS_BASIC_INFORMATION_CLASS: u32 = 0;

    /// `PROCESSENTRY32W`.
    #[repr(C)]
    struct ProcessEntry {
        size: u32,
        usage: u32,
        pid: u32,
        default_heap_id: usize,
        module_id: u32,
        threads: u32,
        parent_pid: u32,
        pri_class_base: i32,
        flags: u32,
        exe_file: [u16; 260],
    }

    const PROCESS_TERMINATE: u32 = 0x0001;
    const SYNCHRONIZE: u32 = 0x0010_0000;
    const TH32CS_SNAPPROCESS: u32 = 0x0000_0002;
    const INVALID_HANDLE_VALUE: isize = -1;
    const WAIT_OBJECT_0: u32 = 0;
    const PROCESS_QUERY_LIMITED_INFORMATION: u32 = 0x1000;
    const STILL_ACTIVE: u32 = 259;
    const ERROR_ACCESS_DENIED: u32 = 5;

    pub fn process_state(pid: u32) -> ProcState {
        // SAFETY: plain handle calls; the handle is closed before returning and the out pointers are valid.
        unsafe {
            let h = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, 0, pid);
            if h == 0 {
                // A process we may not open still exists: never call it dead on a guess.
                return if GetLastError() == ERROR_ACCESS_DENIED {
                    ProcState::Alive { start: None }
                } else {
                    ProcState::Gone
                };
            }
            let mut code = 0u32;
            let state = if GetExitCodeProcess(h, &mut code) != 0 && code != STILL_ACTIVE {
                ProcState::Gone
            } else {
                let (mut c, mut e, mut k, mut u) = (0u64, 0u64, 0u64, 0u64);
                let ok = GetProcessTimes(h, &mut c, &mut e, &mut k, &mut u) != 0;
                ProcState::Alive {
                    start: ok.then_some(c),
                }
            };
            CloseHandle(h);
            state
        }
    }

    pub fn disk(path: &Path) -> Result<Disk, String> {
        let wide: Vec<u16> = path
            .as_os_str()
            .encode_wide()
            .chain(std::iter::once(0))
            .collect();
        let (mut avail, mut total, mut free) = (0u64, 0u64, 0u64);
        // SAFETY: wide is NUL-terminated and the out pointers are valid u64s.
        let ok = unsafe { GetDiskFreeSpaceExW(wide.as_ptr(), &mut avail, &mut total, &mut free) };
        if ok == 0 {
            return Err(format!("GetDiskFreeSpaceExW failed for {}", path.display()));
        }
        Ok(Disk { free: avail, total })
    }

    pub fn ram() -> Result<Ram, String> {
        let mut s = MemoryStatusEx {
            length: std::mem::size_of::<MemoryStatusEx>() as u32,
            memory_load: 0,
            total_phys: 0,
            avail_phys: 0,
            total_page_file: 0,
            avail_page_file: 0,
            total_virtual: 0,
            avail_virtual: 0,
            avail_extended_virtual: 0,
        };
        // SAFETY: s is a properly sized, initialised MEMORYSTATUSEX.
        if unsafe { GlobalMemoryStatusEx(&mut s) } == 0 {
            return Err("GlobalMemoryStatusEx failed".into());
        }
        Ok(Ram {
            avail: s.avail_phys,
            total: s.total_phys,
        })
    }

    pub fn commit() -> Result<Commit, String> {
        let mut s = MemoryStatusEx {
            length: std::mem::size_of::<MemoryStatusEx>() as u32,
            memory_load: 0,
            total_phys: 0,
            avail_phys: 0,
            total_page_file: 0,
            avail_page_file: 0,
            total_virtual: 0,
            avail_virtual: 0,
            avail_extended_virtual: 0,
        };
        // SAFETY: s is a properly sized, initialised MEMORYSTATUSEX.
        if unsafe { GlobalMemoryStatusEx(&mut s) } == 0 {
            return Err("GlobalMemoryStatusEx failed".into());
        }
        if s.total_page_file == 0 {
            return Err("GlobalMemoryStatusEx reported 0 commit limit".into());
        }
        Ok(Commit {
            avail: s.avail_page_file.min(s.total_page_file),
            total: s.total_page_file,
        })
    }

    /// A process held open by handle (synchronize, terminate, query): while open, its pid cannot be reused.
    pub struct Pinned {
        handle: isize,
        pub pid: u32,
        pub start: u64,
    }

    impl Drop for Pinned {
        fn drop(&mut self) {
            // SAFETY: `handle` was returned by OpenProcess and is closed only here.
            unsafe {
                CloseHandle(self.handle);
            }
        }
    }

    /// Open `pid` for synchronize, terminate and query and read its creation time. None if it is gone, cannot be
    /// opened (then it cannot be killed either) or its creation time is unreadable.
    fn pin(pid: u32) -> Option<Pinned> {
        // SAFETY: plain handle calls; on failure the handle is closed before returning, on success `Pinned` owns it.
        unsafe {
            let h = OpenProcess(
                SYNCHRONIZE | PROCESS_TERMINATE | PROCESS_QUERY_LIMITED_INFORMATION,
                0,
                pid,
            );
            if h == 0 {
                return None;
            }
            let (mut c, mut e, mut k, mut u) = (0u64, 0u64, 0u64, 0u64);
            if GetProcessTimes(h, &mut c, &mut e, &mut k, &mut u) == 0 {
                CloseHandle(h);
                return None;
            }
            Some(Pinned {
                handle: h,
                pid,
                start: c,
            })
        }
    }

    /// (pid, parent pid, executable name) of every process, from a Toolhelp snapshot.
    pub fn process_table() -> Vec<(u32, u32, String)> {
        let mut out = Vec::new();
        // SAFETY: the snapshot handle is closed before return; `entry` is initialised with its size.
        unsafe {
            let snap = CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0);
            if snap == INVALID_HANDLE_VALUE {
                return out;
            }
            let mut entry: ProcessEntry = std::mem::zeroed();
            entry.size = std::mem::size_of::<ProcessEntry>() as u32;
            let mut more = Process32FirstW(snap, &mut entry) != 0;
            while more {
                let len = entry
                    .exe_file
                    .iter()
                    .position(|&c| c == 0)
                    .unwrap_or(entry.exe_file.len());
                out.push((
                    entry.pid,
                    entry.parent_pid,
                    String::from_utf16_lossy(&entry.exe_file[..len]),
                ));
                entry.size = std::mem::size_of::<ProcessEntry>() as u32;
                more = Process32NextW(snap, &mut entry) != 0;
            }
            CloseHandle(snap);
        }
        out
    }

    /// The parent pid `p` was created with, read from its own process object (not a snapshot), so it belongs to
    /// the pinned process itself even if its pid was reused after a snapshot listed it.
    fn parent_pid(p: &Pinned) -> Option<u32> {
        // SAFETY: `p.handle` is open with PROCESS_QUERY_LIMITED_INFORMATION, which ProcessBasicInformation
        // accepts; `info` is a zeroed PROCESS_BASIC_INFORMATION of the size passed.
        unsafe {
            let mut info: ProcessBasicInformation = std::mem::zeroed();
            let mut ret = 0u32;
            let status = NtQueryInformationProcess(
                p.handle,
                PROCESS_BASIC_INFORMATION_CLASS,
                &mut info,
                std::mem::size_of::<ProcessBasicInformation>() as u32,
                &mut ret,
            );
            if status < 0 {
                return None;
            }
            u32::try_from(info.inherited_from_unique_process_id).ok()
        }
    }

    /// Pin `root` and every live descendant of it (parents before children), excluding this process.
    pub fn pin_tree(root: u32) -> Vec<Pinned> {
        if root == std::process::id() {
            return Vec::new();
        }
        let Some(root) = pin(root) else {
            return Vec::new();
        };
        let mut tree = vec![root];
        add_descendants(&mut tree);
        tree
    }

    /// Pin every live descendant of a process in `tree` that is not pinned yet, from a fresh snapshot, and
    /// return how many were added. A pinned parent's pid cannot be reused, so its children are found even after
    /// it has exited. A candidate counts as a child of pinned `parent` only if, read from the candidate's own
    /// handle (so a pid reused after the snapshot is judged as the process actually pinned), its parent pid is
    /// `parent` and it was created no earlier than `parent`. Windows keeps a parent pid after the parent exits and
    /// may reuse it, so the creation-time check rejects a process left by an earlier owner of the parent's pid.
    /// No wall-clock reading is involved, so a child created just now is never dropped.
    fn add_descendants(tree: &mut Vec<Pinned>) -> usize {
        let me = std::process::id();
        let before = tree.len();
        let table = process_table();
        let mut next = 0;
        while next < tree.len() {
            let (parent, parent_start) = (tree[next].pid, tree[next].start);
            next += 1;
            for &(pid, ppid, _) in &table {
                if ppid != parent || pid == parent || pid == me || tree.iter().any(|p| p.pid == pid)
                {
                    continue;
                }
                if let Some(child) = pin(pid) {
                    if child.start >= parent_start && parent_pid(&child) == Some(parent) {
                        tree.push(child);
                    }
                }
            }
        }
        tree.len() - before
    }

    /// Call `TerminateProcess` on every pinned process that is still running.
    fn terminate_tree(tree: &[Pinned]) {
        // SAFETY: every handle is open for SYNCHRONIZE and PROCESS_TERMINATE and owned by `tree`.
        unsafe {
            for p in tree {
                if WaitForSingleObject(p.handle, 0) != WAIT_OBJECT_0 {
                    TerminateProcess(p.handle, 1);
                }
            }
        }
    }

    /// Terminate any pinned process still running (one `taskkill` could not reach), then wait until every
    /// pinned process has exited or `settle` has passed. A process spawned while `taskkill` was starting, or
    /// while its parent was being terminated, is in no earlier snapshot, so after each terminate pass `tree`
    /// is re-scanned for unpinned descendants until a pass finds none (or `settle` runs out).
    pub fn finish_tree(tree: &mut Vec<Pinned>, settle: std::time::Duration) {
        let deadline = std::time::Instant::now() + settle;
        loop {
            terminate_tree(tree);
            if std::time::Instant::now() >= deadline || add_descendants(tree) == 0 {
                break;
            }
        }
        for p in tree.iter() {
            let left = deadline.saturating_duration_since(std::time::Instant::now());
            let ms = u32::try_from(left.as_millis()).unwrap_or(u32::MAX - 1);
            // SAFETY: the handle is open for SYNCHRONIZE and owned by `tree`.
            unsafe {
                WaitForSingleObject(p.handle, ms);
            }
        }
    }

    /// (idle, busy) cumulative 100ns ticks. Kernel time includes idle time.
    pub fn cpu_times() -> Result<(u64, u64), String> {
        let (mut idle, mut kernel, mut user) = (0u64, 0u64, 0u64);
        // SAFETY: out pointers are valid u64s with FILETIME layout.
        if unsafe { GetSystemTimes(&mut idle, &mut kernel, &mut user) } == 0 {
            return Err("GetSystemTimes failed".into());
        }
        Ok((idle, kernel + user - idle))
    }
}

#[cfg(any(all(not(windows), unix), test))]
mod posix_parse {
    #[cfg(any(not(all(target_os = "linux", target_pointer_width = "64")), test))]
    use super::Disk;
    use super::{Commit, Ram};

    pub(super) fn proc_stat(text: &str) -> Option<(char, u64)> {
        let close = text.rfind(')')?;
        let rest = text.get(close + 1..)?.trim_start();
        let mut fields = rest.split_whitespace();
        let state = fields.next()?.chars().next()?;
        // Field 22 in 1-based /proc/<pid>/stat is index 19 after `state` (field 3).
        let start = fields.nth(18)?.parse::<u64>().ok()?;
        Some((state, start))
    }

    pub(super) fn proc_ppid_pgid(text: &str) -> Option<(u32, u32)> {
        let close = text.rfind(')')?;
        let rest = text.get(close + 1..)?.trim_start();
        let mut fields = rest.split_whitespace();
        let _state = fields.next()?;
        let ppid = fields.next()?.parse::<u32>().ok()?;
        let pgid = fields.next()?.parse::<u32>().ok()?;
        Some((ppid, pgid))
    }

    pub(super) fn descendants_from_table(root: u32, pairs: &[(u32, u32)]) -> Vec<u32> {
        let mut out = Vec::new();
        let mut queue = std::collections::VecDeque::from([root]);
        let mut seen = std::collections::HashSet::from([root]);
        while let Some(cur) = queue.pop_front() {
            for &(pid, ppid) in pairs {
                if ppid == cur && pid != 0 && seen.insert(pid) {
                    out.push(pid);
                    queue.push_back(pid);
                }
            }
        }
        out
    }

    fn meminfo_bytes(text: &str, key: &str) -> Result<u64, String> {
        let value = text
            .lines()
            .find_map(|line| line.strip_prefix(key))
            .ok_or_else(|| format!("{key} missing from /proc/meminfo"))?;
        value
            .trim()
            .strip_suffix("kB")
            .and_then(|n| n.trim().parse::<u64>().ok())
            .and_then(|kb| kb.checked_mul(1024))
            .ok_or_else(|| format!("invalid {key} in /proc/meminfo"))
    }

    pub(super) fn proc_meminfo(text: &str) -> Result<Ram, String> {
        let total = meminfo_bytes(text, "MemTotal:")?;
        // On old kernels without MemAvailable, only count genuinely free pages.
        let avail = if text.lines().any(|l| l.starts_with("MemAvailable:")) {
            meminfo_bytes(text, "MemAvailable:")?
        } else {
            meminfo_bytes(text, "MemFree:")?
        };
        if total == 0 || avail > total {
            return Err("invalid available or total RAM in /proc/meminfo".into());
        }
        Ok(Ram { avail, total })
    }

    pub(super) fn proc_commitinfo(text: &str) -> Result<Commit, String> {
        let total = meminfo_bytes(text, "CommitLimit:")?;
        let used = meminfo_bytes(text, "Committed_AS:")?;
        if total == 0 {
            return Err("zero CommitLimit in /proc/meminfo".into());
        }
        Ok(Commit {
            avail: total.saturating_sub(used),
            total,
        })
    }

    pub(super) fn proc_cpu_stat(text: &str) -> Result<(u64, u64), String> {
        let line = text
            .lines()
            .find(|l| l.starts_with("cpu "))
            .ok_or_else(|| "missing `cpu ` summary line in /proc/stat".to_string())?;
        let vals: Vec<u64> = line
            .split_whitespace()
            .skip(1)
            .map_while(|s| s.parse::<u64>().ok())
            .collect();
        if vals.len() < 4 {
            return Err("unexpected column count in /proc/stat".into());
        }
        let idle = vals[3].saturating_add(*vals.get(4).unwrap_or(&0));
        let busy = vals[0]
            .saturating_add(vals[1])
            .saturating_add(vals[2])
            .saturating_add(*vals.get(5).unwrap_or(&0))
            .saturating_add(*vals.get(6).unwrap_or(&0))
            .saturating_add(*vals.get(7).unwrap_or(&0));
        Ok((idle, busy))
    }

    #[cfg(any(
        all(
            not(windows),
            unix,
            not(all(target_os = "linux", target_pointer_width = "64"))
        ),
        test
    ))]
    pub(super) fn df_pk(text: &str) -> Result<Disk, String> {
        let line = text
            .lines()
            .filter(|l| !l.trim().is_empty())
            .nth(1)
            .ok_or_else(|| "df -Pk returned no data row".to_string())?;
        let cols: Vec<&str> = line.split_whitespace().collect();
        if cols.len() < 4 {
            return Err(format!("unexpected df -Pk output: `{line}`"));
        }
        let total_kb = cols[1]
            .parse::<u64>()
            .map_err(|_| format!("invalid df total blocks `{}`", cols[1]))?;
        let avail_kb = cols[3]
            .parse::<u64>()
            .map_err(|_| format!("invalid df available blocks `{}`", cols[3]))?;
        Ok(Disk {
            free: avail_kb.saturating_mul(1024),
            total: total_kb.saturating_mul(1024),
        })
    }
}

#[cfg(all(not(windows), unix))]
mod imp {
    use super::{posix_parse, Disk, ProcState};
    #[cfg(not(target_os = "linux"))]
    use super::{Commit, Ram};
    use std::path::Path;
    #[cfg(not(all(target_os = "linux", target_pointer_width = "64")))]
    use std::process::Command;

    pub fn process_state(pid: u32) -> ProcState {
        let proc_path = format!("/proc/{pid}/stat");
        match std::fs::read_to_string(&proc_path) {
            Ok(text) => match posix_parse::proc_stat(&text) {
                Some((state, start)) if !matches!(state, 'Z' | 'X' | 'x') => {
                    ProcState::Alive { start: Some(start) }
                }
                Some(_) => ProcState::Gone,
                None => ProcState::Alive { start: None },
            },
            Err(e)
                if e.kind() == std::io::ErrorKind::NotFound
                    && Path::new("/proc/self/stat").exists() =>
            {
                ProcState::Gone
            }
            Err(_) => {
                if super::unix_kill::probe_pid(pid) {
                    ProcState::Alive { start: None }
                } else {
                    ProcState::Gone
                }
            }
        }
    }

    #[cfg(all(target_os = "linux", target_pointer_width = "64"))]
    pub fn disk(path: &Path) -> Result<Disk, String> {
        use core::ffi::{c_char, c_int, c_uint, c_ulong};
        use std::os::unix::ffi::OsStrExt;

        #[repr(C)]
        struct Statvfs {
            f_bsize: c_ulong,
            f_frsize: c_ulong,
            f_blocks: u64,
            f_bfree: u64,
            f_bavail: u64,
            f_files: u64,
            f_ffree: u64,
            f_favail: u64,
            f_fsid: c_ulong,
            f_flag: c_ulong,
            f_namemax: c_ulong,
            f_type: c_uint,
            __f_spare: [c_int; 5],
        }
        const _: () = assert!(std::mem::size_of::<Statvfs>() == 112);

        extern "C" {
            fn statvfs(path: *const c_char, buf: *mut Statvfs) -> c_int;
        }

        let cpath = std::ffi::CString::new(path.as_os_str().as_bytes())
            .map_err(|_| format!("invalid path for statvfs: {}", path.display()))?;
        let mut st = std::mem::MaybeUninit::<Statvfs>::zeroed();
        // SAFETY: `cpath` is a valid NUL-terminated path and `st` points to writable storage
        // matching the 64-bit Linux `struct statvfs` ABI (112 bytes).
        if unsafe { statvfs(cpath.as_ptr(), st.as_mut_ptr()) } != 0 {
            return Err(format!(
                "statvfs failed for {}: {}",
                path.display(),
                std::io::Error::last_os_error()
            ));
        }
        // SAFETY: `statvfs` returned 0 and initialized `st`.
        let st = unsafe { st.assume_init() };
        let unit = if st.f_frsize != 0 {
            st.f_frsize
        } else {
            st.f_bsize
        };
        Ok(Disk {
            free: st.f_bavail.saturating_mul(unit),
            total: st.f_blocks.saturating_mul(unit),
        })
    }

    #[cfg(not(all(target_os = "linux", target_pointer_width = "64")))]
    pub fn disk(path: &Path) -> Result<Disk, String> {
        let out = Command::new("df")
            .env_clear()
            .arg("-Pk")
            .arg(path)
            .output()
            .map_err(|e| format!("df -Pk failed for {}: {e}", path.display()))?;
        if !out.status.success() {
            return Err(format!(
                "df -Pk failed for {}: {}",
                path.display(),
                String::from_utf8_lossy(&out.stderr).trim()
            ));
        }
        posix_parse::df_pk(&String::from_utf8_lossy(&out.stdout))
    }

    #[cfg(target_os = "linux")]
    pub use super::linux_memory::{commit, ram};

    #[cfg(not(target_os = "linux"))]
    pub fn ram() -> Result<Ram, String> {
        let text = std::fs::read_to_string("/proc/meminfo")
            .map_err(|e| format!("cannot read /proc/meminfo: {e}"))?;
        posix_parse::proc_meminfo(&text)
    }

    #[cfg(not(target_os = "linux"))]
    pub fn commit() -> Result<Commit, String> {
        let text = std::fs::read_to_string("/proc/meminfo")
            .map_err(|e| format!("cannot read /proc/meminfo: {e}"))?;
        posix_parse::proc_commitinfo(&text)
    }

    pub fn cpu_times() -> Result<(u64, u64), String> {
        let text = std::fs::read_to_string("/proc/stat")
            .map_err(|e| format!("cannot read /proc/stat: {e}"))?;
        posix_parse::proc_cpu_stat(&text)
    }
}

#[cfg(not(any(windows, unix)))]
compile_error!("broadsword::sys requires a Windows or Unix target");

pub use imp::{commit, cpu_times, disk, process_state, ram};

/// Does a recorded (pid, creation time) still name the same running process? A pid that now belongs
/// to a different process (pid reuse) has a different creation time and counts as gone.
pub fn same_process(recorded_start: Option<u64>, actual: ProcState) -> bool {
    match (recorded_start, actual) {
        (_, ProcState::Gone) => false,
        (Some(r), ProcState::Alive { start: Some(a) }) => r == a,
        _ => true,
    }
}

/// "Is it still alive?" Lenient: an unreadable creation time counts as the same process. Never use this to kill.
pub fn is_alive(pid: u32, recorded_start: Option<u64>) -> bool {
    same_process(recorded_start, process_state(pid))
}

/// Strict identity for killing: only a recorded creation time that equals the live process's counts.
pub fn exact_match(recorded_start: Option<u64>, actual: ProcState) -> bool {
    matches!((recorded_start, actual), (Some(r), ProcState::Alive { start: Some(a) }) if r == a)
}

/// Creation time of a live process, if readable.
pub fn start_time(pid: u32) -> Option<u64> {
    match process_state(pid) {
        ProcState::Alive { start } => start,
        ProcState::Gone => None,
    }
}

/// How long `kill_tree` waits for killed processes to finish dying. SIGKILL cannot be caught, so on Unix only a
/// process stuck in uninterruptible sleep (`D`, e.g. hung I/O) takes this long; on Windows `TerminateProcess` is
/// likewise asynchronous and only a process blocked in a driver lingers. The wait is bounded so such a process
/// cannot hang its caller forever.
const KILL_SETTLE: std::time::Duration = std::time::Duration::from_secs(5);

/// Kill a process and everything it started. This returns only once every killed process is dead (on Unix a
/// zombie or gone; on Windows its process object signalled), not merely signalled, bounded by `KILL_SETTLE`.
pub fn kill_tree(pid: u32) {
    if pid == 0 {
        return;
    }
    #[cfg(windows)]
    {
        if pid == std::process::id() {
            return;
        }
        // Pin the root and its descendants with open handles before killing: a pinned pid cannot be reused, so
        // the wait below never mistakes a new process for a survivor.
        let mut tree = imp::pin_tree(pid);
        let _ = std::process::Command::new("taskkill")
            .args(["/T", "/F", "/PID", &pid.to_string()])
            .stdout(std::process::Stdio::null())
            .stderr(std::process::Stdio::null())
            .status();
        // `TerminateProcess` (what `taskkill /F` calls) only starts termination. The caller waits only for its
        // direct child, so wait here for the rest of the tree to be dead.
        imp::finish_tree(&mut tree, KILL_SETTLE);
    }
    #[cfg(not(windows))]
    {
        let me = std::process::id();
        if pid <= 1 || pid == me {
            return;
        }
        let (descendants, group) = unix_tree(pid);
        // Record identities before signalling, so the wait below never mistakes a reused pid for a survivor.
        let targets: Vec<(u32, Option<u64>)> = descendants
            .iter()
            .chain(&group)
            .chain([&pid])
            .filter(|&&p| p > 1 && p != me)
            .map(|&p| (p, start_time(p)))
            .collect();
        for &desc in descendants.iter().rev() {
            if desc > 1 && desc != me {
                let _ = unix_kill::kill_pid(desc);
            }
        }
        let _ = unix_kill::kill_pgid(pid);
        let _ = unix_kill::kill_pid(pid);
        // `kill(2)` only queues SIGKILL: the target keeps running until it is scheduled and has torn down its
        // memory. The caller reaps only its direct child, so wait here for the rest of the tree to be dead.
        let deadline = std::time::Instant::now() + KILL_SETTLE;
        let mut pause = std::time::Duration::from_millis(1);
        while targets
            .iter()
            .any(|&(p, start)| start.is_some() && is_alive(p, start))
            && std::time::Instant::now() < deadline
        {
            std::thread::sleep(pause);
            pause = (pause * 2).min(std::time::Duration::from_millis(50));
        }
    }
}

/// Descendants of `root` (parents before children) and members of process group `root` that are not
/// descendants (e.g. reparented after their parent died); both get killed.
#[cfg(not(windows))]
fn unix_tree(root: u32) -> (Vec<u32>, Vec<u32>) {
    let Ok(entries) = std::fs::read_dir("/proc") else {
        return (Vec::new(), Vec::new());
    };
    let mut pairs = Vec::new();
    let mut group = Vec::new();
    for entry in entries.flatten() {
        let name = entry.file_name();
        let Some(pid) = name.to_str().and_then(|s| s.parse::<u32>().ok()) else {
            continue;
        };
        if let Ok(text) = std::fs::read_to_string(entry.path().join("stat")) {
            if let Some((ppid, pgid)) = posix_parse::proc_ppid_pgid(&text) {
                pairs.push((pid, ppid));
                if pgid == root && pid != root {
                    group.push(pid);
                }
            }
        }
    }
    let descendants = posix_parse::descendants_from_table(root, &pairs);
    group.retain(|p| !descendants.contains(p));
    (descendants, group)
}

/// Direct POSIX `kill(2)` calls rather than shelling out to `/bin/kill`.
/// Calling `kill -9 -<pid>` without `--` triggers the `procps` `optopt` negative-PID
/// parsing bug on Ubuntu 24.04 (`2:4.0.4-4ubuntu3`), where any PID starting with `1`
/// (e.g. `10000+`) is misparsed as `kill(-1, SIGKILL)` and kills every user process.
#[cfg(not(windows))]
mod unix_kill {
    use core::ffi::c_int;

    const SIGKILL: c_int = 9;
    const EPERM: i32 = 1;

    extern "C" {
        fn kill(pid: c_int, sig: c_int) -> c_int;
        fn getpgrp() -> c_int;
    }

    pub fn probe_pid(pid: u32) -> bool {
        let Ok(raw) = c_int::try_from(pid) else {
            return false;
        };
        if raw <= 0 {
            return false;
        }
        // SAFETY: `raw > 0` probes a single positive PID with signal 0 (no signal delivered).
        let rc = unsafe { kill(raw, 0) };
        rc == 0 || std::io::Error::last_os_error().raw_os_error() == Some(EPERM)
    }

    pub fn kill_pid(pid: u32) -> bool {
        let Ok(raw) = c_int::try_from(pid) else {
            return false;
        };
        if raw <= 1 || pid == std::process::id() {
            return false;
        }
        // SAFETY: `raw > 1` targets a single non-init, non-self PID with SIGKILL.
        unsafe { kill(raw, SIGKILL) == 0 }
    }

    pub fn kill_pgid(pgid: u32) -> bool {
        let Ok(raw) = c_int::try_from(pgid) else {
            return false;
        };
        // SAFETY: `getpgrp` has no preconditions and returns the caller's PGID.
        let own_pgrp = unsafe { getpgrp() };
        if raw <= 1 || raw == own_pgrp {
            return false;
        }
        // SAFETY: `raw > 1`, so `-raw <= -2`, targeting only process group `pgid`
        // (never 0, never -1, and never the caller's own process group).
        unsafe { kill(-raw, SIGKILL) == 0 }
    }

    #[cfg(test)]
    pub fn current_pgrp() -> u32 {
        // SAFETY: `getpgrp` returns a positive PGID on POSIX systems.
        unsafe { getpgrp() }.try_into().unwrap_or(0)
    }
}

/// Process-tree containment via a Windows Job Object (`JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`).
///
/// Children are prepared with `CREATE_SUSPENDED`, assigned to a fresh Job Object before their main thread
/// executes any instruction, and resumed only after assignment succeeds. Closing the `Group` handle (or process
/// death / hard kill of Broadsword) terminates every process in the tree via the Windows kernel.
pub mod group {
    use std::process::{Child, Command};

    /// Windows: configure `cmd` with `CREATE_SUSPENDED | extra_flags`, so it runs no instruction until `Group::start` puts
    /// it into its Job Object and resumes it.
    #[cfg(windows)]
    pub fn prepare_with_flags(cmd: &mut Command, extra_flags: u32) {
        use std::os::windows::process::CommandExt;
        const CREATE_SUSPENDED: u32 = 0x0000_0004;
        cmd.creation_flags(CREATE_SUSPENDED | extra_flags);
    }

    #[cfg(windows)]
    pub fn prepare(cmd: &mut Command) {
        prepare_with_flags(cmd, 0);
    }

    #[cfg(not(windows))]
    pub fn prepare_with_flags(cmd: &mut Command, _extra_flags: u32) {
        #[cfg(unix)]
        {
            use std::os::unix::process::CommandExt;
            cmd.process_group(0);
        }
        #[cfg(not(unix))]
        let _ = cmd;
    }

    #[cfg(not(windows))]
    pub fn prepare(cmd: &mut Command) {
        prepare_with_flags(cmd, 0);
    }

    #[cfg(windows)]
    pub struct Group(isize);

    #[cfg(windows)]
    #[repr(C)]
    struct ThreadEntry {
        size: u32,
        usage: u32,
        thread_id: u32,
        owner_pid: u32,
        base_pri: i32,
        delta_pri: i32,
        flags: u32,
    }

    #[cfg(windows)]
    #[repr(C)]
    #[derive(Default)]
    struct Accounting {
        total_user: i64,
        total_kernel: i64,
        period_user: i64,
        period_kernel: i64,
        page_faults: u32,
        total_processes: u32,
        active_processes: u32,
        terminated_processes: u32,
    }

    #[cfg(windows)]
    #[repr(C)]
    #[derive(Default)]
    struct ExtendedLimit {
        per_process_user_time: i64,
        per_job_user_time: i64,
        limit_flags: u32,
        min_working_set: usize,
        max_working_set: usize,
        active_process_limit: u32,
        affinity: usize,
        priority_class: u32,
        scheduling_class: u32,
        io: [u64; 6],
        process_memory_limit: usize,
        job_memory_limit: usize,
        peak_process_memory: usize,
        peak_job_memory: usize,
    }

    #[cfg(windows)]
    #[link(name = "kernel32")]
    extern "system" {
        fn CreateJobObjectW(attributes: *const core::ffi::c_void, name: *const u16) -> isize;
        fn AssignProcessToJobObject(job: isize, process: isize) -> i32;
        fn TerminateJobObject(job: isize, exit_code: u32) -> i32;
        fn SetInformationJobObject(
            job: isize,
            class: i32,
            info: *const core::ffi::c_void,
            len: u32,
        ) -> i32;
        fn QueryInformationJobObject(
            job: isize,
            class: i32,
            info: *mut core::ffi::c_void,
            len: u32,
            ret_len: *mut u32,
        ) -> i32;
        fn CloseHandle(h: isize) -> i32;
        fn CreateToolhelp32Snapshot(flags: u32, pid: u32) -> isize;
        fn Thread32First(snapshot: isize, entry: *mut ThreadEntry) -> i32;
        fn Thread32Next(snapshot: isize, entry: *mut ThreadEntry) -> i32;
        fn OpenThread(access: u32, inherit: i32, thread_id: u32) -> isize;
        fn ResumeThread(thread: isize) -> u32;
        fn GetCurrentProcess() -> isize;
        fn IsProcessInJob(process: isize, job: isize, result: *mut i32) -> i32;
        fn GetLastError() -> u32;
    }

    /// True if the current process is already running inside any Windows Job Object.
    #[cfg(windows)]
    pub fn current_process_in_job() -> bool {
        let mut inside: i32 = 0;
        // SAFETY: GetCurrentProcess() returns a valid pseudo-handle; `inside` is a valid out i32.
        unsafe { IsProcessInJob(GetCurrentProcess(), 0, &mut inside) != 0 && inside != 0 }
    }

    #[cfg(not(windows))]
    pub fn current_process_in_job() -> bool {
        false
    }

    #[cfg(windows)]
    impl Group {
        /// Put the SUSPENDED `child` (prepared via `prepare`) into a new kill-on-close Job Object, then resume it.
        /// Fails closed: if assignment or resume fails, terminates the child before returning Err.
        pub fn start(child: &Child) -> Result<Group, String> {
            use std::os::windows::io::AsRawHandle;
            // SAFETY: plain kernel32 calls on a handle we own (the job) and the child's process handle kept open by `child`.
            let group = unsafe {
                let job = CreateJobObjectW(std::ptr::null(), std::ptr::null());
                if job == 0 {
                    return Err(format!(
                        "cannot create its kill group (CreateJobObjectW: error {})",
                        GetLastError()
                    ));
                }
                let g = Group(job);
                const JOB_OBJECT_EXTENDED_LIMIT_INFORMATION: i32 = 9;
                const JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE: u32 = 0x0000_2000;
                let limit = ExtendedLimit {
                    limit_flags: JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE,
                    ..ExtendedLimit::default()
                };
                let len = std::mem::size_of::<ExtendedLimit>() as u32;
                if SetInformationJobObject(
                    job,
                    JOB_OBJECT_EXTENDED_LIMIT_INFORMATION,
                    &limit as *const ExtendedLimit as *const _,
                    len,
                ) == 0
                {
                    return Err(format!("cannot make its kill group kill on close (SetInformationJobObject: error {})", GetLastError()));
                }
                if AssignProcessToJobObject(job, child.as_raw_handle() as isize) == 0 {
                    return Err(format!(
                        "cannot put it in its kill group (AssignProcessToJobObject: error {})",
                        GetLastError()
                    ));
                }
                g
            };
            let why = match resume(child.id()) {
                Ok(n) if n >= 1 => return Ok(group),
                Ok(_) => "cannot resume it: no thread of it was found".to_string(),
                Err(e) => format!("cannot resume it: {e}"),
            };
            group.kill();
            Err(why)
        }

        /// Kill every process in the job.
        pub fn kill(&self) -> bool {
            // SAFETY: self.0 is a job handle this value owns.
            unsafe { TerminateJobObject(self.0, 1) != 0 }
        }

        /// Number of processes in the job currently running (`ActiveProcesses`).
        pub fn running(&self) -> Result<u32, String> {
            const JOB_OBJECT_BASIC_ACCOUNTING_INFORMATION: i32 = 1;
            let mut info = Accounting::default();
            let len = std::mem::size_of::<Accounting>() as u32;
            // SAFETY: self.0 is a valid job handle and `info` is sized for JOBOBJECT_BASIC_ACCOUNTING_INFORMATION.
            let ok = unsafe {
                QueryInformationJobObject(
                    self.0,
                    JOB_OBJECT_BASIC_ACCOUNTING_INFORMATION,
                    &mut info as *mut Accounting as *mut _,
                    len,
                    std::ptr::null_mut(),
                )
            };
            if ok == 0 {
                // SAFETY: plain kernel error getter.
                return Err(format!("QueryInformationJobObject: error {}", unsafe {
                    GetLastError()
                }));
            }
            Ok(info.active_processes)
        }
    }

    #[cfg(windows)]
    fn resume(pid: u32) -> Result<usize, String> {
        const TH32CS_SNAPTHREAD: u32 = 0x0000_0004;
        const THREAD_SUSPEND_RESUME: u32 = 0x0002;
        // SAFETY: snapshot and thread handles are closed before return; `entry` is initialized with its size.
        unsafe {
            let snap = CreateToolhelp32Snapshot(TH32CS_SNAPTHREAD, 0);
            if snap == -1 {
                return Err(format!(
                    "CreateToolhelp32Snapshot: error {}",
                    GetLastError()
                ));
            }
            let mut entry = ThreadEntry {
                size: std::mem::size_of::<ThreadEntry>() as u32,
                usage: 0,
                thread_id: 0,
                owner_pid: 0,
                base_pri: 0,
                delta_pri: 0,
                flags: 0,
            };
            let mut resumed = 0usize;
            let mut failed: Option<String> = None;
            let mut more = Thread32First(snap, &mut entry) != 0;
            while more {
                if entry.owner_pid == pid {
                    let t = OpenThread(THREAD_SUSPEND_RESUME, 0, entry.thread_id);
                    if t == 0 {
                        failed = Some(format!(
                            "OpenThread {}: error {}",
                            entry.thread_id,
                            GetLastError()
                        ));
                    } else {
                        match ResumeThread(t) {
                            u32::MAX => failed = Some(format!("ResumeThread {}: error {}", entry.thread_id, GetLastError())),
                            0 => failed = Some(format!("thread {} was already running: the command was not created suspended", entry.thread_id)),
                            _ => resumed += 1,
                        }
                        CloseHandle(t);
                    }
                }
                entry.size = std::mem::size_of::<ThreadEntry>() as u32;
                more = Thread32Next(snap, &mut entry) != 0;
            }
            CloseHandle(snap);
            match failed {
                Some(e) => Err(e),
                None => Ok(resumed),
            }
        }
    }

    #[cfg(windows)]
    impl Drop for Group {
        fn drop(&mut self) {
            // SAFETY: closing the job handle triggers JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE.
            unsafe {
                CloseHandle(self.0);
            }
        }
    }

    #[cfg(not(windows))]
    pub struct Group(u32);

    #[cfg(not(windows))]
    impl Group {
        pub fn start(child: &Child) -> Result<Group, String> {
            Ok(Group(child.id()))
        }

        pub fn kill(&self) -> bool {
            super::kill_tree(self.0);
            true
        }

        pub fn running(&self) -> Result<u32, String> {
            match super::process_state(self.0) {
                super::ProcState::Alive { .. } => Ok(1),
                super::ProcState::Gone => Ok(0),
            }
        }
    }

    /// Spawn `cmd` inside a kill-on-close Job Object on Windows (`CREATE_SUSPENDED | extra_flags`,
    /// `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`, then resumed), or in its own POSIX process group on Unix.
    pub fn spawn_contained(
        cmd: &mut Command,
        extra_flags: u32,
        spawn_err_prefix: &str,
    ) -> Result<(Child, Option<std::sync::Arc<Group>>), String> {
        prepare_with_flags(cmd, extra_flags);
        let mut child = cmd
            .spawn()
            .map_err(|e| format!("{spawn_err_prefix}: {e}"))?;
        match Group::start(&child) {
            Ok(g) => Ok((child, Some(std::sync::Arc::new(g)))),
            Err(why) => {
                let _ = child.kill();
                let _ = child.wait();
                Err(why)
            }
        }
    }
}

/// CPU use in percent over `sample` (blocks for that long).
pub fn cpu_percent(sample: std::time::Duration) -> Result<f64, String> {
    let (i0, b0) = cpu_times()?;
    std::thread::sleep(sample);
    let (i1, b1) = cpu_times()?;
    Ok(cpu_percent_from(
        i1.saturating_sub(i0),
        b1.saturating_sub(b0),
    ))
}

pub fn cpu_percent_from(idle_delta: u64, busy_delta: u64) -> f64 {
    let total = idle_delta + busy_delta;
    if total == 0 {
        0.0
    } else {
        busy_delta as f64 * 100.0 / total as f64
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn cpu_math() {
        assert_eq!(cpu_percent_from(0, 0), 0.0);
        assert_eq!(cpu_percent_from(75, 25), 25.0);
    }

    #[test]
    fn pid_reuse_guard() {
        let alive = |s| ProcState::Alive { start: s };
        assert!(same_process(Some(5), alive(Some(5))));
        assert!(!same_process(Some(5), alive(Some(6)))); // same pid, different process
        assert!(!same_process(Some(5), ProcState::Gone));
        assert!(same_process(None, alive(Some(6)))); // nothing recorded: trust the pid
        assert!(same_process(Some(5), alive(None))); // start unreadable: do not call it dead
                                                     // killing needs an exact match
        assert!(exact_match(Some(5), alive(Some(5))));
        assert!(!exact_match(Some(5), alive(Some(6))));
        assert!(!exact_match(Some(5), alive(None)));
        assert!(!exact_match(None, alive(Some(5))));
        assert!(!exact_match(Some(5), ProcState::Gone));
    }

    #[cfg(windows)]
    #[test]
    fn liveness_of_real_processes() {
        let me = std::process::id();
        let start = start_time(me).expect("own start time");
        assert!(is_alive(me, Some(start)));
        assert!(!is_alive(me, Some(start + 1)));
        let mut c = std::process::Command::new("cmd")
            .args(["/C", "exit 0"])
            .spawn()
            .unwrap();
        let pid = c.id();
        c.wait().unwrap();
        assert!(!is_alive(pid, None));
    }

    // `TerminateProcess` is asynchronous: `taskkill /F` returns while the target may still be exiting. A
    // grandchild is not ours to wait for, so `kill_tree` must itself wait until the whole tree is dead.
    #[cfg(windows)]
    #[test]
    fn kill_tree_returns_only_after_grandchildren_are_dead() {
        for _ in 0..20 {
            let mut root = std::process::Command::new("cmd")
                .args(["/C", "ping -n 30 127.0.0.1"])
                .stdout(std::process::Stdio::null())
                .stderr(std::process::Stdio::null())
                .spawn()
                .unwrap();
            let root_start = start_time(root.id()).expect("cmd start time");
            // Find descendants from the process table directly, not through `imp::pin_tree`, so a descendant
            // `kill_tree` fails to pin is still recorded and caught alive below. `kill_tree` runs as soon as
            // `ping.exe` is listed, so a freshly created descendant is exercised.
            let deadline = std::time::Instant::now() + std::time::Duration::from_secs(30);
            let tree: Vec<(u32, u64)> = loop {
                let table = imp::process_table();
                let mut tree: Vec<(u32, u64)> = Vec::new();
                let mut has_ping = false;
                let mut parents = vec![(root.id(), root_start)];
                while let Some((parent, parent_start)) = parents.pop() {
                    for (pid, ppid, exe) in &table {
                        if *ppid != parent || tree.iter().any(|&(p, _)| p == *pid) {
                            continue;
                        }
                        let Some(start) = start_time(*pid) else {
                            continue;
                        };
                        if start < parent_start {
                            continue;
                        }
                        has_ping |= exe.eq_ignore_ascii_case("ping.exe");
                        tree.push((*pid, start));
                        parents.push((*pid, start));
                    }
                }
                if has_ping {
                    break tree;
                }
                if std::time::Instant::now() >= deadline {
                    kill_tree(root.id());
                    let _ = root.wait();
                    panic!("cmd {} never started ping", root.id());
                }
                std::thread::sleep(std::time::Duration::from_millis(5));
            };
            kill_tree(root.id());
            let alive: Vec<u32> = tree
                .iter()
                .filter(|&&(pid, start)| is_alive(pid, Some(start)))
                .map(|&(pid, _)| pid)
                .collect();
            let _ = root.wait();
            assert!(
                alive.is_empty(),
                "descendants {alive:?} still alive after kill_tree"
            );
        }
    }

    #[cfg(windows)]
    #[test]
    fn real_calls_return_sane_values() {
        let d = disk(std::path::Path::new(".")).unwrap();
        assert!(d.total > 0 && d.free <= d.total);
        let r = ram().unwrap();
        assert!(r.total > 0 && r.avail <= r.total);
        let c = commit().unwrap();
        assert!(c.total > 0 && c.avail <= c.total);
    }

    #[cfg(unix)]
    #[test]
    fn real_calls_return_sane_values_unix() {
        let me = std::process::id();
        assert!(is_alive(me, start_time(me)));
        let d = disk(std::path::Path::new(".")).unwrap();
        assert!(d.total > 0 && d.free <= d.total);
        let d_file = disk(std::path::Path::new("Cargo.toml")).unwrap();
        assert_eq!(d.total, d_file.total);
        assert!(disk(std::path::Path::new("/nonexistent-broadsword-disk-probe")).is_err());
    }

    #[cfg(unix)]
    #[test]
    fn unix_kill_guards_reject_zero_init_self_and_own_pgrp() {
        let me = std::process::id();
        let pgrp = unix_kill::current_pgrp();
        assert!(unix_kill::probe_pid(me));
        assert!(!unix_kill::probe_pid(0));
        assert!(!unix_kill::kill_pid(0));
        assert!(!unix_kill::kill_pid(1));
        assert!(!unix_kill::kill_pid(me));
        assert!(!unix_kill::kill_pgid(0));
        assert!(!unix_kill::kill_pgid(1));
        assert!(!unix_kill::kill_pgid(pgrp));
        kill_tree(0);
        kill_tree(1);
        kill_tree(me);
    }

    // SIGKILL is asynchronous: `kill(2)` returns while the target still runs its exit path. A
    // grandchild is not ours to reap, so `kill_tree` must itself wait until the whole tree is dead.
    #[cfg(unix)]
    #[test]
    fn kill_tree_returns_only_after_grandchildren_are_dead() {
        use std::io::BufRead;
        use std::os::unix::process::CommandExt;
        for _ in 0..20 {
            let mut root = std::process::Command::new("sh")
                .args(["-c", "sleep 30 & echo $!; wait"])
                .stdout(std::process::Stdio::piped())
                .process_group(0)
                .spawn()
                .unwrap();
            let mut line = String::new();
            std::io::BufReader::new(root.stdout.take().unwrap())
                .read_line(&mut line)
                .unwrap();
            let leaf: u32 = line.trim().parse().unwrap();
            let start = start_time(leaf).expect("grandchild is running");
            kill_tree(root.id());
            let alive = is_alive(leaf, Some(start));
            let _ = root.wait();
            assert!(!alive, "grandchild {leaf} still alive after kill_tree");
        }
    }

    #[test]
    fn posix_proc_and_df_parsers_handle_edge_cases() {
        // comm containing spaces and ')'
        let stat =
            "1234 (worker ) 1) S 1 1234 1234 0 -1 4194304 10 0 0 0 1 2 0 0 20 0 1 0 987654 100 10";
        assert_eq!(posix_parse::proc_stat(stat), Some(('S', 987654)));

        let mem = "MemTotal:       16384000 kB\nMemFree:         2000000 kB\nMemAvailable:    8192000 kB\nCommitLimit:    24576000 kB\nCommitted_AS:   12288000 kB\n";
        let r = posix_parse::proc_meminfo(mem).unwrap();
        assert_eq!((r.total, r.avail), (16384000 * 1024, 8192000 * 1024));
        let c = posix_parse::proc_commitinfo(mem).unwrap();
        assert_eq!((c.total, c.avail), (24576000 * 1024, 12288000 * 1024));

        let cpu = "cpu  100 10 50 1000 40 5 5 10 0 0\ncpu0 50 5 25 500 20 2 3 5 0 0\n";
        assert_eq!(posix_parse::proc_cpu_stat(cpu).unwrap(), (1040, 180));

        let df = "Filesystem 1024-blocks Used Available Capacity Mounted on\n/dev/sda1 100000 40000 60000 40% /\n";
        let d = posix_parse::df_pk(df).unwrap();
        assert_eq!((d.total, d.free), (100000 * 1024, 60000 * 1024));

        assert_eq!(posix_parse::proc_ppid_pgid(stat), Some((1, 1234)));
        let desc =
            posix_parse::descendants_from_table(10, &[(11, 10), (12, 10), (13, 11), (99, 1)]);
        assert_eq!(desc, vec![11, 12, 13]);
    }
}
