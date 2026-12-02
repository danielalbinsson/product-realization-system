//! Reviewed test constructor only. Candidate GUI code is included without edits.
//! No clipboard, timing, event interception or repaint implementation lives here.
#[allow(dead_code)]
mod candidate {
    include!("src/gui.rs");

    pub fn fixture(snapshot: Snapshot) -> eframe::Result {
        let options = eframe::NativeOptions {
            viewport: egui::ViewportBuilder::default()
                .with_inner_size([1120.0, 740.0])
                .with_min_inner_size([820.0, 520.0]),
            ..Default::default()
        };
        eframe::run_native(
            "COPY PID VERIFICATION FIXTURE",
            options,
            Box::new(move |cc| {
                let palette = setup(&cc.egui_ctx);
                let inventory = Inventory::build(&snapshot);
                let (tx, rx) = mpsc::channel();
                Ok(Box::new(App {
                    snapshot: Some(Arc::new(snapshot)),
                    inventory: Some(Arc::new(inventory)),
                    grouped: false,
                    runtime: None,
                    purpose: None,
                    selected_services: BTreeSet::new(),
                    bulk_pending: None,
                    bulk_results: None,
                    bulk_force: false,
                    query: String::new(),
                    port_input: "3000".into(),
                    scope: Scope::All,
                    selected: None,
                    pending: None,
                    status: None,
                    busy: false,
                    stopping_pid: None,
                    auto_refresh: false,
                    last_scan: Instant::now(),
                    tx,
                    rx,
                    palette,
                    copied: None,
                    copied_pid: None,
                    full_command: false,
                    list_scroll: 0.0,
                    search_active: false,
                }))
            }),
        )
    }
}

fn main() -> eframe::Result {
    let path = std::env::args().nth(1).expect("Reviewed fixture JSON required");
    let snapshot = serde_json::from_slice(&std::fs::read(path).expect("Read fixture"))
        .expect("Decode fixture");
    candidate::fixture(snapshot)
}
