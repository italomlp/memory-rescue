use memory_rescue::{
    bus::{self, Api},
    daemon,
};
#[test]
#[ignore = "run scripts/test-dbus.sh on an isolated session bus"]
fn private_bus_authenticates_status_and_rejects_unknown_targets() {
    assert_eq!(
        std::env::var("MEMORY_RESCUE_PRIVATE_BUS_TEST").as_deref(),
        Ok("1")
    );
    let dir = tempfile::tempdir().unwrap();
    let shared = daemon::start(dir.path().into()).unwrap();
    let auth = zbus::blocking::Connection::session().unwrap();
    bus::CONNECTION.set(auth).unwrap();
    let _server = zbus::blocking::connection::Builder::session()
        .unwrap()
        .name(bus::NAME)
        .unwrap()
        .serve_at(bus::PATH, Api { shared })
        .unwrap()
        .build()
        .unwrap();
    let client = zbus::blocking::Connection::session().unwrap();
    let proxy = zbus::blocking::Proxy::new(
        &client,
        bus::NAME,
        bus::PATH,
        "io.github.memoryrescue.Controller1",
    )
    .unwrap();
    let status: String = proxy.call("GetStatus", &()).unwrap();
    let v: serde_json::Value = serde_json::from_str(&status).unwrap();
    assert_eq!(v["mode"], "observe");
    assert_eq!(v["paused_count"], 0);
    assert_eq!(v["configured_mode"], "observe");
    assert_eq!(v["effective_mode"], v["mode"]);
    assert_eq!(v["can_close"], v["recovery"]["can_hide"]);
    assert!(proxy
        .call::<_, _, ()>("ActivateSession", &(1001u32,))
        .is_err());
    assert!(proxy
        .call::<_, _, ()>("Action", &("missing:identity", "pause", false))
        .is_err());
    assert!(proxy
        .call::<_, _, ()>(
            "BeginExtensionSetup",
            &(
                std::process::id(),
                std::process::id(),
                (1u64, 2u64),
                false,
                false
            )
        )
        .is_err());
    let after: String = proxy.call("GetStatus", &()).unwrap();
    assert!(
        serde_json::from_str::<serde_json::Value>(&after).unwrap()["extension_record"].is_null()
    );
    if unsafe { libc::getuid() } != 0 {
        assert!(proxy
            .call::<_, _, ()>("RecoverOwned", &("missing", "resume"))
            .is_err());
    }
    let own_uid = unsafe { libc::getuid() };
    std::fs::write(
        dir.path().join("events.jsonl"),
        format!("{{\"uid\":{own_uid},\"action\":\"test\"}}\n{{\"uid\":999999,\"action\":\"foreign\"}}\n"),
    )
    .unwrap();
    let exported: String = proxy.call("ExportEvents", &()).unwrap();
    assert!(exported.contains("\"action\":\"test\""));
    assert!(!exported.contains("\"action\":\"foreign\""));
    // Immediate repeat export hits per-UID cooldown.
    assert!(proxy.call::<_, _, String>("ExportEvents", &()).is_err());
}
