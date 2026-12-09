//! All OS calls live here so other platforms can be added later.
//! Windows implementation uses kernel32 directly (no external crates).

#[derive(Debug, Clone, Copy)]
pub struct Disk {
    pub free: u64,
    pub total: u64,
}

#[derive(Debug, Clone, Copy)]
pub struct Ram {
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
    use super::{Disk, ProcState, Ram};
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
        fn GetDiskFreeSpaceExW(dir: *const u16, avail: *mut u64, total: *mut u64, total_free: *mut u64) -> i32;
        fn GlobalMemoryStatusEx(buf: *mut MemoryStatusEx) -> i32;
        // FILETIME is two u32 (low, high) = one little-endian u64.
        fn GetSystemTimes(idle: *mut u64, kernel: *mut u64, user: *mut u64) -> i32;
        fn OpenProcess(access: u32, inherit: i32, pid: u32) -> isize;
        fn CloseHandle(h: isize) -> i32;
        fn GetExitCodeProcess(h: isize, code: *mut u32) -> i32;
        fn GetProcessTimes(h: isize, creation: *mut u64, exit: *mut u64, kernel: *mut u64, user: *mut u64) -> i32;
        fn GetLastError() -> u32;
    }

    const PROCESS_QUERY_LIMITED_INFORMATION: u32 = 0x1000;
    const STILL_ACTIVE: u32 = 259;
    const ERROR_ACCESS_DENIED: u32 = 5;

    pub fn process_state(pid: u32) -> ProcState {
        // SAFETY: plain handle calls; the handle is closed before returning and the out pointers are valid.
        unsafe {
            let h = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, 0, pid);
            if h == 0 {
                // A process we may not open still exists: never call it dead on a guess.
                return if GetLastError() == ERROR_ACCESS_DENIED { ProcState::Alive { start: None } } else { ProcState::Gone };
            }
            let mut code = 0u32;
            let state = if GetExitCodeProcess(h, &mut code) != 0 && code != STILL_ACTIVE {
                ProcState::Gone
            } else {
                let (mut c, mut e, mut k, mut u) = (0u64, 0u64, 0u64, 0u64);
                let ok = GetProcessTimes(h, &mut c, &mut e, &mut k, &mut u) != 0;
                ProcState::Alive { start: ok.then_some(c) }
            };
            CloseHandle(h);
            state
        }
    }

    pub fn disk(path: &Path) -> Result<Disk, String> {
        let wide: Vec<u16> = path.as_os_str().encode_wide().chain(std::iter::once(0)).collect();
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
        Ok(Ram { avail: s.avail_phys, total: s.total_phys })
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

#[cfg(not(windows))]
mod imp {
    use super::{Disk, ProcState, Ram};
    use std::path::Path;
    pub fn process_state(_: u32) -> ProcState {
        ProcState::Alive { start: None } // not implemented here: never claim a process is gone
    }
    pub fn disk(_: &Path) -> Result<Disk, String> {
        Err("disk query not implemented on this platform".into())
    }
    pub fn ram() -> Result<Ram, String> {
        Err("RAM query not implemented on this platform".into())
    }
    pub fn cpu_times() -> Result<(u64, u64), String> {
        Err("CPU query not implemented on this platform".into())
    }
}

pub use imp::{cpu_times, disk, process_state, ram};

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

/// Kill a process and everything it started.
pub fn kill_tree(pid: u32) {
    #[cfg(windows)]
    let _ = std::process::Command::new("taskkill")
        .args(["/T", "/F", "/PID", &pid.to_string()])
        .stdout(std::process::Stdio::null())
        .stderr(std::process::Stdio::null())
        .status();
    #[cfg(not(windows))]
    let _ = std::process::Command::new("kill").args(["-9", &pid.to_string()]).status();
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
    pub fn prepare_with_flags(_cmd: &mut Command, _extra_flags: u32) {}

    #[cfg(not(windows))]
    pub fn prepare(_cmd: &mut Command) {}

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
        fn SetInformationJobObject(job: isize, class: i32, info: *const core::ffi::c_void, len: u32) -> i32;
        fn QueryInformationJobObject(job: isize, class: i32, info: *mut core::ffi::c_void, len: u32, ret_len: *mut u32) -> i32;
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
                    return Err(format!("cannot create its kill group (CreateJobObjectW: error {})", GetLastError()));
                }
                let g = Group(job);
                const JOB_OBJECT_EXTENDED_LIMIT_INFORMATION: i32 = 9;
                const JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE: u32 = 0x0000_2000;
                let limit = ExtendedLimit { limit_flags: JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE, ..ExtendedLimit::default() };
                let len = std::mem::size_of::<ExtendedLimit>() as u32;
                if SetInformationJobObject(job, JOB_OBJECT_EXTENDED_LIMIT_INFORMATION, &limit as *const ExtendedLimit as *const _, len) == 0 {
                    return Err(format!("cannot make its kill group kill on close (SetInformationJobObject: error {})", GetLastError()));
                }
                if AssignProcessToJobObject(job, child.as_raw_handle() as isize) == 0 {
                    return Err(format!("cannot put it in its kill group (AssignProcessToJobObject: error {})", GetLastError()));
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
            let ok = unsafe { QueryInformationJobObject(self.0, JOB_OBJECT_BASIC_ACCOUNTING_INFORMATION, &mut info as *mut Accounting as *mut _, len, std::ptr::null_mut()) };
            if ok == 0 {
                // SAFETY: plain kernel error getter.
                return Err(format!("QueryInformationJobObject: error {}", unsafe { GetLastError() }));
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
                return Err(format!("CreateToolhelp32Snapshot: error {}", GetLastError()));
            }
            let mut entry = ThreadEntry { size: std::mem::size_of::<ThreadEntry>() as u32, usage: 0, thread_id: 0, owner_pid: 0, base_pri: 0, delta_pri: 0, flags: 0 };
            let mut resumed = 0usize;
            let mut failed: Option<String> = None;
            let mut more = Thread32First(snap, &mut entry) != 0;
            while more {
                if entry.owner_pid == pid {
                    let t = OpenThread(THREAD_SUSPEND_RESUME, 0, entry.thread_id);
                    if t == 0 {
                        failed = Some(format!("OpenThread {}: error {}", entry.thread_id, GetLastError()));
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
    pub struct Group;

    #[cfg(not(windows))]
    impl Group {
        pub fn start(_child: &Child) -> Result<Group, String> {
            Err("Windows Job Object containment is only available on Windows".into())
        }

        pub fn kill(&self) -> bool {
            false
        }

        pub fn running(&self) -> Result<u32, String> {
            Err("Windows Job Object containment is only available on Windows".into())
        }
    }

    /// Spawn `cmd` inside a kill-on-close Job Object on Windows (`CREATE_SUSPENDED | extra_flags`,
    /// `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`, then resumed), returning `(Child, Some(Arc<Group>))`.
    /// On non-Windows platforms, spawns normally and returns `(Child, None)`.
    pub fn spawn_contained(
        cmd: &mut Command,
        extra_flags: u32,
        spawn_err_prefix: &str,
    ) -> Result<(Child, Option<std::sync::Arc<Group>>), String> {
        prepare_with_flags(cmd, extra_flags);
        let mut child = cmd
            .spawn()
            .map_err(|e| format!("{spawn_err_prefix}: {e}"))?;
        #[cfg(windows)]
        {
            match Group::start(&child) {
                Ok(g) => Ok((child, Some(std::sync::Arc::new(g)))),
                Err(why) => {
                    let _ = child.kill();
                    let _ = child.wait();
                    Err(why)
                }
            }
        }
        #[cfg(not(windows))]
        {
            Ok((child, None))
        }
    }
}

/// CPU use in percent over `sample` (blocks for that long).
pub fn cpu_percent(sample: std::time::Duration) -> Result<f64, String> {
    let (i0, b0) = cpu_times()?;
    std::thread::sleep(sample);
    let (i1, b1) = cpu_times()?;
    Ok(cpu_percent_from(i1.saturating_sub(i0), b1.saturating_sub(b0)))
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
        let mut c = std::process::Command::new("cmd").args(["/C", "exit 0"]).spawn().unwrap();
        let pid = c.id();
        c.wait().unwrap();
        assert!(!is_alive(pid, None));
    }

    #[cfg(windows)]
    #[test]
    fn real_calls_return_sane_values() {
        let d = disk(std::path::Path::new(".")).unwrap();
        assert!(d.total > 0 && d.free <= d.total);
        let r = ram().unwrap();
        assert!(r.total > 0 && r.avail <= r.total);
    }
}
