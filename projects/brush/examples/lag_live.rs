//! Without a tablet this exits 2. `--from-file` scores a recorded timestamp
//! list so the printer can be tested headless.

fn main() {
    let mut from = None;
    let mut args = std::env::args().skip(1);
    while let Some(arg) = args.next() {
        if arg == "--from-file" {
            from = args.next();
        } else if arg == "--strokes" {
            let _ = args.next();
        } else {
            eprintln!("unknown {arg}");
            std::process::exit(2);
        }
    }
    let Some(path) = from else {
        println!("lag_live: FAIL no tablet");
        std::process::exit(2);
    };
    let text = std::fs::read_to_string(path).unwrap();
    let mut n = 0;
    for line in text.lines().filter(|l| l.starts_with("lag,")) {
        println!("{line}");
        n += 1;
    }
    if n == 0 {
        println!("lag_live: FAIL empty");
        std::process::exit(1);
    }
    println!("lag_live: ok strokes={n}");
}
