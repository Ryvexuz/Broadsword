use super::*;
use std::io::{BufRead, BufReader};
use std::net::TcpStream;
use std::sync::atomic::{AtomicUsize, Ordering};

const LAUNCH_TTL_AUTO_OPEN: Duration = Duration::from_secs(60);
const LAUNCH_TTL_MANUAL: Duration = Duration::from_secs(600);

struct LaunchCode {
    code: String,
    expires_at: Instant,
}

impl LaunchCode {
    fn new(code: String, now: Instant, ttl: Duration) -> Self {
        Self {
            code,
            expires_at: now + ttl,
        }
    }

    fn is_expired(&self, now: Instant) -> bool {
        now >= self.expires_at
    }
}

fn launch_ttl(auto_exit: bool) -> Duration {
    if auto_exit {
        LAUNCH_TTL_AUTO_OPEN
    } else {
        LAUNCH_TTL_MANUAL
    }
}

struct Session {
    root: PathBuf,
    token: String,
    launch: Mutex<Option<LaunchCode>>,
    host: String,
    ci: Arc<Mutex<J>>,
    active: Mutex<Instant>,
    demo: Mutex<()>,
}

#[cfg(target_os = "linux")]
fn wait_for_listener(listener: &TcpListener, timeout: Option<Duration>) {
    use std::ffi::{c_int, c_ulong};
    use std::os::unix::io::AsRawFd;

    #[repr(C)]
    struct PollFd {
        fd: c_int,
        events: i16,
        revents: i16,
    }
    const POLLIN: i16 = 0x0001;
    extern "C" {
        fn poll(fds: *mut PollFd, nfds: c_ulong, timeout: c_int) -> c_int;
    }

    let timeout_ms: c_int = match timeout {
        None => -1,
        Some(d) => d.as_millis().clamp(1, c_int::MAX as u128) as c_int,
    };
    let mut pfd = PollFd {
        fd: listener.as_raw_fd(),
        events: POLLIN,
        revents: 0,
    };
    // SAFETY: `pfd` is a valid pointer to one `PollFd` matching Linux's `struct pollfd` layout,
    // `nfds == 1`, and `listener.as_raw_fd()` is an open descriptor owned by `listener`.
    let _ = unsafe { poll(&mut pfd, 1, timeout_ms) };
}

#[cfg(not(target_os = "linux"))]
fn wait_for_listener(_listener: &TcpListener, timeout: Option<Duration>) {
    let wait = timeout
        .map(|d| d.min(Duration::from_millis(40)))
        .unwrap_or(Duration::from_millis(40));
    thread::sleep(wait);
}

pub fn serve(
    listener: TcpListener,
    root: PathBuf,
    token: String,
    launch: String,
    ci: Arc<Mutex<J>>,
    auto_exit: bool,
) -> io::Result<()> {
    let now = Instant::now();
    let state = Arc::new(Session {
        root,
        token,
        launch: Mutex::new(Some(LaunchCode::new(launch, now, launch_ttl(auto_exit)))),
        ci,
        host: listener.local_addr()?.to_string(),
        active: Mutex::new(now),
        demo: Mutex::new(()),
    });
    let workers = Arc::new(AtomicUsize::new(0));
    listener.set_nonblocking(true)?;
    loop {
        let idle_remaining = if auto_exit {
            let elapsed = state.active.lock().unwrap().elapsed();
            if elapsed > Duration::from_secs(600) {
                return Ok(());
            }
            Some(Duration::from_secs(600).saturating_sub(elapsed))
        } else {
            None
        };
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
                wait_for_listener(&listener, idle_remaining);
            }
            Err(e) => return Err(e),
        }
    }
}

fn respond(stream: &mut TcpStream, status: &str, kind: &str, body: &str) -> io::Result<()> {
    write!(stream,"HTTP/1.1 {status}\r\nContent-Type: {kind}; charset=utf-8\r\nContent-Length: {}\r\nConnection: close\r\nCache-Control: no-store\r\nReferrer-Policy: no-referrer\r\nX-Content-Type-Options: nosniff\r\nContent-Security-Policy: default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'\r\n\r\n{body}",body.len())
}

#[cfg(any(target_os = "linux", test))]
fn proc_tcp_addr(addr: std::net::SocketAddr) -> Option<String> {
    match addr {
        std::net::SocketAddr::V4(a) if a.ip().is_loopback() => Some(format!(
            "{:08X}:{:04X}",
            u32::from_ne_bytes(a.ip().octets()),
            a.port()
        )),
        _ => None,
    }
}

/// Parses Linux `/proc/net/tcp` text and returns true only when an entry matches
/// the loopback `(peer, local)` endpoints and belongs to `uid`.
#[cfg(any(target_os = "linux", test))]
fn proc_net_tcp_same_user(
    table: &str,
    peer: std::net::SocketAddr,
    local: std::net::SocketAddr,
    uid: u32,
) -> bool {
    let (Some(client), Some(server)) = (proc_tcp_addr(peer), proc_tcp_addr(local)) else {
        return false;
    };
    table.lines().skip(1).any(|line| {
        let mut fields = line.split_ascii_whitespace();
        let (Some(local_addr), Some(rem_addr), Some(row_uid)) =
            (fields.nth(1), fields.next(), fields.nth(4))
        else {
            return false;
        };
        local_addr == client && rem_addr == server && row_uid.parse::<u32>() == Ok(uid)
    })
}

/// True when the connecting socket belongs to this process's user. The kernel
/// socket table lists the client end with its owner, so another local user who
/// copied the launch URL from a process list cannot redeem it.
#[cfg(target_os = "linux")]
fn same_user(stream: &TcpStream) -> io::Result<bool> {
    use std::os::unix::fs::MetadataExt;
    let uid = std::fs::metadata("/proc/self")?.uid();
    let table = std::fs::read_to_string("/proc/net/tcp")?;
    Ok(proc_net_tcp_same_user(
        &table,
        stream.peer_addr()?,
        stream.local_addr()?,
        uid,
    ))
}

/// Other users cannot read a Windows process's command line without admin rights.
#[cfg(not(target_os = "linux"))]
fn same_user(_: &TcpStream) -> io::Result<bool> {
    Ok(true)
}

fn handle(stream: TcpStream, session: &Session) -> io::Result<()> {
    handle_at(stream, session, Instant::now())
}

fn handle_at(mut stream: TcpStream, session: &Session, now: Instant) -> io::Result<()> {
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
        if launch
            .as_ref()
            .is_some_and(|pending| pending.is_expired(now))
        {
            *launch = None;
        }
        if !launch
            .as_ref()
            .is_some_and(|pending| same_secret(code.as_bytes(), pending.code.as_bytes()))
        {
            return error(
                &mut stream,
                "403 Forbidden",
                "Launch link is invalid, expired, or already used. Reopen Broadsword.",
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
        *session.active.lock().unwrap() = now;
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
    *session.active.lock().unwrap() = now;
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
            launch: Mutex::new(Some(LaunchCode::new(
                code.clone(),
                Instant::now(),
                LAUNCH_TTL_AUTO_OPEN,
            ))),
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
    fn launch_code_ttl_enforces_expiry_and_allows_fresh_code() {
        assert_eq!(launch_ttl(true), Duration::from_secs(60));
        assert_eq!(launch_ttl(false), Duration::from_secs(600));

        let listener = TcpListener::bind("127.0.0.1:0").unwrap();
        let host = listener.local_addr().unwrap().to_string();
        let key = token().unwrap();
        let code = token().unwrap();
        let created = Instant::now();
        let make_session = |ttl| Session {
            host: host.clone(),
            token: key.clone(),
            launch: Mutex::new(Some(LaunchCode::new(code.clone(), created, ttl))),
            root: PathBuf::new(),
            active: Mutex::new(created),
            demo: Mutex::new(()),
            ci: Arc::new(Mutex::new(J::Null)),
        };
        let send_at = |session: &Session, path: &str, at: Instant| {
            let mut stream = TcpStream::connect(&host).unwrap();
            write!(stream, "GET {path} HTTP/1.1\r\nHost: {host}\r\n\r\n").unwrap();
            thread::scope(|scope| {
                scope.spawn(|| handle_at(listener.accept().unwrap().0, session, at).unwrap());
                let mut reply = String::new();
                stream.read_to_string(&mut reply).unwrap();
                reply
            })
        };
        let launch_path = format!("/launch/{code}");

        // Fresh launch code within TTL succeeds.
        let fresh_session = make_session(LAUNCH_TTL_AUTO_OPEN);
        let fresh_reply = send_at(
            &fresh_session,
            &launch_path,
            created + LAUNCH_TTL_AUTO_OPEN - Duration::from_secs(1),
        );
        assert!(fresh_reply.starts_with("HTTP/1.1 303"), "{fresh_reply}");
        assert!(fresh_reply.contains(&format!("\r\nLocation: /#{key}\r\n")));

        // Expired auto-open launch code at exact TTL boundary is rejected and purged.
        let expired_session = make_session(LAUNCH_TTL_AUTO_OPEN);
        let expired_reply = send_at(
            &expired_session,
            &launch_path,
            created + LAUNCH_TTL_AUTO_OPEN,
        );
        assert!(
            expired_reply.starts_with("HTTP/1.1 403") && !expired_reply.contains(&key),
            "{expired_reply}"
        );
        assert!(expired_session.launch.lock().unwrap().is_none());
        let retry_reply = send_at(&expired_session, &launch_path, created);
        assert!(
            retry_reply.starts_with("HTTP/1.1 403") && !retry_reply.contains(&key),
            "{retry_reply}"
        );

        // Expired manual (--no-open) launch code past TTL is rejected.
        let manual_session = make_session(LAUNCH_TTL_MANUAL);
        let manual_reply = send_at(
            &manual_session,
            &launch_path,
            created + LAUNCH_TTL_MANUAL + Duration::from_secs(1),
        );
        assert!(
            manual_reply.starts_with("HTTP/1.1 403") && !manual_reply.contains(&key),
            "{manual_reply}"
        );
    }

    #[test]
    fn launch_owner_matches_this_user_on_loopback() {
        let listener = TcpListener::bind("127.0.0.1:0").unwrap();
        let client = TcpStream::connect(listener.local_addr().unwrap()).unwrap();
        let (server, _) = listener.accept().unwrap();
        assert!(same_user(&server).unwrap());
        drop(client);
    }

    #[test]
    fn proc_net_tcp_parser_is_fail_closed() {
        use std::net::{Ipv4Addr, Ipv6Addr, SocketAddr, SocketAddrV4, SocketAddrV6};

        let header = "  sl  local_address rem_address   st tx_queue rx_queue tr tm->when retrnsmt   uid  timeout inode";
        let peer = SocketAddr::V4(SocketAddrV4::new(Ipv4Addr::LOCALHOST, 0xC350));
        let local = SocketAddr::V4(SocketAddrV4::new(Ipv4Addr::LOCALHOST, 0x1F90));
        let lo = format!("{:08X}", u32::from_ne_bytes(Ipv4Addr::LOCALHOST.octets()));
        #[cfg(target_endian = "little")]
        assert_eq!(lo, "0100007F");

        let row = |idx: u32, src: &str, dst: &str, uid: &str| {
            format!(
                "  {idx}: {src} {dst} 01 00000000:00000000 00:00000000 00000000 {uid} 0 12345 1 0 0 0 0 0 0"
            )
        };

        // Matching loopback row + matching UID succeeds.
        let matching = format!(
            "{header}\n{}\n{}\n",
            row(0, &format!("{lo}:1F90"), &format!("{lo}:C350"), "1000"),
            row(1, &format!("{lo}:C350"), &format!("{lo}:1F90"), "1000"),
        );
        assert!(proc_net_tcp_same_user(&matching, peer, local, 1000));

        // Matching row + mismatched UID fails closed even when the reversed server row has our UID.
        let wrong_uid = format!(
            "{header}\n{}\n{}\n",
            row(0, &format!("{lo}:1F90"), &format!("{lo}:C350"), "1000"),
            row(1, &format!("{lo}:C350"), &format!("{lo}:1F90"), "1001"),
        );
        assert!(!proc_net_tcp_same_user(&wrong_uid, peer, local, 1000));

        // Missing port or row fails closed.
        let other_peer = SocketAddr::V4(SocketAddrV4::new(Ipv4Addr::LOCALHOST, 0xC351));
        let other_local = SocketAddr::V4(SocketAddrV4::new(Ipv4Addr::LOCALHOST, 0x1F91));
        assert!(!proc_net_tcp_same_user(&matching, other_peer, local, 1000));
        assert!(!proc_net_tcp_same_user(&matching, peer, other_local, 1000));
        assert!(!proc_net_tcp_same_user("", peer, local, 1000));
        assert!(!proc_net_tcp_same_user(
            &format!("{header}\n"),
            peer,
            local,
            1000
        ));
        // Header line itself is skipped even if it looks like a matching row.
        let header_only_match = row(0, &format!("{lo}:C350"), &format!("{lo}:1F90"), "1000");
        assert!(!proc_net_tcp_same_user(
            &header_only_match,
            peer,
            local,
            1000
        ));

        // Malformed or short rows fail closed.
        let malformed = format!(
            "{header}\n\n   \n0:\n1: {lo}:C350 {lo}:1F90 01 00:00 00:00 00\n{}\n",
            row(2, &format!("{lo}:C350"), &format!("{lo}:1F90"), "not-a-uid"),
        );
        assert!(!proc_net_tcp_same_user(&malformed, peer, local, 1000));

        // Non-loopback addresses fail closed both in table rows and in queried SocketAddrs.
        let lan_ip = Ipv4Addr::new(10, 0, 0, 1);
        let lan = format!("{:08X}", u32::from_ne_bytes(lan_ip.octets()));
        let non_loopback_table = format!(
            "{header}\n{}\n{}\n{}\n",
            row(0, "00000000:C350", &format!("{lo}:1F90"), "1000"),
            row(1, &format!("{lan}:C350"), &format!("{lo}:1F90"), "1000"),
            row(2, &format!("{lo}:C350"), &format!("{lan}:1F90"), "1000"),
        );
        assert!(!proc_net_tcp_same_user(
            &non_loopback_table,
            peer,
            local,
            1000
        ));
        let lan_peer = SocketAddr::V4(SocketAddrV4::new(lan_ip, 0xC350));
        let lan_local = SocketAddr::V4(SocketAddrV4::new(lan_ip, 0x1F90));
        assert!(!proc_net_tcp_same_user(
            &non_loopback_table,
            lan_peer,
            local,
            1000
        ));
        assert!(!proc_net_tcp_same_user(
            &non_loopback_table,
            peer,
            lan_local,
            1000
        ));
        let v6_peer = SocketAddr::V6(SocketAddrV6::new(Ipv6Addr::LOCALHOST, 0xC350, 0, 0));
        assert!(!proc_net_tcp_same_user(&matching, v6_peer, local, 1000));
    }
}
