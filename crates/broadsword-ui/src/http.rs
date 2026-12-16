use super::*;
use std::io::{BufRead, BufReader};
use std::net::TcpStream;
use std::sync::atomic::{AtomicUsize, Ordering};

struct Session {
    root: PathBuf,
    token: String,
    launch: Mutex<Option<String>>,
    host: String,
    ci: Arc<Mutex<J>>,
    active: Mutex<Instant>,
    demo: Mutex<()>,
}

pub fn serve(
    listener: TcpListener,
    root: PathBuf,
    token: String,
    launch: String,
    ci: Arc<Mutex<J>>,
    auto_exit: bool,
) -> io::Result<()> {
    let state = Arc::new(Session {
        root,
        token,
        launch: Mutex::new(Some(launch)),
        ci,
        host: listener.local_addr()?.to_string(),
        active: Mutex::new(Instant::now()),
        demo: Mutex::new(()),
    });
    let workers = Arc::new(AtomicUsize::new(0));
    listener.set_nonblocking(true)?;
    loop {
        if auto_exit && state.active.lock().unwrap().elapsed() > Duration::from_secs(600) {
            return Ok(());
        }
        match listener.accept() {
            Ok((stream, _)) => {
                if workers.load(Ordering::Relaxed) >= 12 {
                    continue;
                }
                workers.fetch_add(1, Ordering::Relaxed);
                let (session, count) = (state.clone(), workers.clone());
                thread::spawn(move || {
                    let _ = handle(stream, &session);
                    count.fetch_sub(1, Ordering::Relaxed);
                });
            }
            Err(e) if e.kind() == io::ErrorKind::WouldBlock => {
                thread::sleep(Duration::from_millis(40))
            }
            Err(e) => return Err(e),
        }
    }
}

fn respond(stream: &mut TcpStream, status: &str, kind: &str, body: &str) -> io::Result<()> {
    write!(stream,"HTTP/1.1 {status}\r\nContent-Type: {kind}; charset=utf-8\r\nContent-Length: {}\r\nConnection: close\r\nCache-Control: no-store\r\nReferrer-Policy: no-referrer\r\nX-Content-Type-Options: nosniff\r\nContent-Security-Policy: default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'\r\n\r\n{body}",body.len())
}

/// True when the connecting socket belongs to this process's user. The kernel
/// socket table lists the client end with its owner, so another local user who
/// copied the launch URL from a process list cannot redeem it.
#[cfg(target_os = "linux")]
fn same_user(stream: &TcpStream) -> io::Result<bool> {
    use std::net::SocketAddr;
    use std::os::unix::fs::MetadataExt;
    let entry = |addr: SocketAddr| match addr {
        SocketAddr::V4(a) => format!(
            "{:08X}:{:04X}",
            u32::from_ne_bytes(a.ip().octets()),
            a.port()
        ),
        SocketAddr::V6(_) => String::new(),
    };
    let (client, server) = (entry(stream.peer_addr()?), entry(stream.local_addr()?));
    let uid = std::fs::metadata("/proc/self")?.uid().to_string();
    Ok(std::fs::read_to_string("/proc/net/tcp")?
        .lines()
        .skip(1)
        .map(|line| line.split_ascii_whitespace().collect::<Vec<_>>())
        .any(|f| f.len() > 7 && f[1] == client && f[2] == server && f[7] == uid))
}

/// Other users cannot read a Windows process's command line without admin rights.
#[cfg(not(target_os = "linux"))]
fn same_user(_: &TcpStream) -> io::Result<bool> {
    Ok(true)
}

fn handle(mut stream: TcpStream, session: &Session) -> io::Result<()> {
    stream.set_read_timeout(Some(Duration::from_secs(3)))?;
    stream.set_write_timeout(Some(Duration::from_secs(5)))?;
    let mut reader = BufReader::new((&stream).take(16384));
    let mut request = String::new();
    while !request.ends_with("\r\n\r\n") {
        if reader.read_line(&mut request)? == 0 {
            return Ok(());
        }
    }
    let mut lines = request.lines();
    let mut first = lines.next().unwrap_or_default().split_ascii_whitespace();
    let (method, path) = (
        first.next().unwrap_or_default(),
        first.next().unwrap_or_default(),
    );
    let header = |name: &str| {
        let mut values = lines
            .clone()
            .filter_map(|line| line.split_once(':'))
            .filter(|(k, _)| k.eq_ignore_ascii_case(name))
            .map(|(_, v)| v.trim());
        let v = values.next()?;
        values.next().is_none().then_some(v)
    };
    let error = |stream: &mut TcpStream, status, msg| respond(stream, status, "text/plain", msg);
    if header("Host") != Some(session.host.as_str()) {
        return error(&mut stream, "403 Forbidden", "Invalid host");
    }
    if let Some(code) = path.strip_prefix("/launch/") {
        if method != "GET" {
            return error(&mut stream, "405 Method Not Allowed", "GET required");
        }
        let mut launch = session.launch.lock().unwrap();
        if !launch
            .as_deref()
            .is_some_and(|expected| same_secret(code.as_bytes(), expected.as_bytes()))
        {
            return error(
                &mut stream,
                "403 Forbidden",
                "Launch link is invalid or already used. Reopen Broadsword.",
            );
        }
        if !same_user(&stream)? {
            return error(
                &mut stream,
                "403 Forbidden",
                "Launch link belongs to another user",
            );
        }
        *launch = None;
        drop(launch);
        *session.active.lock().unwrap() = Instant::now();
        // The page reads the fragment into sessionStorage and removes it from the address bar.
        return write!(
            stream,
            "HTTP/1.1 303 See Other\r\nLocation: /#{}\r\nContent-Length: 0\r\nConnection: close\r\nCache-Control: no-store\r\nReferrer-Policy: no-referrer\r\n\r\n",
            session.token
        );
    }
    if method == "GET" {
        let asset = match path {
            "/" => Some(("text/html", include_str!("../assets/index.html"))),
            "/ui.css" => Some(("text/css", include_str!("../assets/ui.css"))),
            "/ui.js" => Some(("text/javascript", include_str!("../assets/ui.js"))),
            "/icon.svg" => Some((
                "image/svg+xml",
                include_str!("../assets/icon/broadsword.svg"),
            )),
            _ => None,
        };
        if let Some((kind, body)) = asset {
            return respond(&mut stream, "200 OK", kind, body);
        }
    }
    if !header("X-Broadsword-Session")
        .is_some_and(|given| same_secret(given.as_bytes(), session.token.as_bytes()))
    {
        return error(&mut stream, "403 Forbidden", "Session key required");
    }
    *session.active.lock().unwrap() = Instant::now();
    let json = match path {
        "/api/snapshot" if method == "GET" => data::snapshot(&session.root),
        "/api/ci" if method == "GET" => session.ci.lock().unwrap().clone(),
        _ if path.starts_with("/api/run/") => {
            if method != "POST" {
                return error(&mut stream, "405 Method Not Allowed", "POST required");
            }
            if header("Origin") != Some(format!("http://{}", session.host).as_str()) {
                return error(&mut stream, "403 Forbidden", "Invalid origin");
            }
            let Ok(_guard) = session.demo.try_lock() else {
                return error(&mut stream, "409 Conflict", "A demo is already running");
            };
            match artifacts::launch(
                &session.root,
                &path["/api/run/".len()..],
                header("X-Build").unwrap_or_default(),
            ) {
                Ok(v) => v,
                Err(msg) => return error(&mut stream, "409 Conflict", msg),
            }
        }
        _ => return error(&mut stream, "404 Not Found", "Unknown route"),
    };
    respond(&mut stream, "200 OK", "application/json", &json.to_json())
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn loopback_smoke_and_session_boundary() {
        let listener = TcpListener::bind("127.0.0.1:0").unwrap();
        let host = listener.local_addr().unwrap().to_string();
        let key = token().unwrap();
        let code = token().unwrap();
        assert_ne!(key, code);
        let session = Session {
            host: host.clone(),
            token: key.clone(),
            launch: Mutex::new(Some(code.clone())),
            root: PathBuf::from(env!("CARGO_MANIFEST_DIR"))
                .join("../..")
                .canonicalize()
                .unwrap(),
            active: Mutex::new(Instant::now()),
            demo: Mutex::new(()),
            ci: Arc::new(Mutex::new(J::Null)),
        };
        let send = |method: &str, path: &str, hostname: &str, secret: &str, origin: &str| {
            let mut stream = TcpStream::connect(&host).unwrap();
            write!(stream,"{method} {path} HTTP/1.1\r\nHost: {hostname}\r\nOrigin: http://{origin}\r\nX-Broadsword-Session: {secret}\r\n\r\n").unwrap();
            thread::scope(|scope| {
                scope.spawn(|| handle(listener.accept().unwrap().0, &session).unwrap());
                let mut reply = String::new();
                stream.read_to_string(&mut reply).unwrap();
                reply
            })
        };
        let home = send("GET", "/", &host, "", "");
        assert!(home.contains("<title>Broadsword"));
        assert!(!home.contains(&key));
        assert!(send("GET", "/api/snapshot", &host, "", "").starts_with("HTTP/1.1 403"));
        assert!(send("GET", "/api/snapshot", "other", &key, "").starts_with("HTTP/1.1 403"));
        let mut wrong = key.clone().into_bytes();
        wrong[63] = if wrong[63] == b'0' { b'1' } else { b'0' };
        let wrong = String::from_utf8(wrong).unwrap();
        assert!(send("GET", "/api/snapshot", &host, &wrong, "").starts_with("HTTP/1.1 403"));
        assert!(send("GET", "/api/ci", &host, &key[..63], "").starts_with("HTTP/1.1 403"));
        // The launch code is not a session key, and a wrong code consumes nothing.
        assert!(send("GET", "/api/snapshot", &host, &code, "").starts_with("HTTP/1.1 403"));
        assert!(send("GET", &format!("/launch/{wrong}"), &host, "", "").starts_with("HTTP/1.1 403"));
        assert!(send("POST", &format!("/launch/{code}"), &host, "", "").starts_with("HTTP/1.1 405"));
        assert!(
            send("GET", &format!("/launch/{code}"), "other", "", "").starts_with("HTTP/1.1 403")
        );
        let launch = send("GET", &format!("/launch/{code}"), &host, "", "");
        assert!(launch.starts_with("HTTP/1.1 303"), "{launch}");
        assert!(launch.contains(&format!("\r\nLocation: /#{key}\r\n")));
        let reused = send("GET", &format!("/launch/{code}"), &host, "", "");
        assert!(
            reused.starts_with("HTTP/1.1 403") && !reused.contains(&key),
            "{reused}"
        );
        let snap = send("GET", "/api/snapshot", &host, &key, &host);
        assert!(snap.starts_with("HTTP/1.1 200"));
        let v = broadsword::json::parse(snap.split_once("\r\n\r\n").unwrap().1).unwrap();
        assert!(matches!(v.get("apps"),Some(J::Arr(a)) if a.len()==7));
        let path = "/api/run/broadsword";
        for (method, secret, origin, code) in [
            ("GET", &key, &host, 405),
            ("POST", &String::new(), &host, 403),
            ("POST", &key, &String::from("other"), 403),
        ] {
            assert!(
                send(method, path, &host, secret, origin).starts_with(&format!("HTTP/1.1 {code}"))
            );
        }
        assert!(send("POST", "/api/run/../../sh", &host, &key, &host).ends_with("Unknown demo"));
    }

    #[test]
    fn launch_owner_matches_this_user_on_loopback() {
        let listener = TcpListener::bind("127.0.0.1:0").unwrap();
        let client = TcpStream::connect(listener.local_addr().unwrap()).unwrap();
        let (server, _) = listener.accept().unwrap();
        assert!(same_user(&server).unwrap());
        drop(client);
    }
}
