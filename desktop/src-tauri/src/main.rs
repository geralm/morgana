// The Morgana desktop shell (DL-181). It starts the bundled backend (`backend/morgana-backend`, the frozen
// `python -m app.desktop`), shows the loading screen until the backend answers `/api/health`, then opens the web
// app the backend serves on 127.0.0.1. Quitting stops the backend, so it never outlives the window.
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use std::io::{BufRead, BufReader};
use std::net::TcpStream;
use std::process::{Child, Command, Stdio};
use std::sync::Mutex;
use std::thread;
use std::time::{Duration, Instant};

use tauri::{Manager, RunEvent, Url, WebviewWindow};

/// The running backend, stopped on exit.
struct Backend(Mutex<Option<Child>>);

const START_TIMEOUT: Duration = Duration::from_secs(120); // the document reader loads its models at start

fn main() {
    let app = tauri::Builder::default()
        .manage(Backend(Mutex::new(None)))
        .setup(|app| {
            let window = app.get_webview_window("main").expect("the main window is configured");
            let executable = app
                .path()
                .resource_dir()?
                .join("backend")
                .join(if cfg!(windows) { "morgana-backend.exe" } else { "morgana-backend" });
            let handle = app.handle().clone();
            thread::spawn(move || start_backend(handle, window, executable));
            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("the desktop shell builds");

    app.run(|handle, event| {
        if let RunEvent::Exit = event {
            if let Some(child) = handle.state::<Backend>().0.lock().unwrap().take() {
                stop(child);
            }
        }
    });
}

fn start_backend(handle: tauri::AppHandle, window: WebviewWindow, executable: std::path::PathBuf) {
    let mut command = Command::new(&executable);
    command.stdin(Stdio::null()).stdout(Stdio::piped()).stderr(Stdio::inherit());
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        command.creation_flags(0x0800_0000); // CREATE_NO_WINDOW: no console window behind the app
    }
    let mut child = match command.spawn() {
        Ok(child) => child,
        Err(_) => return problem(&window, "Morgana could not start its engine. Reinstalling may help."),
    };
    let stdout = child.stdout.take().expect("stdout is piped");
    handle.state::<Backend>().0.lock().unwrap().replace(child);

    // The backend's first line says how it went (app/desktop/desktop_server.py); the rest is drained, so the
    // backend never writes into a closed pipe.
    let mut reader = BufReader::new(stdout);
    let mut line = String::new();
    if reader.read_line(&mut line).is_err() {
        return problem(&window, "Morgana's engine stopped while starting. Please open Morgana again.");
    }
    let log = handle.path().app_log_dir().ok().and_then(|dir| {
        std::fs::create_dir_all(&dir).ok()?;
        std::fs::File::create(dir.join("backend.log")).ok() // JSON lines with no content (AD-21), one run
    });
    thread::spawn(move || match log {
        Some(mut file) => std::io::copy(&mut reader, &mut file),
        None => std::io::copy(&mut reader, &mut std::io::sink()),
    });
    let line = line.trim();
    if line == "MORGANA_RUNNING" {
        return problem(&window, "Morgana is already open in another window.");
    }
    let Some(port) = line.strip_prefix("MORGANA_PORT=").and_then(|p| p.parse::<u16>().ok()) else {
        return problem(&window, "Morgana's engine stopped while starting. Please open Morgana again.");
    };

    let deadline = Instant::now() + START_TIMEOUT;
    while Instant::now() < deadline {
        if healthy(port) {
            let url = Url::parse(&format!("http://127.0.0.1:{port}/")).expect("a valid local address");
            let _ = window.navigate(url);
            return;
        }
        if exited(&handle) {
            // it refused to start (a missing model or package, AD-7): backend.log has why
            return problem(&window, "Morgana's engine stopped while starting. Please open Morgana again.");
        }
        thread::sleep(Duration::from_millis(250));
    }
    problem(&window, "Morgana's engine is taking too long to start. Please open Morgana again.");
}

/// True once `GET /api/health` answers 200.
fn healthy(port: u16) -> bool {
    use std::io::{Read, Write};
    let Ok(mut stream) = TcpStream::connect(("127.0.0.1", port)) else { return false };
    let _ = stream.set_read_timeout(Some(Duration::from_secs(2)));
    let request = format!("GET /api/health HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nConnection: close\r\n\r\n");
    if stream.write_all(request.as_bytes()).is_err() {
        return false;
    }
    let mut head = [0u8; 12];
    stream.read_exact(&mut head).is_ok() && head.starts_with(b"HTTP/1.1 200")
}

/// True once the backend process has ended.
fn exited(handle: &tauri::AppHandle) -> bool {
    let state = handle.state::<Backend>();
    let mut backend = state.0.lock().unwrap();
    backend.as_mut().map_or(true, |child| !matches!(child.try_wait(), Ok(None)))
}

fn problem(window: &WebviewWindow, text: &str) {
    let _ = window.eval(&format!("window.morganaProblem({text:?})"));
}

/// Asks the backend to stop (it finishes the request in hand and closes the database), then makes sure it did.
fn stop(mut child: Child) {
    #[cfg(unix)]
    {
        let _ = Command::new("kill").arg("-TERM").arg(child.id().to_string()).status();
        let deadline = Instant::now() + Duration::from_secs(10);
        while Instant::now() < deadline {
            if let Ok(Some(_)) = child.try_wait() {
                return;
            }
            thread::sleep(Duration::from_millis(100));
        }
    }
    let _ = child.kill();
    let _ = child.wait();
}
