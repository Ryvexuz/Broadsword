//! Linux RAM and allocation headroom. No part of this probe starts or pauses jobs.

use super::{posix_parse, Commit, Ram, RamStatus};
use std::fs;
use std::path::{Component, Path, PathBuf};

fn read(path: &str) -> Result<String, String> {
    fs::read_to_string(path).map_err(|e| format!("cannot read {path}: {e}"))
}

pub fn ram() -> Result<Ram, String> {
    Ok(ram_status()?.effective)
}

pub(crate) fn ram_status() -> Result<RamStatus, String> {
    let host = posix_parse::proc_meminfo(&read("/proc/meminfo")?)?;
    available_ram(host, Path::new("/proc/self"))
}

fn available_ram(host: Ram, proc_self: &Path) -> Result<RamStatus, String> {
    let mut status = RamStatus::from(host);
    if let Some((mount, relative)) = visible_cgroup(proc_self) {
        status.include_cgroups(&mount, &relative)?;
    }
    Ok(status)
}

// A container can expose host meminfo without exposing its cgroup hierarchy.
fn visible_cgroup(proc_self: &Path) -> Option<(PathBuf, PathBuf)> {
    let groups = fs::read_to_string(proc_self.join("cgroup")).ok()?;
    let group = groups.lines().find_map(|line| line.strip_prefix("0::"))?;
    let mounts = fs::read_to_string(proc_self.join("mountinfo")).ok()?;
    cgroup_mount(group, &mounts)
}

impl RamStatus {
    fn include_cgroups(&mut self, mount: &Path, relative: &Path) -> Result<(), String> {
        if !mount.join(relative).is_dir() {
            return Ok(());
        }
        // An unlimited leaf can share a finite parent with busy siblings.
        // Include the mount itself, which may be the root of a delegated subtree.
        for ancestor in relative.ancestors() {
            if let Some(scope) = cgroup_ram(&mount.join(ancestor))? {
                self.effective.total = self.effective.total.min(scope.total);
                self.effective.avail = self.effective.avail.min(scope.avail);
                self.max_used_percent = self.max_used_percent.max(scope.used_percent());
            }
        }
        Ok(())
    }
}

/// Use the widest visible v2 mount covering our membership. Both paths in
/// mountinfo are escaped, whereas /proc/self/cgroup gives the literal path.
fn cgroup_mount(group: &str, mounts: &str) -> Option<(PathBuf, PathBuf)> {
    fn unescape(field: &str) -> PathBuf {
        use std::os::unix::ffi::OsStringExt;

        let mut bytes = field.as_bytes();
        let mut path = Vec::with_capacity(bytes.len());
        while let Some((&byte, rest)) = bytes.split_first() {
            if let [b'\\', a @ b'0'..=b'3', b @ b'0'..=b'7', c @ b'0'..=b'7', tail @ ..] = bytes {
                path.push((a - b'0') * 64 + (b - b'0') * 8 + (c - b'0'));
                bytes = tail;
            } else {
                path.push(byte);
                bytes = rest;
            }
        }
        std::ffi::OsString::from_vec(path).into()
    }
    let group = Path::new(group);
    if !group.is_absolute() || group.components().any(|c| c == Component::ParentDir) {
        return None;
    }
    mounts
        .lines()
        .filter_map(|line| {
            let (fields, fs) = line.split_once(" - ")?;
            fs.strip_prefix("cgroup2 ")?;
            let mut fields = fields.split_ascii_whitespace();
            let root = unescape(fields.nth(3)?);
            let mount = unescape(fields.next()?);
            let relative = group.strip_prefix(root).ok()?;
            Some((mount, relative.to_path_buf()))
        })
        .max_by_key(|(_, relative)| relative.components().count())
}

fn cgroup_ram(dir: &Path) -> Result<Option<Ram>, String> {
    let path = dir.join("memory.max");
    let limit = match fs::read_to_string(&path) {
        // The real root and groups without the memory controller have no pair.
        Err(e)
            if e.kind() == std::io::ErrorKind::NotFound
                && matches!(dir.join("memory.current").try_exists(), Ok(false)) =>
        {
            return Ok(None)
        }
        Err(e) => return Err(format!("cannot read {}: {e}", path.display())),
        Ok(s) => s,
    };
    if limit.trim() == "max" {
        return Ok(None);
    }
    let total = limit
        .trim()
        .parse::<u64>()
        .map_err(|_| format!("invalid {}", path.display()))?;
    let path = dir.join("memory.current");
    let current = fs::read_to_string(&path)
        .map_err(|e| format!("cannot read {}: {e}", path.display()))?
        .trim()
        .parse::<u64>()
        .map_err(|_| format!("invalid {}", path.display()))?;
    // memory.current includes reclaimable file cache. The counters can race.
    let used = current.saturating_sub(inactive_file(dir)?);
    Ok(Some(Ram {
        total,
        avail: total.saturating_sub(used),
    }))
}

fn inactive_file(dir: &Path) -> Result<u64, String> {
    let path = dir.join("memory.stat");
    let stat = match fs::read_to_string(&path) {
        Ok(stat) => stat,
        // If the cache counter is absent, keep the hard limit and discount nothing.
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => return Ok(0),
        Err(e) => return Err(format!("cannot read {}: {e}", path.display())),
    };
    for line in stat.lines() {
        let mut fields = line.split_ascii_whitespace();
        if fields.next() == Some("inactive_file") {
            return fields
                .next()
                .and_then(|n| n.parse().ok())
                .ok_or_else(|| format!("invalid inactive_file in {}", path.display()));
        }
    }
    Ok(0)
}

/// CommitLimit already includes swap. In heuristic and always-overcommit
/// modes it isn't enforced, and spare swap is not available physical RAM.
pub fn commit() -> Result<Commit, String> {
    let mode = read("/proc/sys/vm/overcommit_memory")?;
    match host_budget(&mode, &read("/proc/meminfo")?)? {
        Budget::Physical(host) => {
            let Ram { avail, total } = available_ram(host, Path::new("/proc/self"))?.effective;
            Ok(Commit { avail, total })
        }
        // Mode 2 enforces a system-wide commit budget independent of cgroup RAM limits.
        Budget::Strict(commit) => Ok(commit),
    }
}

#[derive(Debug, PartialEq, Eq)]
enum Budget {
    Physical(Ram),
    Strict(Commit),
}

fn host_budget(mode: &str, meminfo: &str) -> Result<Budget, String> {
    match mode.trim() {
        "0" | "1" => posix_parse::proc_meminfo(meminfo).map(Budget::Physical),
        "2" => posix_parse::proc_commitinfo(meminfo).map(Budget::Strict),
        _ => Err("invalid /proc/sys/vm/overcommit_memory".into()),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    // The review's slot-probe.log, converted from bytes to procfs kB.
    const REVIEW: &str = "MemTotal: 15087684 kB\nMemAvailable: 9630192 kB\n\
        CommitLimit: 11738140 kB\nCommitted_AS: 29003368 kB\n";

    #[test]
    fn only_strict_mode_treats_the_review_commit_limit_as_exhausted() {
        let host = posix_parse::proc_meminfo(REVIEW).unwrap();
        assert_eq!(host.avail, 9_861_316_608);
        for mode in ["0\n", "1\n"] {
            assert_eq!(host_budget(mode, REVIEW).unwrap(), Budget::Physical(host));
        }
        assert_eq!(
            host_budget("2\n", REVIEW).unwrap(),
            Budget::Strict(Commit {
                total: 12_019_855_360,
                avail: 0
            })
        );
    }

    #[test]
    fn free_swap_neither_hides_low_ram_nor_counts_twice_in_strict_mode() {
        let text = "MemTotal: 4096 kB\nMemAvailable: 0 kB\nSwapTotal: 8192 kB\nSwapFree: 8192 kB\n";
        for mode in ["0", "1"] {
            assert_eq!(
                host_budget(mode, text).unwrap(),
                Budget::Physical(Ram {
                    total: 4096 * 1024,
                    avail: 0
                })
            );
        }
        assert_eq!(
            posix_parse::proc_meminfo(text).unwrap().used_percent(),
            100.0
        );
        let strict = format!("{text}CommitLimit: 10240 kB\nCommitted_AS: 9728 kB\n");
        assert_eq!(
            host_budget("2", &strict).unwrap(),
            Budget::Strict(Commit {
                total: 10240 * 1024,
                avail: 512 * 1024
            })
        );
    }

    #[test]
    fn incomplete_counters_do_not_invent_a_budget() {
        let old = "MemTotal: 4096 kB\nMemFree: 12 kB\nCached: 4000 kB\n";
        assert_eq!(posix_parse::proc_meminfo(old).unwrap().avail, 12 * 1024);
        assert!(host_budget("0", "MemTotal: 128 kB\n").is_err());
        assert!(host_budget("1", "MemTotal: 0 kB\nMemAvailable: 0 kB\n").is_err());
        assert!(host_budget("0", "MemTotal: 1 kB\nMemAvailable: 2 kB\n").is_err());
        assert!(host_budget("2", &format!("{old}CommitLimit: 10 kB\n")).is_err());
        assert!(host_budget("2", &format!("{old}Committed_AS: 4 kB\n")).is_err());
        assert!(host_budget("2", "CommitLimit: 0 kB\nCommitted_AS: 0 kB\n").is_err());
        assert!(host_budget("2", "CommitLimit: 1 kB\nCommitted_AS: bad\n").is_err());
        assert!(host_budget("", REVIEW).is_err());
        assert!(host_budget("3", REVIEW).is_err());
    }

    #[test]
    fn mounts_resolve_delegated_roots_and_escaped_paths() {
        let subtree = r"11 2 0:30 /user\040slice /mnt/a\040b ro - cgroup2 cgroup2 rw";
        let group = r"/user slice/app\x2dbot";
        let (mount, relative) = cgroup_mount(group, subtree).unwrap();
        assert_eq!(mount, Path::new("/mnt/a b"));
        assert_eq!(relative, Path::new(r"app\x2dbot"));
        let both = format!("{subtree}\n12 2 0:30 / /sys/fs/cgroup rw - cgroup2 cgroup2 rw");
        assert_eq!(
            cgroup_mount(group, &both).unwrap().0,
            Path::new("/sys/fs/cgroup")
        );
        assert!(cgroup_mount("/other", subtree).is_none());
        assert!(cgroup_mount("/../other", &both).is_none());
        let escaped = r"13 2 0:30 / /mnt/\134040\011\012\043 ro - cgroup2 cgroup2 rw";
        assert_eq!(
            cgroup_mount("/", escaped).unwrap().0,
            Path::new("/mnt/\\040\t\n#")
        );
    }

    struct Fixture(PathBuf);

    impl Fixture {
        fn new(name: &str) -> Self {
            let dir = Path::new(env!("CARGO_MANIFEST_DIR"))
                .join("../../scratch")
                .join(format!("memory-{name}-{}", std::process::id()));
            fs::create_dir(&dir).unwrap();
            Self(dir)
        }
    }

    impl Drop for Fixture {
        fn drop(&mut self) {
            let result = fs::remove_dir_all(&self.0);
            if !std::thread::panicking() {
                result.unwrap();
            }
        }
    }

    #[test]
    fn inaccessible_cgroup_membership_or_mount_preserves_host_reading() {
        let proc_self = Fixture::new("proc");
        let membership = proc_self.0.join("cgroup");
        let mounts = proc_self.0.join("mountinfo");
        let host = Ram {
            total: 16000,
            avail: 8000,
        };
        let check_host = || {
            let status = available_ram(host, &proc_self.0).unwrap();
            assert_eq!(status.effective, host);
            assert_eq!(status.max_used_percent, host.used_percent());
        };
        check_host();
        fs::write(&membership, "0::/app\n").unwrap();
        check_host();
        fs::write(&mounts, "1 2 0:3 / /proc rw - proc proc rw\n").unwrap();
        check_host();
        fs::write(&membership, "0::/../app\n").unwrap();
        let mount = proc_self
            .0
            .to_str()
            .unwrap()
            .replace('\\', "\\134")
            .replace(' ', "\\040");
        fs::write(
            &mounts,
            format!("1 2 0:3 / {mount} rw - cgroup2 cgroup2 rw\n"),
        )
        .unwrap();
        check_host();

        // Once discovery succeeds, an incomplete pair must still reach the caller.
        fs::write(&membership, "0::/\n").unwrap();
        fs::write(proc_self.0.join("memory.max"), "1000\n").unwrap();
        assert!(available_ram(host, &proc_self.0)
            .unwrap_err()
            .contains("memory.current"));
    }

    #[test]
    fn missing_cgroup_directory_preserves_host_reading() {
        let mount = Fixture::new("missing");
        fs::write(mount.0.join("memory.max"), "1000\n").unwrap();
        fs::write(mount.0.join("memory.current"), "900\n").unwrap();
        fs::write(mount.0.join("memory.stat"), "inactive_file 0\n").unwrap();
        let host = Ram {
            total: 16000,
            avail: 8000,
        };
        let mut status = RamStatus::from(host);
        status
            .include_cgroups(&mount.0, Path::new("missing"))
            .unwrap();
        assert_eq!(status.effective, host);
        assert_eq!(status.max_used_percent, host.used_percent());
    }

    #[test]
    fn inactive_file_cache_is_reclaimable_within_a_cgroup() {
        let mount = Fixture::new("cache");
        fs::write(mount.0.join("memory.max"), "10000\n").unwrap();
        fs::write(mount.0.join("memory.current"), "9900\n").unwrap();
        fs::write(
            mount.0.join("memory.stat"),
            "anon 900\nfile 9000\ninactive_file 8900\nactive_file 100\n",
        )
        .unwrap();
        let mut status = RamStatus::from(Ram {
            total: 20000,
            avail: 19000,
        });
        status.include_cgroups(&mount.0, Path::new("")).unwrap();
        assert_eq!(
            status.effective,
            Ram {
                total: 10000,
                avail: 9000
            }
        );
        assert_eq!(status.max_used_percent, 10.0);

        // The files can be sampled on opposite sides of a cache eviction.
        fs::write(mount.0.join("memory.current"), "8000\n").unwrap();
        assert_eq!(cgroup_ram(&mount.0).unwrap().unwrap().avail, 10000);
        fs::write(mount.0.join("memory.stat"), "inactive_file bad\n").unwrap();
        assert!(cgroup_ram(&mount.0).unwrap_err().contains("inactive_file"));
    }

    #[test]
    fn finite_ancestor_includes_siblings_even_under_an_unlimited_leaf() {
        let fixture = Fixture::new("ancestors");
        let mount = &fixture.0;
        let parent = mount.join("parent");
        let leaf = parent.join("leaf");
        fs::create_dir_all(&leaf).unwrap();
        let sample = |host: Ram| {
            let mut status = RamStatus::from(host);
            status.include_cgroups(mount, Path::new("parent/leaf"))?;
            Ok::<_, String>(status)
        };
        let host = Ram {
            total: 16000,
            avail: 8000,
        };
        fs::write(leaf.join("memory.max"), "max\n").unwrap();
        fs::write(parent.join("memory.max"), "2000\n").unwrap();
        assert!(sample(host).unwrap_err().contains("memory.current"));
        fs::write(parent.join("memory.current"), "400\n").unwrap();
        fs::write(mount.join("memory.max"), "10000\n").unwrap();
        fs::write(mount.join("memory.current"), "9500\n").unwrap();
        let status = sample(host).unwrap();
        assert_eq!(
            status.effective,
            Ram {
                total: 2000,
                avail: 500
            }
        );
        assert_eq!(status.max_used_percent, 95.0);
        fs::write(mount.join("memory.current"), "10001\n").unwrap();
        assert_eq!(sample(host).unwrap().effective.avail, 0);
        fs::write(mount.join("memory.max"), "max\n").unwrap();
        let low = sample(Ram {
            total: 16000,
            avail: 800,
        })
        .unwrap();
        assert_eq!(low.effective.avail, 800);
        assert_eq!(low.max_used_percent, 95.0);
        fs::write(parent.join("memory.current"), "bad\n").unwrap();
        assert!(sample(host).unwrap_err().contains("memory.current"));
        fs::write(parent.join("memory.max"), "bad\n").unwrap();
        assert!(sample(host).unwrap_err().contains("memory.max"));
        fs::remove_file(parent.join("memory.max")).unwrap();
        assert!(sample(host).unwrap_err().contains("memory.max"));
    }

    #[test]
    fn live_linux_probes_return_bounded_values() {
        let r = ram().unwrap();
        let c = commit().unwrap();
        assert!(r.total > 0 && r.avail <= r.total);
        assert!(c.total > 0 && c.avail <= c.total);
    }
}
