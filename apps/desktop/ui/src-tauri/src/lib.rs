use std::fs;
use std::path::{Path, PathBuf};
use std::process::{Child, Command, Stdio};
use std::sync::{Mutex, MutexGuard};
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

use serde::Serialize;
use tauri::{AppHandle, Manager, RunEvent, State};

/// Configuracao efemera entregue a UI. O token so existe em memoria e no
/// arquivo temporario criado pelo sidecar; nunca passa por argv.
#[derive(Clone, Serialize)]
struct BridgeConfig {
    url: String,
    token: String,
}

#[derive(Default)]
struct SidecarInner {
    config: Option<BridgeConfig>,
    child: Option<Child>,
    handshake_file: Option<PathBuf>,
    token_file: Option<PathBuf>,
    error: Option<String>,
}

#[derive(Default)]
struct SidecarState {
    inner: Mutex<SidecarInner>,
}

impl SidecarState {
    fn lock(&self) -> Result<MutexGuard<'_, SidecarInner>, String> {
        self.inner
            .lock()
            .map_err(|_| "estado do sidecar indisponivel".to_string())
    }
}

fn timestamp_millis() -> u128 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|duracao| duracao.as_millis())
        .unwrap_or(0)
}

/// Diretorio que contem `python.exe`, `app/` e o `*. _pth` do runtime embutido.
///
/// Em producao vem de `$RESOURCES/sidecar`. Em desenvolvimento pode ser
/// apontado por `MAUXSI_SIDECAR_DIR` para evitar depender do resource_dir.
fn sidecar_root(app: &AppHandle) -> Result<PathBuf, String> {
    if let Ok(dir) = std::env::var("MAUXSI_SIDECAR_DIR") {
        let path = PathBuf::from(dir);
        if !path.as_os_str().is_empty() {
            return Ok(path);
        }
    }
    // Em `tauri dev`, o resource_dir pode nao conter os recursos do bundle.
    // O manifest dir e `src-tauri`, onde o script de preparo grava o sidecar.
    #[cfg(debug_assertions)]
    {
        let dev = PathBuf::from(env!("CARGO_MANIFEST_DIR"))
            .join("resources")
            .join("sidecar");
        if dev.join("python.exe").is_file() {
            return Ok(dev);
        }
    }
    app.path()
        .resource_dir()
        .map(|dir| dir.join("sidecar"))
        .map_err(|erro| format!("resource_dir indisponivel: {erro}"))
}

fn limpar_arquivos(handshake: &Path, token: &Path) {
    let _ = fs::remove_file(handshake);
    let _ = fs::remove_file(token);
}

fn start_sidecar(app: &AppHandle) -> Result<(BridgeConfig, Child, PathBuf, PathBuf), String> {
    let root = sidecar_root(app)?;
    let python = root.join("python.exe");
    let app_dir = root.join("app");
    if !python.is_file() {
        return Err(format!(
            "runtime Python do sidecar ausente em {}. Rode scripts/pc/prepare-sidecar.ps1.",
            root.display()
        ));
    }
    if !app_dir.is_dir() {
        return Err(format!(
            "codigo do sidecar ausente em {}. Rode scripts/pc/prepare-sidecar.ps1.",
            app_dir.display()
        ));
    }

    let local = app
        .path()
        .app_local_data_dir()
        .map_err(|erro| format!("app_local_data_dir indisponivel: {erro}"))?;
    let runtime_dir = local.join("runtime");
    let workspace = local.join("workspace");
    let audit_dir = local.join("audit");
    let sessions_dir = local.join("sessions");
    fs::create_dir_all(&runtime_dir)
        .map_err(|erro| format!("nao foi possivel criar {}: {erro}", runtime_dir.display()))?;
    fs::create_dir_all(&workspace)
        .map_err(|erro| format!("nao foi possivel criar {}: {erro}", workspace.display()))?;
    fs::create_dir_all(&audit_dir)
        .map_err(|erro| format!("nao foi possivel criar {}: {erro}", audit_dir.display()))?;
    fs::create_dir_all(&sessions_dir)
        .map_err(|erro| format!("nao foi possivel criar {}: {erro}", sessions_dir.display()))?;
    let audit = audit_dir.join("audit.jsonl");

    let stamp = format!("{}-{}", std::process::id(), timestamp_millis());
    let handshake = runtime_dir.join(format!("handshake-{stamp}.json"));
    let token_file = runtime_dir.join(format!("token-{stamp}.txt"));
    limpar_arquivos(&handshake, &token_file);

    let mut command = Command::new(&python);
    command
        .arg("-m")
        .arg("apps.desktop.sidecar")
        .arg("--workspace")
        .arg(&workspace)
        .arg("--audit")
        .arg(&audit)
        .arg("--sessions-root")
        .arg(&sessions_dir)
        .arg("--handshake-file")
        .arg(&handshake)
        .arg("--token-file")
        .arg(&token_file)
        .arg("--autonomy")
        .arg("AVANCADO")
        .arg("--code")
        .current_dir(&root)
        .env("PYTHONDONTWRITEBYTECODE", "1")
        .env("PYTHONUTF8", "1")
        .stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::null());

    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        const CREATE_NO_WINDOW: u32 = 0x0800_0000;
        command.creation_flags(CREATE_NO_WINDOW);
    }

    let mut child = command
        .spawn()
        .map_err(|erro| format!("falha ao iniciar o sidecar: {erro}"))?;

    let deadline = Instant::now() + Duration::from_secs(20);
    let handshake_text = loop {
        if handshake.exists() {
            if let Ok(texto) = fs::read_to_string(&handshake) {
                if !texto.trim().is_empty() {
                    break texto;
                }
            }
        }
        if let Ok(Some(status)) = child.try_wait() {
            limpar_arquivos(&handshake, &token_file);
            return Err(format!(
                "o sidecar encerrou antes do handshake (status {status})"
            ));
        }
        if Instant::now() >= deadline {
            let _ = child.kill();
            let _ = child.wait();
            limpar_arquivos(&handshake, &token_file);
            return Err("timeout aguardando o handshake do sidecar".to_string());
        }
        std::thread::sleep(Duration::from_millis(100));
    };

    let json: serde_json::Value = match serde_json::from_str(&handshake_text) {
        Ok(valor) => valor,
        Err(erro) => {
            let _ = child.kill();
            let _ = child.wait();
            limpar_arquivos(&handshake, &token_file);
            return Err(format!("handshake invalido: {erro}"));
        }
    };
    let url = json
        .get("url")
        .and_then(|valor| valor.as_str())
        .unwrap_or("")
        .to_string();
    let token_path = json
        .get("token_file")
        .and_then(|valor| valor.as_str())
        .unwrap_or("")
        .to_string();
    if url.is_empty() || token_path.is_empty() {
        let _ = child.kill();
        let _ = child.wait();
        limpar_arquivos(&handshake, &token_file);
        return Err("handshake sem url ou token_file".to_string());
    }
    let token = match fs::read_to_string(&token_path) {
        Ok(valor) => valor.trim().to_string(),
        Err(erro) => {
            let _ = child.kill();
            let _ = child.wait();
            limpar_arquivos(&handshake, &token_file);
            return Err(format!("token do sidecar ilegivel: {erro}"));
        }
    };
    if token.len() < 16 {
        let _ = child.kill();
        let _ = child.wait();
        limpar_arquivos(&handshake, &token_file);
        return Err("token do sidecar invalido".to_string());
    }

    Ok((
        BridgeConfig { url, token },
        child,
        handshake,
        PathBuf::from(token_path),
    ))
}

fn stop_sidecar(app: &AppHandle) {
    let state = app.state::<SidecarState>();
    let Ok(mut inner) = state.lock() else {
        return;
    };
    inner.config = None;
    if let Some(mut child) = inner.child.take() {
        let _ = child.kill();
        let _ = child.wait();
    }
    if let Some(caminho) = inner.handshake_file.take() {
        let _ = fs::remove_file(caminho);
    }
    if let Some(caminho) = inner.token_file.take() {
        let _ = fs::remove_file(caminho);
    }
}

#[tauri::command]
fn bridge_config(state: State<'_, SidecarState>) -> Result<BridgeConfig, String> {
    let inner = state.lock()?;
    if let Some(config) = inner.config.as_ref() {
        return Ok(config.clone());
    }
    Err(inner
        .error
        .clone()
        .unwrap_or_else(|| "sidecar ainda nao iniciado".to_string()))
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    let app = tauri::Builder::default()
        .manage(SidecarState::default())
        .invoke_handler(tauri::generate_handler![bridge_config])
        .setup(|app| {
            let handle = app.handle().clone();
            let state = app.state::<SidecarState>();
            match start_sidecar(&handle) {
                Ok((config, child, handshake, token_file)) => {
                    if let Ok(mut inner) = state.lock() {
                        inner.config = Some(config);
                        inner.child = Some(child);
                        inner.handshake_file = Some(handshake);
                        inner.token_file = Some(token_file);
                        inner.error = None;
                    }
                }
                Err(erro) => {
                    eprintln!("mauxSI sidecar: {erro}");
                    if let Ok(mut inner) = state.lock() {
                        inner.error = Some(erro);
                    }
                }
            }
            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("erro ao construir o mauxSI desktop");

    app.run(|app_handle, event| {
        if matches!(event, RunEvent::Exit) {
            stop_sidecar(app_handle);
        }
    });
}
