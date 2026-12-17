//! Phase 4B-2 Transport Reconciliation Benchmark (Section 18).
//!
//! Compares three std-only telemetry/event transport architectures on Broadsword's
//! streaming patterns (`K = 1, 4, 16` consumers, `64B..8KB` payloads, high-rate job
//! telemetry bursts, and slow-straggler isolation), measuring p50/p95/p99 latency,
//! peak throughput, drop/coalescing behavior, ring footprint, and process RSS:
//!
//! 1. `SlotEpoch`: Main ring (2048) + spill ring (4096) + per-slot epoch fences +
//!    periodic 64-msg cross-consumer liveness/cycle tracking (LL A7/A8 model).
//! 2. `PerConsumerSpsc`: Independent per-consumer bounded SPSC ring (`cap = 256`
//!    non-blocking drop-oldest/coalescing with `resync_missed` counter; plus a
//!    `cap = 2048` bounded lossless SPSC control).
//! 3. `ArcSnapshot`: Shared immutable `Arc<Frame>` broadcast with atomic sequence
//!    fast-check for latest-state UI/MCP telemetry.
//!
//! Run:
//!   cargo run --release --offline --locked -p broadsword --example transport_bench
//!   cargo run --release --offline --locked -p broadsword --example transport_bench -- --self-test
//!   cargo run --release --offline --locked -p broadsword --example transport_bench -- --inject-real-drop
//!   cargo run --release --offline --locked -p broadsword --example transport_bench -- --inject-real-corrupt

use std::hint;
use std::process;
use std::sync::atomic::{AtomicBool, AtomicU64, AtomicUsize, Ordering};
use std::sync::{Arc, Barrier, Mutex};
use std::thread;
use std::time::{Duration, Instant};

const SLOT_MAIN_CAP: usize = 2048;
const SLOT_SPILL_CAP: usize = 4096;
const SPSC_COALESCE_CAP: usize = 256;
const SPSC_LOSSLESS_CAP: usize = 2048;
const LIVENESS_POLL_INTERVAL: u64 = 64;

#[derive(Clone, Debug)]
struct Frame {
    seq: u64,
    producer_id: u32,
    sent_ns: u64,
    checksum: u64,
    corrupt_on_seal: bool,
    payload: Arc<[u8]>,
}

impl Frame {
    fn new(producer_id: u32, sent_ns: u64, payload_len: usize, corrupt_on_seal: bool) -> Self {
        let mut payload = vec![0u8; payload_len];
        let seed = sent_ns
            .wrapping_mul(0x9E37_79B9_7F4A_7C15)
            .wrapping_add(u64::from(producer_id));
        for (i, b) in payload.iter_mut().enumerate() {
            *b = (seed.wrapping_shr((i as u32 % 8) * 4) ^ (i as u64)) as u8;
        }
        Self {
            seq: 0,
            producer_id,
            sent_ns,
            checksum: 0,
            corrupt_on_seal,
            payload: Arc::from(payload),
        }
    }

    fn seal_seq(&mut self, seq: u64) {
        self.seq = seq;
        self.checksum = fnv1a_frame(self.seq, self.producer_id, self.sent_ns, &self.payload);
        if self.corrupt_on_seal && !self.payload.is_empty() {
            let mut corrupted = self.payload.to_vec();
            corrupted[0] ^= 0xFF;
            self.payload = Arc::from(corrupted);
        }
    }

    fn verify(&self) -> bool {
        fnv1a_frame(self.seq, self.producer_id, self.sent_ns, &self.payload) == self.checksum
    }
}

fn fnv1a_frame(seq: u64, producer_id: u32, sent_ns: u64, payload: &[u8]) -> u64 {
    let mut h: u64 = 0xcbf2_9ce4_8422_2325;
    for chunk in [
        seq.to_le_bytes().as_slice(),
        producer_id.to_le_bytes().as_slice(),
        sent_ns.to_le_bytes().as_slice(),
        payload,
    ] {
        for &b in chunk {
            h ^= u64::from(b);
            h = h.wrapping_mul(0x0100_0000_01b3);
        }
    }
    h
}

#[derive(Clone, Copy, Debug)]
enum ConsumerRole {
    Fast,
    PreemptedFast,
    SlowStraggler,
}

#[derive(Clone, Debug, Default)]
struct ConsumerStats {
    delivered: u64,
    checksum_errors: u64,
    order_errors: u64,
    latencies_ns: Vec<u64>,
}

#[derive(Clone, Debug)]
struct BenchResult {
    arm: &'static str,
    scenario: String,
    k: usize,
    payload_bytes: usize,
    total_sent: u64,
    total_delivered: u64,
    coalesced_or_evicted: u64,
    checksum_errors: u64,
    order_errors: u64,
    elapsed_ms: f64,
    throughput_mmsgs: f64,
    throughput_mb_s: f64,
    p50_us: f64,
    p95_us: f64,
    p99_us: f64,
    ring_mem_mb: f64,
    ws_mb: f64,
    peak_rss_mb: f64,
}

#[cfg(windows)]
mod os_metrics {
    #[repr(C)]
    #[derive(Default)]
    struct ProcessMemoryCounters {
        cb: u32,
        page_fault_count: u32,
        peak_working_set_size: usize,
        working_set_size: usize,
        quota_peak_paged_pool_usage: usize,
        quota_paged_pool_usage: usize,
        quota_peak_non_paged_pool_usage: usize,
        quota_non_paged_pool_usage: usize,
        pagefile_usage: usize,
        peak_pagefile_usage: usize,
    }

    #[link(name = "kernel32")]
    extern "system" {
        fn GetCurrentProcess() -> isize;
        fn GetCurrentThread() -> isize;
        fn QueryThreadCycleTime(thread: isize, cycle_time: *mut u64) -> i32;
        fn K32GetProcessMemoryInfo(
            process: isize,
            ppsmem_counters: *mut ProcessMemoryCounters,
            cb: u32,
        ) -> i32;
    }

    pub fn thread_cycles() -> u64 {
        let mut cycles = 0u64;
        // SAFETY: valid pseudo-handle and stack-allocated out pointer.
        unsafe {
            QueryThreadCycleTime(GetCurrentThread(), &mut cycles);
        }
        cycles
    }

    pub fn working_set_mb() -> (f64, f64) {
        let mut pmc = ProcessMemoryCounters {
            cb: std::mem::size_of::<ProcessMemoryCounters>() as u32,
            ..Default::default()
        };
        // SAFETY: valid pseudo-handle and properly sized struct.
        let ok = unsafe { K32GetProcessMemoryInfo(GetCurrentProcess(), &mut pmc, pmc.cb) };
        if ok != 0 {
            (
                pmc.working_set_size as f64 / (1024.0 * 1024.0),
                pmc.peak_working_set_size as f64 / (1024.0 * 1024.0),
            )
        } else {
            (0.0, 0.0)
        }
    }
}

#[cfg(any(target_os = "linux", test))]
fn parse_proc_status_kb(rest: &str) -> Option<u64> {
    let mut parts = rest.split_whitespace();
    let val = parts.next()?.parse::<u64>().ok()?;
    match parts.next() {
        None | Some("kB") => Some(val),
        Some(_) => None,
    }
}

#[cfg(any(target_os = "linux", test))]
fn parse_proc_status_rss_mb(contents: &str) -> (f64, f64) {
    let mut rss_kb: Option<u64> = None;
    let mut hwm_kb: Option<u64> = None;
    for line in contents.lines() {
        if let Some(rest) = line.strip_prefix("VmRSS:") {
            rss_kb = parse_proc_status_kb(rest);
        } else if let Some(rest) = line.strip_prefix("VmHWM:") {
            hwm_kb = parse_proc_status_kb(rest);
        }
    }
    (
        rss_kb.unwrap_or(0) as f64 / 1024.0,
        hwm_kb.unwrap_or(0) as f64 / 1024.0,
    )
}

#[cfg(target_os = "linux")]
mod os_metrics {
    use std::ffi::{c_int, c_long};

    // Linux `<linux/time.h>`: `#define CLOCK_THREAD_CPUTIME_ID 3`.
    const CLOCK_THREAD_CPUTIME_ID: c_int = 3;

    #[repr(C)]
    struct Timespec {
        tv_sec: c_long,
        tv_nsec: c_long,
    }

    extern "C" {
        fn clock_gettime(clk_id: c_int, tp: *mut Timespec) -> c_int;
    }

    pub fn thread_cycles() -> u64 {
        let mut ts = Timespec {
            tv_sec: 0,
            tv_nsec: 0,
        };
        // SAFETY: `ts` is a valid, stack-allocated out pointer for `clock_gettime`.
        let rc = unsafe { clock_gettime(CLOCK_THREAD_CPUTIME_ID, &mut ts) };
        if rc != 0 || ts.tv_sec < 0 || ts.tv_nsec < 0 {
            return 0;
        }
        (ts.tv_sec as u64)
            .saturating_mul(1_000_000_000)
            .saturating_add(ts.tv_nsec as u64)
    }

    pub fn working_set_mb() -> (f64, f64) {
        match std::fs::read_to_string("/proc/self/status") {
            Ok(contents) => super::parse_proc_status_rss_mb(&contents),
            Err(_) => (0.0, 0.0),
        }
    }
}

#[cfg(all(not(windows), not(target_os = "linux")))]
mod os_metrics {
    pub fn thread_cycles() -> u64 {
        0
    }
    pub fn working_set_mb() -> (f64, f64) {
        (0.0, 0.0)
    }
}

fn percentile_us(sorted_ns: &[u64], pct: f64) -> f64 {
    if sorted_ns.is_empty() {
        return 0.0;
    }
    let idx = ((sorted_ns.len() - 1) as f64 * pct).round() as usize;
    sorted_ns[idx.min(sorted_ns.len() - 1)] as f64 / 1000.0
}

// ============================================================================
// Arm 1: SlotEpochV4 (Main Ring + Spill Ring + Cycle/Liveness Tracking)
// ============================================================================

struct SlotEntry {
    seq: AtomicU64,
    epoch: AtomicU64,
    frame: Mutex<Option<Frame>>,
}

impl SlotEntry {
    fn new() -> Self {
        Self {
            seq: AtomicU64::new(0),
            epoch: AtomicU64::new(0),
            frame: Mutex::new(None),
        }
    }
}

struct ConsumerLiveness {
    cursor: AtomicU64,
    cycles: AtomicU64,
    last_checked_cursor: AtomicU64,
    demoted_straggler: AtomicBool,
}

impl ConsumerLiveness {
    fn new() -> Self {
        Self {
            cursor: AtomicU64::new(0),
            cycles: AtomicU64::new(0),
            last_checked_cursor: AtomicU64::new(0),
            demoted_straggler: AtomicBool::new(false),
        }
    }
}

struct SlotEpochBus {
    main_ring: Vec<SlotEntry>,
    spill_ring: Mutex<Vec<Option<Frame>>>,
    spill_head: AtomicU64,
    write_seq: AtomicU64,
    epoch: AtomicU64,
    liveness: Vec<ConsumerLiveness>,
    evictions: AtomicU64,
}

impl SlotEpochBus {
    fn new(k: usize) -> Self {
        let mut main_ring = Vec::with_capacity(SLOT_MAIN_CAP);
        for _ in 0..SLOT_MAIN_CAP {
            main_ring.push(SlotEntry::new());
        }
        let spill_ring = Mutex::new(vec![None; SLOT_SPILL_CAP]);
        let mut liveness = Vec::with_capacity(k);
        for _ in 0..k {
            liveness.push(ConsumerLiveness::new());
        }
        Self {
            main_ring,
            spill_ring,
            spill_head: AtomicU64::new(0),
            write_seq: AtomicU64::new(0),
            epoch: AtomicU64::new(1),
            liveness,
            evictions: AtomicU64::new(0),
        }
    }

    fn estimated_mem_mb(&self, payload_bytes: usize) -> f64 {
        let slot_bytes = std::mem::size_of::<SlotEntry>() + payload_bytes + 64;
        let total = (SLOT_MAIN_CAP + SLOT_SPILL_CAP) * slot_bytes
            + self.liveness.len() * std::mem::size_of::<ConsumerLiveness>();
        total as f64 / (1024.0 * 1024.0)
    }

    fn publish(&self, mut frame: Frame, inject_drop: bool) {
        let next_seq = self.write_seq.fetch_add(1, Ordering::AcqRel) + 1;
        if inject_drop && next_seq == 128 {
            // Simulate a silent drop canary in the transport datapath.
            return;
        }
        frame.seal_seq(next_seq);

        // Periodic liveness + thread-cycle check across all K consumers in the producer path.
        if next_seq.is_multiple_of(LIVENESS_POLL_INTERVAL) {
            let mut min_active = next_seq;
            for c in &self.liveness {
                let cur = c.cursor.load(Ordering::Acquire);
                let prev = c.last_checked_cursor.swap(cur, Ordering::Relaxed);
                let cyc = c.cycles.load(Ordering::Relaxed);
                if next_seq.saturating_sub(cur) > (SLOT_MAIN_CAP as u64 / 2)
                    && cur == prev
                    && cyc == 0
                {
                    c.demoted_straggler.store(true, Ordering::Release);
                }
                if !c.demoted_straggler.load(Ordering::Acquire) && cur < min_active {
                    min_active = cur;
                }
            }
            if next_seq.saturating_sub(min_active) >= SLOT_MAIN_CAP as u64 {
                // Evict unread slots into spill ring and advance epoch.
                self.epoch.fetch_add(1, Ordering::AcqRel);
                self.evictions.fetch_add(1, Ordering::Relaxed);
            }
        }

        // Backpressure check against non-demoted slow consumers (bounded wait up to 2ms).
        let wait_start = Instant::now();
        loop {
            let mut min_cursor = next_seq;
            for c in &self.liveness {
                if !c.demoted_straggler.load(Ordering::Acquire) {
                    let cur = c.cursor.load(Ordering::Acquire);
                    if cur < min_cursor {
                        min_cursor = cur;
                    }
                }
            }
            if next_seq.saturating_sub(min_cursor) < SLOT_MAIN_CAP as u64 {
                break;
            }
            if wait_start.elapsed() >= Duration::from_millis(2) {
                for c in &self.liveness {
                    if next_seq.saturating_sub(c.cursor.load(Ordering::Acquire))
                        >= SLOT_MAIN_CAP as u64
                    {
                        c.demoted_straggler.store(true, Ordering::Release);
                        self.evictions.fetch_add(1, Ordering::Relaxed);
                    }
                }
                break;
            }
            hint::spin_loop();
        }

        let idx = ((next_seq - 1) as usize) & (SLOT_MAIN_CAP - 1);
        let slot = &self.main_ring[idx];
        // Spill previous slot contents before overwriting so demoted consumers can resync.
        {
            let mut guard = slot.frame.lock().unwrap_or_else(|e| e.into_inner());
            if next_seq > SLOT_MAIN_CAP as u64 {
                if let Some(old_frame) = guard.take() {
                    let s_idx = self.spill_head.fetch_add(1, Ordering::Relaxed) as usize
                        & (SLOT_SPILL_CAP - 1);
                    if let Ok(mut spill) = self.spill_ring.lock() {
                        spill[s_idx] = Some(old_frame);
                    }
                }
            }
            *guard = Some(frame);
        }
        slot.epoch
            .store(self.epoch.load(Ordering::Acquire), Ordering::Release);
        slot.seq.store(next_seq, Ordering::Release);
    }

    fn poll(&self, cid: usize, expected_seq: &mut u64) -> Option<Frame> {
        let live = &self.liveness[cid];
        live.cycles
            .store(os_metrics::thread_cycles(), Ordering::Relaxed);

        let head = self.write_seq.load(Ordering::Acquire);
        if *expected_seq > head {
            return None;
        }
        if head.saturating_sub(*expected_seq) >= SLOT_MAIN_CAP as u64 {
            let new_seq = head.saturating_sub(SLOT_MAIN_CAP as u64 / 4).max(1);
            *expected_seq = new_seq;
            live.demoted_straggler.store(false, Ordering::Release);
        }

        let idx = ((*expected_seq - 1) as usize) & (SLOT_MAIN_CAP - 1);
        let slot = &self.main_ring[idx];
        let seen_seq = slot.seq.load(Ordering::Acquire);
        if seen_seq < *expected_seq {
            return None;
        }
        let cloned = {
            let guard = slot.frame.lock().unwrap_or_else(|e| e.into_inner());
            guard.as_ref().cloned()
        };
        if let Some(frame) = cloned {
            if frame.seq >= *expected_seq {
                live.cursor.store(frame.seq, Ordering::Release);
                *expected_seq = frame.seq + 1;
                return Some(frame);
            }
        }
        None
    }
}

// ============================================================================
// Arm 2: Simple Per-Consumer Bounded SPSC Ring (Coalescing / Lossless)
// ============================================================================

struct SpscChannel {
    slots: Vec<Mutex<Option<Frame>>>,
    mask: usize,
    head: AtomicUsize,
    tail: AtomicUsize,
    resync_missed: AtomicU64,
}

impl SpscChannel {
    fn new(cap: usize) -> Self {
        assert!(cap.is_power_of_two());
        let mut slots = Vec::with_capacity(cap);
        for _ in 0..cap {
            slots.push(Mutex::new(None));
        }
        Self {
            slots,
            mask: cap - 1,
            head: AtomicUsize::new(0),
            tail: AtomicUsize::new(0),
            resync_missed: AtomicU64::new(0),
        }
    }

    fn push_coalescing(&self, frame: Frame) {
        let head = self.head.load(Ordering::Relaxed);
        let tail = self.tail.load(Ordering::Acquire);
        if head.wrapping_sub(tail) > self.mask {
            let _ = self.tail.compare_exchange(
                tail,
                tail.wrapping_add(1),
                Ordering::AcqRel,
                Ordering::Acquire,
            );
            self.resync_missed.fetch_add(1, Ordering::Relaxed);
        }
        let idx = head & self.mask;
        *self.slots[idx].lock().unwrap_or_else(|e| e.into_inner()) = Some(frame);
        self.head.store(head.wrapping_add(1), Ordering::Release);
    }

    fn push_lossless(&self, frame: Frame) {
        let start = Instant::now();
        loop {
            let head = self.head.load(Ordering::Relaxed);
            let tail = self.tail.load(Ordering::Acquire);
            if head.wrapping_sub(tail) <= self.mask {
                let idx = head & self.mask;
                *self.slots[idx].lock().unwrap_or_else(|e| e.into_inner()) = Some(frame);
                self.head.store(head.wrapping_add(1), Ordering::Release);
                return;
            }
            if start.elapsed() >= Duration::from_millis(500) {
                let _ = self.tail.compare_exchange(
                    tail,
                    tail.wrapping_add(1),
                    Ordering::AcqRel,
                    Ordering::Acquire,
                );
                self.resync_missed.fetch_add(1, Ordering::Relaxed);
                continue;
            }
            hint::spin_loop();
        }
    }

    fn pop(&self) -> Option<Frame> {
        loop {
            let tail = self.tail.load(Ordering::Acquire);
            let head = self.head.load(Ordering::Acquire);
            if tail == head {
                return None;
            }
            let idx = tail & self.mask;
            let item = self.slots[idx]
                .lock()
                .unwrap_or_else(|e| e.into_inner())
                .take();
            if self
                .tail
                .compare_exchange(
                    tail,
                    tail.wrapping_add(1),
                    Ordering::AcqRel,
                    Ordering::Acquire,
                )
                .is_ok()
            {
                return item;
            }
        }
    }
}

struct PerConsumerSpscBus {
    channels: Vec<SpscChannel>,
    producers: usize,
    k: usize,
    coalescing: bool,
    seq_per_producer: Vec<AtomicU64>,
}

impl PerConsumerSpscBus {
    fn new(producers: usize, k: usize, coalescing: bool) -> Self {
        let cap = if coalescing {
            SPSC_COALESCE_CAP
        } else {
            SPSC_LOSSLESS_CAP
        };
        let channels = (0..producers * k).map(|_| SpscChannel::new(cap)).collect();
        let seq_per_producer = (0..producers).map(|_| AtomicU64::new(0)).collect();
        Self {
            channels,
            producers,
            k,
            coalescing,
            seq_per_producer,
        }
    }

    fn estimated_mem_mb(&self, _payload_bytes: usize) -> f64 {
        let cap = if self.coalescing {
            SPSC_COALESCE_CAP
        } else {
            SPSC_LOSSLESS_CAP
        };
        // Frames share Arc<[u8]> payload across consumers; channel holds slot wrappers + pointers.
        let slot_bytes = std::mem::size_of::<Mutex<Option<Frame>>>();
        (self.channels.len() * cap * slot_bytes) as f64 / (1024.0 * 1024.0)
    }

    fn publish(&self, pid: usize, mut frame: Frame, inject_drop: bool) {
        let s = self.seq_per_producer[pid].fetch_add(1, Ordering::Relaxed) + 1;
        if inject_drop && s == 128 {
            return;
        }
        frame.seal_seq(s);
        let base = pid * self.k;
        for cid in 0..self.k {
            let ch = &self.channels[base + cid];
            if self.coalescing {
                ch.push_coalescing(frame.clone());
            } else {
                ch.push_lossless(frame.clone());
            }
        }
    }

    fn poll(&self, cid: usize, rr: &mut usize) -> Option<Frame> {
        for off in 0..self.producers {
            let pid = (*rr + off) % self.producers;
            if let Some(f) = self.channels[pid * self.k + cid].pop() {
                *rr = (pid + 1) % self.producers;
                return Some(f);
            }
        }
        None
    }
}

// ============================================================================
// Arm 3: Shared Immutable Arc<Frame> Snapshot Broadcast
// ============================================================================

struct ArcSnapshotBus {
    seq: AtomicU64,
    latest: Mutex<Option<Arc<Frame>>>,
}

impl ArcSnapshotBus {
    fn new() -> Self {
        Self {
            seq: AtomicU64::new(0),
            latest: Mutex::new(None),
        }
    }

    fn estimated_mem_mb(&self, payload_bytes: usize) -> f64 {
        (std::mem::size_of::<Frame>() + payload_bytes + 64) as f64 / (1024.0 * 1024.0)
    }

    fn publish(&self, mut frame: Frame, inject_drop: bool) {
        let mut guard = self.latest.lock().unwrap_or_else(|e| e.into_inner());
        let s = self.seq.fetch_add(1, Ordering::AcqRel) + 1;
        if inject_drop && s == 128 {
            return;
        }
        frame.seal_seq(s);
        *guard = Some(Arc::new(frame));
    }

    fn poll(&self, last_seq: &mut u64) -> Option<Arc<Frame>> {
        let cur = self.seq.load(Ordering::Acquire);
        if cur <= *last_seq {
            return None;
        }
        let guard = self.latest.lock().unwrap_or_else(|e| e.into_inner());
        let arc = guard.as_ref().cloned();
        drop(guard);
        if let Some(ref frame) = arc {
            *last_seq = frame.seq;
        }
        arc
    }
}

// ============================================================================
// Benchmark Harness
// ============================================================================

#[derive(Clone, Copy)]
enum ArmKind {
    SlotEpoch,
    SpscCoalescing,
    SpscLossless,
    ArcSnapshot,
}

impl ArmKind {
    fn name(self) -> &'static str {
        match self {
            ArmKind::SlotEpoch => "SlotEpochV4",
            ArmKind::SpscCoalescing => "PerConsumer_SPSC_Coalesce",
            ArmKind::SpscLossless => "PerConsumer_SPSC_Lossless",
            ArmKind::ArcSnapshot => "Arc_Immutable_Snapshot",
        }
    }
}

#[derive(Clone, Copy)]
struct BenchConfig<'a> {
    arm: ArmKind,
    scenario: &'a str,
    k: usize,
    payload_bytes: usize,
    msgs_per_producer: u64,
    producers: usize,
    has_straggler: bool,
    inject_drop: bool,
    inject_corrupt: bool,
}

fn run_case(cfg: BenchConfig<'_>) -> BenchResult {
    let BenchConfig {
        arm,
        scenario,
        k,
        payload_bytes,
        msgs_per_producer,
        producers,
        has_straggler,
        inject_drop,
        inject_corrupt,
    } = cfg;
    let roles: Vec<ConsumerRole> = (0..k)
        .map(|i| {
            if has_straggler && k >= 4 && i == k - 1 {
                ConsumerRole::SlowStraggler
            } else if has_straggler && k >= 4 && i == 1 {
                ConsumerRole::PreemptedFast
            } else {
                ConsumerRole::Fast
            }
        })
        .collect();

    let total_sent = msgs_per_producer * producers as u64;
    let done = Arc::new(AtomicBool::new(false));
    let start_instant = Instant::now();
    let barrier = Arc::new(Barrier::new(producers + k));

    let slot_bus = Arc::new(SlotEpochBus::new(k));
    let spsc_coal_bus = Arc::new(PerConsumerSpscBus::new(producers, k, true));
    let spsc_loss_bus = Arc::new(PerConsumerSpscBus::new(producers, k, false));
    let arc_bus = Arc::new(ArcSnapshotBus::new());

    let mut prod_handles = Vec::with_capacity(producers);
    for pid in 0..producers {
        let barrier = Arc::clone(&barrier);
        let slot_bus = Arc::clone(&slot_bus);
        let spsc_coal_bus = Arc::clone(&spsc_coal_bus);
        let spsc_loss_bus = Arc::clone(&spsc_loss_bus);
        let arc_bus = Arc::clone(&arc_bus);
        prod_handles.push(thread::spawn(move || {
            barrier.wait();
            for m in 0..msgs_per_producer {
                let sent_ns = start_instant.elapsed().as_nanos() as u64;
                let corrupt_now = inject_corrupt && pid == 0 && m == 64;
                let frame = Frame::new(pid as u32, sent_ns, payload_bytes, corrupt_now);
                match arm {
                    ArmKind::SlotEpoch => slot_bus.publish(frame, inject_drop),
                    ArmKind::SpscCoalescing => spsc_coal_bus.publish(pid, frame, inject_drop),
                    ArmKind::SpscLossless => spsc_loss_bus.publish(pid, frame, inject_drop),
                    ArmKind::ArcSnapshot => arc_bus.publish(frame, inject_drop),
                }
            }
        }));
    }

    let mut cons_handles = Vec::with_capacity(k);
    for (cid, &role) in roles.iter().enumerate() {
        let barrier = Arc::clone(&barrier);
        let done = Arc::clone(&done);
        let slot_bus = Arc::clone(&slot_bus);
        let spsc_coal_bus = Arc::clone(&spsc_coal_bus);
        let spsc_loss_bus = Arc::clone(&spsc_loss_bus);
        let arc_bus = Arc::clone(&arc_bus);
        cons_handles.push(thread::spawn(move || {
            let mut stats = ConsumerStats {
                latencies_ns: Vec::with_capacity(msgs_per_producer as usize),
                ..Default::default()
            };
            let mut expected_seq = 1u64;
            let mut last_seq = 0u64;
            let mut rr = 0usize;
            let mut last_per_prod = vec![0u64; producers];
            let mut last_global = 0u64;
            barrier.wait();

            loop {
                let maybe_frame: Option<Frame> = match arm {
                    ArmKind::SlotEpoch => slot_bus.poll(cid, &mut expected_seq),
                    ArmKind::SpscCoalescing => spsc_coal_bus.poll(cid, &mut rr),
                    ArmKind::SpscLossless => spsc_loss_bus.poll(cid, &mut rr),
                    ArmKind::ArcSnapshot => arc_bus.poll(&mut last_seq).map(|a| (*a).clone()),
                };

                if let Some(frame) = maybe_frame {
                    let recv_ns = start_instant.elapsed().as_nanos() as u64;
                    if !frame.verify() {
                        stats.checksum_errors += 1;
                    }
                    match arm {
                        ArmKind::SpscLossless => {
                            let pid = (frame.producer_id as usize).min(producers - 1);
                            if frame.seq != last_per_prod[pid] + 1 {
                                stats.order_errors += 1;
                            }
                            last_per_prod[pid] = frame.seq;
                        }
                        ArmKind::SpscCoalescing => {
                            let pid = (frame.producer_id as usize).min(producers - 1);
                            if frame.seq <= last_per_prod[pid] {
                                stats.order_errors += 1;
                            }
                            last_per_prod[pid] = frame.seq;
                        }
                        ArmKind::SlotEpoch | ArmKind::ArcSnapshot => {
                            if frame.seq <= last_global {
                                stats.order_errors += 1;
                            }
                            last_global = frame.seq;
                        }
                    }
                    if matches!(role, ConsumerRole::Fast) {
                        stats
                            .latencies_ns
                            .push(recv_ns.saturating_sub(frame.sent_ns));
                    }
                    stats.delivered += 1;
                    match role {
                        ConsumerRole::Fast => {}
                        ConsumerRole::PreemptedFast => {
                            if stats.delivered.is_multiple_of(512) {
                                thread::sleep(Duration::from_millis(1));
                            }
                        }
                        ConsumerRole::SlowStraggler => {
                            if stats.delivered.is_multiple_of(64) {
                                thread::sleep(Duration::from_millis(2));
                            }
                        }
                    }
                } else if done.load(Ordering::Acquire) {
                    let extra = match arm {
                        ArmKind::SlotEpoch => slot_bus.poll(cid, &mut expected_seq),
                        ArmKind::SpscCoalescing => spsc_coal_bus.poll(cid, &mut rr),
                        ArmKind::SpscLossless => spsc_loss_bus.poll(cid, &mut rr),
                        ArmKind::ArcSnapshot => arc_bus.poll(&mut last_seq).map(|a| (*a).clone()),
                    };
                    if extra.is_none() {
                        break;
                    }
                    if let Some(frame) = extra {
                        if !frame.verify() {
                            stats.checksum_errors += 1;
                        }
                        stats.delivered += 1;
                    }
                } else {
                    hint::spin_loop();
                }
            }
            stats
        }));
    }

    let t0 = Instant::now();
    for h in prod_handles {
        h.join().unwrap();
    }
    let publish_elapsed = t0.elapsed();
    done.store(true, Ordering::Release);

    let mut all_lat_ns = Vec::new();
    let mut total_delivered = 0u64;
    let mut checksum_errors = 0u64;
    let mut order_errors = 0u64;
    for h in cons_handles {
        let mut s = h.join().unwrap();
        total_delivered += s.delivered;
        checksum_errors += s.checksum_errors;
        order_errors += s.order_errors;
        all_lat_ns.append(&mut s.latencies_ns);
    }

    all_lat_ns.sort_unstable();
    let elapsed_s = publish_elapsed.as_secs_f64().max(1e-9);
    let expected_total = total_sent * k as u64;
    let coalesced_or_evicted = match arm {
        ArmKind::SlotEpoch => {
            expected_total.saturating_sub(total_delivered)
                + slot_bus.evictions.load(Ordering::Relaxed)
        }
        ArmKind::SpscCoalescing => spsc_coal_bus
            .channels
            .iter()
            .map(|c| c.resync_missed.load(Ordering::Relaxed))
            .sum(),
        ArmKind::SpscLossless => spsc_loss_bus
            .channels
            .iter()
            .map(|c| c.resync_missed.load(Ordering::Relaxed))
            .sum(),
        ArmKind::ArcSnapshot => expected_total.saturating_sub(total_delivered),
    };
    let ring_mem_mb = match arm {
        ArmKind::SlotEpoch => slot_bus.estimated_mem_mb(payload_bytes),
        ArmKind::SpscCoalescing => spsc_coal_bus.estimated_mem_mb(payload_bytes),
        ArmKind::SpscLossless => spsc_loss_bus.estimated_mem_mb(payload_bytes),
        ArmKind::ArcSnapshot => arc_bus.estimated_mem_mb(payload_bytes),
    };

    let (ws_mb, peak_rss_mb) = os_metrics::working_set_mb();

    BenchResult {
        arm: arm.name(),
        scenario: scenario.to_string(),
        k,
        payload_bytes,
        total_sent,
        total_delivered,
        coalesced_or_evicted,
        checksum_errors,
        order_errors,
        elapsed_ms: elapsed_s * 1000.0,
        throughput_mmsgs: (total_sent as f64 / elapsed_s) / 1_000_000.0,
        throughput_mb_s: ((total_sent * payload_bytes as u64) as f64 / elapsed_s)
            / (1024.0 * 1024.0),
        p50_us: percentile_us(&all_lat_ns, 0.50),
        p95_us: percentile_us(&all_lat_ns, 0.95),
        p99_us: percentile_us(&all_lat_ns, 0.99),
        ring_mem_mb,
        ws_mb,
        peak_rss_mb,
    }
}

fn run_negative_controls() -> Result<(), String> {
    let drop_res = run_case(BenchConfig {
        arm: ArmKind::SpscLossless,
        scenario: "neg_drop",
        k: 1,
        payload_bytes: 64,
        msgs_per_producer: 512,
        producers: 1,
        has_straggler: false,
        inject_drop: true,
        inject_corrupt: false,
    });
    if drop_res.order_errors == 0 && drop_res.total_delivered == 512 {
        return Err("negative control --inject-real-drop failed to detect dropped frame".into());
    }
    let corrupt_res = run_case(BenchConfig {
        arm: ArmKind::SpscCoalescing,
        scenario: "neg_corrupt",
        k: 1,
        payload_bytes: 64,
        msgs_per_producer: 512,
        producers: 1,
        has_straggler: false,
        inject_drop: false,
        inject_corrupt: true,
    });
    if corrupt_res.checksum_errors == 0 {
        return Err(
            "negative control --inject-real-corrupt failed to detect corrupted payload".into(),
        );
    }
    Ok(())
}

fn print_row(r: &BenchResult) {
    println!(
        "{:<26} | {:<16} | K={:<2} | {:>4}B | {:>7.2}ms | {:>7.4} Mmsg/s | {:>7.1} MB/s | p50={:>8.2}us | p95={:>8.2}us | p99={:>8.2}us | deliv={:<7} | coal/ev={:<7} | ring={:>5.2}MB | ws={:>5.2}MB | rss={:>5.2}MB | err={}/{}",
        r.arm,
        r.scenario,
        r.k,
        r.payload_bytes,
        r.elapsed_ms,
        r.throughput_mmsgs,
        r.throughput_mb_s,
        r.p50_us,
        r.p95_us,
        r.p99_us,
        r.total_delivered,
        r.coalesced_or_evicted,
        r.ring_mem_mb,
        r.ws_mb,
        r.peak_rss_mb,
        r.checksum_errors,
        r.order_errors
    );
}

fn main() {
    let args: Vec<String> = std::env::args().collect();
    if args.iter().any(|a| a == "--inject-real-drop") {
        let res = run_case(BenchConfig {
            arm: ArmKind::SpscLossless,
            scenario: "inject_drop",
            k: 1,
            payload_bytes: 64,
            msgs_per_producer: 512,
            producers: 1,
            has_straggler: false,
            inject_drop: true,
            inject_corrupt: false,
        });
        eprintln!(
            "inject-real-drop: delivered={}/{} order_errors={}",
            res.total_delivered, res.total_sent, res.order_errors
        );
        process::exit(
            if res.order_errors > 0 || res.total_delivered < res.total_sent {
                1
            } else {
                0
            },
        );
    }
    if args.iter().any(|a| a == "--inject-real-corrupt") {
        let res = run_case(BenchConfig {
            arm: ArmKind::SpscCoalescing,
            scenario: "inject_corrupt",
            k: 1,
            payload_bytes: 64,
            msgs_per_producer: 512,
            producers: 1,
            has_straggler: false,
            inject_drop: false,
            inject_corrupt: true,
        });
        eprintln!(
            "inject-real-corrupt: checksum_errors={}",
            res.checksum_errors
        );
        process::exit(if res.checksum_errors > 0 { 1 } else { 0 });
    }

    if let Err(err) = run_negative_controls() {
        eprintln!("SELF-TEST ERROR: {err}");
        process::exit(1);
    }
    if args.iter().any(|a| a == "--self-test") {
        println!("transport_bench self-test PASS (drop & corrupt negative controls caught)");
        return;
    }

    let arms = [
        ArmKind::SlotEpoch,
        ArmKind::SpscCoalescing,
        ArmKind::SpscLossless,
        ArmKind::ArcSnapshot,
    ];

    let matrix: &[(&str, usize, usize, u64, usize, bool)] = &[
        ("AllFast_64B", 1, 64, 20_000, 2, false),
        ("AllFast_64B", 4, 64, 20_000, 2, false),
        ("AllFast_64B", 16, 64, 15_000, 2, false),
        ("AllFast_512B", 4, 512, 15_000, 2, false),
        ("AllFast_4KB", 4, 4096, 8_000, 2, false),
        ("AllFast_8KB", 16, 8192, 4_000, 2, false),
        ("SlowStraggler", 4, 512, 8_000, 2, true),
        ("SlowStraggler", 16, 4096, 4_000, 2, true),
    ];

    println!("=== Broadsword Phase 4B-2 Transport Reconciliation Benchmark ===");
    for &(scenario, k, payload, msgs, producers, straggler) in matrix {
        for &arm in &arms {
            let r = run_case(BenchConfig {
                arm,
                scenario,
                k,
                payload_bytes: payload,
                msgs_per_producer: msgs,
                producers,
                has_straggler: straggler,
                inject_drop: false,
                inject_corrupt: false,
            });
            assert_eq!(
                r.checksum_errors, 0,
                "checksum error in {} {}",
                r.arm, r.scenario
            );
            assert_eq!(r.order_errors, 0, "order error in {} {}", r.arm, r.scenario);
            print_row(&r);
        }
        println!("{}", "-".repeat(160));
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn parse_proc_status_normal() {
        let sample = "\
Name:\ttransport_bench\n\
State:\tR (running)\n\
VmPeak:\t   51200 kB\n\
VmSize:\t   40960 kB\n\
VmHWM:\t   10240 kB\n\
VmRSS:\t    4096 kB\n\
RssAnon:\t    3072 kB\n";
        let (ws_mb, peak_mb) = parse_proc_status_rss_mb(sample);
        assert!((ws_mb - 4.0).abs() < 1e-9, "ws_mb={ws_mb}");
        assert!((peak_mb - 10.0).abs() < 1e-9, "peak_mb={peak_mb}");
    }

    #[test]
    fn parse_proc_status_edge_cases() {
        // Empty input yields zeros.
        assert_eq!(parse_proc_status_rss_mb(""), (0.0, 0.0));

        // Missing VmHWM still parses VmRSS cleanly.
        let (ws_mb, peak_mb) = parse_proc_status_rss_mb("VmRSS:   2048 kB\n");
        assert!((ws_mb - 2.0).abs() < 1e-9, "ws_mb={ws_mb}");
        assert_eq!(peak_mb, 0.0);

        // Missing VmRSS still parses VmHWM cleanly (including CRLF).
        let (ws_mb, peak_mb) = parse_proc_status_rss_mb("VmHWM:\t3072 kB\r\n");
        assert_eq!(ws_mb, 0.0);
        assert!((peak_mb - 3.0).abs() < 1e-9, "peak_mb={peak_mb}");

        // Malformed numbers, negative values, unexpected units, and similar-prefix keys do not panic.
        let malformed = "\
VmRSSExtra:\t9999 kB\n\
VmHWMExtra:\t8888 kB\n\
VmRSS:\tnot_a_number kB\n\
VmHWM:\t-512 kB\n";
        assert_eq!(parse_proc_status_rss_mb(malformed), (0.0, 0.0));

        let bad_unit = "VmRSS:\t1024 MB\nVmHWM:\t2048 GB\n";
        assert_eq!(parse_proc_status_rss_mb(bad_unit), (0.0, 0.0));

        // Zero values and unitless numeric values parse without error.
        let (ws_mb, peak_mb) = parse_proc_status_rss_mb("VmRSS:\t0 kB\nVmHWM:\t512\n");
        assert_eq!(ws_mb, 0.0);
        assert!((peak_mb - 0.5).abs() < 1e-9, "peak_mb={peak_mb}");
    }

    #[cfg(target_os = "linux")]
    #[test]
    fn linux_live_os_metrics_are_nonzero() {
        let (ws_mb, peak_mb) = os_metrics::working_set_mb();
        assert!(
            ws_mb.is_finite() && ws_mb > 0.0,
            "expected positive live VmRSS MiB, got {ws_mb}"
        );
        assert!(
            peak_mb.is_finite() && peak_mb > 0.0,
            "expected positive live VmHWM MiB, got {peak_mb}"
        );

        let before = os_metrics::thread_cycles();
        let mut acc: u64 = 0x9E37_79B9_7F4A_7C15;
        for i in 0..1_000_000u64 {
            acc = hint::black_box(acc.wrapping_mul(0x0100_0000_01b3) ^ i);
        }
        let _ = hint::black_box(acc);
        let after = os_metrics::thread_cycles();
        assert!(
            after > 0,
            "expected positive CLOCK_THREAD_CPUTIME_ID ns, got {after}"
        );
        assert!(
            after > before,
            "expected thread CPU time to advance after CPU work: before={before}, after={after}"
        );
    }
}
