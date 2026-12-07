#[tauri::command]
fn bridge_config() -> Result<serde_json::Value, String> {
    let url = std::env::var("MAUXSI_BRIDGE_URL")
        .map_err(|_| "MAUXSI_BRIDGE_URL ausente".to_string())?;
    let token = std::env::var("MAUXSI_BRIDGE_TOKEN")
        .map_err(|_| "MAUXSI_BRIDGE_TOKEN ausente".to_string())?;
    Ok(serde_json::json!({ "url": url, "token": token }))
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .invoke_handler(tauri::generate_handler![bridge_config])
        .run(tauri::generate_context!())
        .expect("erro ao iniciar o mauxSI desktop");
}
