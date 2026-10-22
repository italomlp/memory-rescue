use memory_rescue::{
    daemon::{Shared, State},
    policy::{Mode, Policy},
    store::Saved,
};
use std::{
    collections::{BTreeMap, BTreeSet, VecDeque},
    sync::{mpsc, Mutex},
};
fn fixture(dir: std::path::PathBuf) -> Shared {
    Shared {
        state: Mutex::new(State {
            saved: Saved::default(),
            apps: BTreeMap::new(),
            policies: BTreeMap::new(),
            host_policy: Policy::default(),
            last_auto_action: None,
            sample: None,
            active: BTreeSet::from([1000]),
            errors: vec![],
            busy: BTreeSet::new(),
            incidents: BTreeSet::new(),
            last_resume: BTreeMap::new(),
            quit_at: BTreeMap::new(),
            events: VecDeque::new(),
        }),
        io: Mutex::new(()),
        dir,
        tx: mpsc::sync_channel(8).0,
        reclaim: mpsc::sync_channel(1).0,
        native: mpsc::sync_channel(1).0,
        logger: mpsc::sync_channel(1).0,
    }
}
#[test]
fn quit_disables_automation_persistently_and_rejects_pending_actions() {
    let dir = tempfile::tempdir().unwrap();
    let sh = fixture(dir.path().into());
    {
        let mut s = sh.state.lock().unwrap();
        s.saved.users.entry(1000).or_default().mode = Mode::Emergency;
        s.busy.insert("pending".into());
    }
    assert!(sh.prepare_quit(1000).is_err());
    assert_eq!(
        sh.state.lock().unwrap().saved.users[&1000].mode,
        Mode::Observe
    );
    sh.state.lock().unwrap().busy.clear();
    assert!(sh.prepare_quit(1000).is_ok());
    assert_eq!(
        memory_rescue::store::Store::open(dir.path())
            .unwrap()
            .saved
            .users[&1000]
            .mode,
        Mode::Observe
    );
    assert!(sh.prepare_quit(1001).is_err());
}

#[test]
fn quit_cannot_abandon_owned_pauses_but_does_not_stop_other_users() {
    let dir = tempfile::tempdir().unwrap();
    let sh = fixture(dir.path().into());
    let app: memory_rescue::platform::Application=serde_json::from_value(serde_json::json!({"id":"1000:1","unit":"app-test.scope","label":"test","uid":1000,"relative":"unused","inode":1,"memory":1,"anon":1,"swap":0,"growth":0,"frozen":true,"owned":true,"eligible":true,"reason":"","members":[]})).unwrap();
    {
        let mut s = sh.state.lock().unwrap();
        s.saved.paused.insert(app.id.clone(), app);
        s.saved.users.entry(1001).or_default().mode = Mode::Emergency;
    }
    assert!(sh.prepare_quit(1000).is_err());
    assert_eq!(sh.state.lock().unwrap().saved.paused.len(), 1);
    assert_eq!(
        sh.state.lock().unwrap().saved.users[&1001].mode,
        Mode::Emergency
    );
}
