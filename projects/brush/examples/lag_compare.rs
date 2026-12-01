use brush::compare;

fn main() {
    let mut brush_path = None;
    let mut krita_path = None;
    let mut scale = 1.0;
    let mut args = std::env::args().skip(1);
    while let Some(arg) = args.next() {
        match arg.as_str() {
            "--brush" => brush_path = args.next(),
            "--krita" => krita_path = args.next(),
            "--brush-scale" => scale = args.next().unwrap().parse().unwrap(),
            other => {
                eprintln!("unknown {other}");
                std::process::exit(2);
            }
        }
    }
    let brush = read_nums(&brush_path.expect("--brush"));
    let krita = read_nums(&krita_path.expect("--krita"));
    if brush.iter().any(|v| !v.is_finite()) || krita.iter().any(|v| !v.is_finite()) {
        println!("lag_compare: FAIL nan");
        std::process::exit(1);
    }
    match compare(&brush, &krita, scale) {
        Ok(()) => println!("lag_compare: ok"),
        Err("median") => {
            println!("lag_compare: FAIL median");
            std::process::exit(1);
        }
        Err("p90") => {
            println!("lag_compare: FAIL p90");
            std::process::exit(1);
        }
        Err(other) => {
            println!("lag_compare: FAIL {other}");
            std::process::exit(1);
        }
    }
}

fn read_nums(path: &str) -> Vec<f64> {
    std::fs::read_to_string(path)
        .unwrap()
        .lines()
        .filter(|l| !l.is_empty() && !l.starts_with('#'))
        .map(|l| {
            let n: f64 = match l.parse::<f64>() {
                Ok(n) if n.is_finite() => n,
                Ok(_) => {
                    eprintln!("lag_compare: FAIL nan");
                    std::process::exit(1);
                }
                Err(_) => {
                    eprintln!("lag_compare: FAIL num");
                    std::process::exit(1);
                }
            };
            n
        })
        .collect()
}
