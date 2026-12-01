//! Character grid for one editor. Boxes, port labels, wires and a dirty mark.
//! No window and no kind names live in this file.

use crate::editor::Editor;

const W: usize = 78;
const H: usize = 24;

pub fn render_grid(editor: &Editor) -> String {
    let mut cell = vec![vec![' '; W]; H];
    let dirty = editor.dirty_ids();
    for edge in editor.graph.edges() {
        if let (Some(a), Some(b)) = (
            editor.graph.node(edge.from_node),
            editor.graph.node(edge.to_node),
        ) {
            let y = (a.y as i32).clamp(0, H as i32 - 1) as usize;
            let x0 = (a.x as i32 + 16).clamp(0, W as i32 - 1) as usize;
            let x1 = (b.x as i32).clamp(0, W as i32 - 1) as usize;
            if x1 > x0 {
                for x in x0..x1 {
                    put(&mut cell, x, y, '-');
                }
                put(&mut cell, x1.saturating_sub(1), y, '>');
            }
        }
    }
    for node in editor.graph.nodes() {
        draw_box(
            &mut cell,
            node.x as i32,
            node.y as i32,
            &node.type_name,
            &node.params,
            dirty.contains(&node.id),
            editor,
            node.id,
        );
    }
    let mut out = String::new();
    for row in cell {
        let line: String = row.into_iter().collect();
        out.push_str(line.trim_end());
        out.push('\n');
    }
    out
}

fn draw_box(
    cell: &mut [Vec<char>],
    x: i32,
    y: i32,
    title: &str,
    params: &[(String, crate::value::Value)],
    dirty: bool,
    editor: &Editor,
    id: u32,
) {
    let _ = params;
    let w = 16i32;
    let h = 4i32;
    for dy in 0..h {
        for dx in 0..w {
            let ch = if dy == 0 || dy == h - 1 {
                if dx == 0 || dx == w - 1 {
                    '+'
                } else {
                    '-'
                }
            } else if dx == 0 || dx == w - 1 {
                '|'
            } else {
                ' '
            };
            put(cell, (x + dx) as usize, (y + dy) as usize, ch);
        }
    }
    let mut label: String = title.chars().take(10).collect();
    if dirty {
        label.push('*');
    }
    write_at(cell, x + 1, y + 1, &label);
    let reg = editor.registry();
    if let Some(node) = editor.graph.node(id) {
        if let Some(kind) = reg.get(&node.type_name) {
            let values: Vec<_> = node.params.iter().map(|(_, v)| v.clone()).collect();
            let inputs = kind.inputs(reg, &values);
            let outputs = kind.outputs(reg, &values);
            let mut row = 0i32;
            for port in inputs.iter().take(1) {
                write_at(cell, x + 1, y + 2 + row, &format!("<{}", port.name));
                row += 1;
            }
            if let Some(port) = outputs.first() {
                let text = format!("{}>", port.name);
                write_at(cell, x + w - 1 - text.len() as i32, y + 2, &text);
            }
        }
    }
}

fn write_at(cell: &mut [Vec<char>], x: i32, y: i32, text: &str) {
    for (i, ch) in text.chars().enumerate() {
        put(cell, (x + i as i32) as usize, y as usize, ch);
    }
}

fn put(cell: &mut [Vec<char>], x: usize, y: usize, ch: char) {
    if y < H && x < W {
        cell[y][x] = ch;
    }
}
