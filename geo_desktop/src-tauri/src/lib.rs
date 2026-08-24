use std::process::{Child, Command};
use std::sync::Mutex;
use tauri::Manager;

/// Holds the handle to the Python sidecar process so it can be killed on exit.
struct PythonApiProcess(Mutex<Option<Child>>);

/// Attempt to spawn the Python geo_mvp API server.
/// Falls back gracefully if Python is not available — the frontend will show
/// a "waiting for API" screen and the user can start the server manually.
fn spawn_python_api() -> Option<Child> {
    // Respect an explicit runtime path, then use commands resolved from PATH.
    let mut python_candidates: Vec<String> = Vec::new();
    if let Ok(path) = std::env::var("GEO_PYTHON_PATH") {
        if !path.trim().is_empty() {
            python_candidates.push(path);
        }
    }
    python_candidates.extend(["python", "python3", "py"].into_iter().map(String::from));

    // The workspace root is two levels up from the Tauri binary (src-tauri/)
    // In dev mode this is g:\BDE\GEO. In production it will be the install dir.
    let workspace = std::env::current_exe()
        .ok()
        .and_then(|exe| exe.parent().map(|p| p.to_path_buf()))
        .unwrap_or_default();

    // Try to find the workspace root (look for geo_mvp directory)
    let mut geo_root = workspace.clone();
    for _ in 0..4 {
        if geo_root.join("geo_mvp").exists() {
            break;
        }
        if let Some(parent) = geo_root.parent() {
            geo_root = parent.to_path_buf();
        }
    }

    for python in &python_candidates {
        let result = Command::new(python)
            .args(["-m", "geo_mvp.local_api", "--host", "127.0.0.1", "--port", "8789"])
            .current_dir(&geo_root)
            .spawn();

        match result {
            Ok(child) => {
                eprintln!("[geo_desktop] Started Python API sidecar with {:?} (pid {})", python, child.id());
                return Some(child);
            }
            Err(e) => {
                eprintln!("[geo_desktop] Could not start Python API with {:?}: {}", python, e);
            }
        }
    }

    eprintln!("[geo_desktop] Warning: could not start Python API sidecar. Start geo_mvp/local_api.py manually.");
    None
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    let child = spawn_python_api();

    tauri::Builder::default()
        .plugin(tauri_plugin_opener::init())
        .manage(PythonApiProcess(Mutex::new(child)))
        .on_window_event(|window, event| {
            if let tauri::WindowEvent::CloseRequested { .. } = event {
                // Kill the Python sidecar when the window closes
                if let Some(state) = window.try_state::<PythonApiProcess>() {
                    if let Ok(mut guard) = state.0.lock() {
                        if let Some(ref mut child) = *guard {
                            let _ = child.kill();
                            eprintln!("[geo_desktop] Python API sidecar terminated.");
                        }
                    }
                }
            }
        })
        .invoke_handler(tauri::generate_handler![])
        .run(tauri::generate_context!())
        .expect("error while running tauri application");
}
