fn main() {
    println!("cargo:rerun-if-env-changed=APP_FEEDBACK_URL"); // baked in by main.rs with option_env!
    tauri_build::build()
}
