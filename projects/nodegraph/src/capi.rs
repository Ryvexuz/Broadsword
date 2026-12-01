//! C ABI over integer handles. A panic inside a node becomes an error code.
//! Handles are indexes plus a generation, so a freed handle fails by name
//! instead of touching freed memory.

use std::cell::RefCell;
use std::panic::{catch_unwind, AssertUnwindSafe};
use std::sync::Mutex;

use crate::eval::Evaluator;
use crate::graph::Graph;
use crate::kind::KindRegistry;
use crate::kinds::register_builtin;
use crate::value::Value;

pub const ABI_VERSION: u32 = 1;

struct Slot {
    gen: u32,
    graph: Graph,
    eval: Evaluator,
    reg: KindRegistry,
}

struct Table {
    slots: Vec<Option<Slot>>,
    gens: Vec<u32>,
}

static TABLE: Mutex<Table> = Mutex::new(Table {
    slots: Vec::new(),
    gens: Vec::new(),
});

thread_local! {
    static LAST: RefCell<String> = const { RefCell::new(String::new()) };
}

fn set_err(msg: &str) {
    LAST.with(|e| *e.borrow_mut() = msg.to_string());
}

fn clear_err() {
    LAST.with(|e| e.borrow_mut().clear());
}

fn pack(index: u32, gen: u32) -> u64 {
    ((index as u64) << 32) | gen as u64
}

fn unpack(handle: u64) -> Option<(usize, u32)> {
    if handle == 0 {
        return None;
    }
    let index = (handle >> 32) as usize;
    let gen = handle as u32;
    Some((index, gen))
}

#[no_mangle]
pub extern "C" fn ng_abi_version() -> u32 {
    ABI_VERSION
}

#[no_mangle]
pub extern "C" fn ng_graph_new() -> u64 {
    match catch_unwind(AssertUnwindSafe(|| {
        clear_err();
        let mut reg = KindRegistry::new();
        register_builtin(&mut reg);
        let mut table = TABLE.lock().unwrap_or_else(|p| p.into_inner());
        let index = table.slots.iter().position(|s| s.is_none());
        let (index, gen) = match index {
            Some(i) => (i, table.gens[i]),
            None => {
                table.slots.push(None);
                table.gens.push(1);
                (table.slots.len() - 1, 1)
            }
        };
        table.slots[index] = Some(Slot {
            gen,
            graph: Graph::new("graph"),
            eval: Evaluator::new(),
            reg,
        });
        pack(index as u32, gen)
    })) {
        Ok(h) => h,
        Err(_) => {
            set_err("panic");
            0
        }
    }
}

#[no_mangle]
pub extern "C" fn ng_graph_free(handle: u64) -> i32 {
    guard(handle, |table, index| {
        table.slots[index] = None;
        table.gens[index] = table.gens[index].wrapping_add(1);
        0
    })
}

#[no_mangle]
pub extern "C" fn ng_add_node(
    handle: u64,
    name: *const u8,
    name_len: usize,
    x: f32,
    y: f32,
) -> i32 {
    let type_name = match cstr(name, name_len) {
        Ok(s) => s,
        Err(code) => return code,
    };
    guard(handle, |table, index| {
        let slot = table.slots[index].as_mut().unwrap();
        match slot.graph.add_node(&slot.reg, &type_name, x, y) {
            Ok(id) => id as i32,
            Err(err) => {
                set_err(&err.to_string());
                -2
            }
        }
    })
}

#[no_mangle]
pub extern "C" fn ng_set_param_f64(handle: u64, node: u32, value: f64) -> i32 {
    if !value.is_finite() {
        set_err("non-finite");
        return -3;
    }
    guard(handle, |table, index| {
        let slot = table.slots[index].as_mut().unwrap();
        match slot
            .graph
            .set_param(&slot.reg, node, "value", Value::F64(value))
        {
            Ok(_) => 0,
            Err(err) => {
                set_err(&err.to_string());
                -2
            }
        }
    })
}

#[no_mangle]
pub extern "C" fn ng_connect(handle: u64, from: u32, to: u32) -> i32 {
    guard(handle, |table, index| {
        let slot = table.slots[index].as_mut().unwrap();
        match slot.graph.connect(&slot.reg, from, "out", to, "a") {
            Ok(()) => 0,
            Err(err) => {
                set_err(&err.to_string());
                -2
            }
        }
    })
}

#[no_mangle]
pub extern "C" fn ng_eval_f64(handle: u64, node: u32, out: *mut f64) -> i32 {
    if out.is_null() {
        set_err("null");
        return -1;
    }
    guard(handle, |table, index| {
        let slot = table.slots[index].as_mut().unwrap();
        match slot.eval.evaluate(&mut slot.graph, &slot.reg, node, "out") {
            Ok(Value::F64(v)) => {
                // The caller passed a writable f64. It is not dangling for
                // this call: the test keeps the stack slot alive.
                unsafe { *out = v };
                0
            }
            Ok(_) => {
                set_err("type");
                -2
            }
            Err(err) => {
                set_err(&err.to_string());
                -2
            }
        }
    })
}

#[no_mangle]
pub extern "C" fn ng_last_error(buf: *mut u8, len: usize) -> i32 {
    let text = LAST.with(|e| e.borrow().clone());
    if buf.is_null() {
        return text.len() as i32;
    }
    if len < text.len() {
        set_err("short buffer");
        return -1;
    }
    // `buf` points at `len` bytes the caller owns for this call.
    unsafe {
        std::ptr::copy_nonoverlapping(text.as_ptr(), buf, text.len());
    }
    text.len() as i32
}

fn cstr(ptr: *const u8, len: usize) -> Result<String, i32> {
    if ptr.is_null() {
        set_err("null");
        return Err(-1);
    }
    // The caller guarantees `ptr` addresses `len` bytes for this call.
    let bytes = unsafe { std::slice::from_raw_parts(ptr, len) };
    match std::str::from_utf8(bytes) {
        Ok(s) => Ok(s.to_string()),
        Err(_) => {
            set_err("utf-8");
            Err(-3)
        }
    }
}

fn guard(handle: u64, body: impl FnOnce(&mut Table, usize) -> i32) -> i32 {
    let Some((index, gen)) = unpack(handle) else {
        set_err("null handle");
        return -1;
    };
    match catch_unwind(AssertUnwindSafe(|| {
        let mut table = TABLE.lock().unwrap_or_else(|p| p.into_inner());
        let live = table
            .slots
            .get(index)
            .and_then(|s| s.as_ref())
            .map(|s| s.gen == gen)
            .unwrap_or(false);
        if !live {
            set_err("bad handle");
            return -4;
        }
        clear_err();
        body(&mut table, index)
    })) {
        Ok(code) => code,
        Err(_) => {
            set_err("panic");
            -5
        }
    }
}
