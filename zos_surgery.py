#!/usr/bin/env python3
"""z/OS surgery for skim 5.9.0: async->sync rewrite (no tokio/mio), no
portable-pty/mimalloc/nix, libc-zos for mkfifo/killpg, lto off."""
import re, sys, os

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "skim")

def rd(p):
    with open(os.path.join(ROOT, p)) as f: return f.read()
def wr(p, s):
    with open(os.path.join(ROOT, p), "w") as f: f.write(s)
    print(f"patched {p}")

def sub(p, old, new, count=1, required=True):
    s = rd(p)
    if old not in s:
        if required: sys.exit(f"MISSING in {p}: {old[:80]!r}")
        return
    wr(p, s.replace(old, new, count))

# ---------------- Cargo.toml ----------------
s = rd("Cargo.toml")
s = s.replace('default = ["cli", "frizbee", "image", "listen"]',
              'default = ["cli", "frizbee"]')
s = s.replace('crossterm = { version = ">=0.0.0", features = ["event-stream", "use-dev-tty", "libc"] }',
              'crossterm = { version = ">=0.0.0", features = ["libc"] }')
for dep in ['mimalloc = { version = "0.1.48", features = ["v3"] }\n',
            'portable-pty = "0.9.0"\n',
            'nix = { version = "0.31.3", features = ["fs", "poll", "signal"] }\n',
            'tokio = { version = "1.52.3", features = ["macros", "net", "rt-multi-thread", "sync", "time", "tokio-macros"] }\n',
            'tokio-util = "0.7.18"\n']:
    if dep not in s: sys.exit(f"MISSING dep line: {dep!r}")
    s = s.replace(dep, '')
s = s.replace("""[profile.release]
lto = true
codegen-units = 1
opt-level = 2
strip = true""",
"""[profile.release]
lto = false
codegen-units = 16
opt-level = 2
strip = false

# --- z/OS cross-compilation (zopen skimport) ---
# tokio requires mio/epoll which z/OS does not have -> the async event loop
# is rewritten synchronously. No PTY API for Rust on z/OS -> plain preview.
# libc/crossterm/tempfile come from the z/OS crate overlays on the LoP
# build machine (~/rust_overlays).
[patch.crates-io]
libc = { path = "/home/Harithamma-D/rust_overlays/libc-zos" }
crossterm = { path = "/home/Harithamma-D/rust_overlays/crossterm-zos" }
tempfile = { path = "/home/Harithamma-D/rust_overlays/tempfile-zos" }""")
wr("Cargo.toml", s); print("patched Cargo.toml")

# ---------------- src/lib.rs ----------------
sub("src/lib.rs",
"""#[global_allocator]
static GLOBAL_ALLOCATOR: mimalloc::MiMalloc = mimalloc::MiMalloc;

""", "")

# ---------------- src/tui/backend.rs ----------------
p = "src/tui/backend.rs"
sub(p, """use tokio::sync::mpsc::{Receiver, Sender, channel};
use tokio::task::JoinHandle;
use tokio_util::sync::CancellationToken;""",
"""use std::sync::mpsc::{Receiver, Sender, channel};
use std::sync::Arc;
use std::sync::atomic::{AtomicBool, Ordering};
use std::thread::JoinHandle;""")
sub(p, "    /// Background task handle for event polling\n    pub task: Option<JoinHandle<()>>,",
       "    /// Background thread handle for event polling\n    pub task: Option<JoinHandle<()>>,")
sub(p, "    /// Token for cancelling background tasks\n    pub cancellation_token: CancellationToken,",
       "    /// Flag for cancelling background threads\n    pub cancellation_token: Arc<AtomicBool>,")
sub(p, "        let event_channel = channel(1024 * 1024);",
       "        let event_channel = channel();")
sub(p, "            cancellation_token: CancellationToken::default(),",
       "            cancellation_token: Arc::new(AtomicBool::new(false)),")
# stop_and_join
sub(p, """    pub fn stop_and_join(&mut self) {
        self.cancel();
        if let Some(task) = self.task.take() {
            // We are on a synchronous call stack nested inside the async event
            // loop. `block_in_place` moves this worker off the async pool so we
            // can block on the task's completion without starving the runtime.
            let _ = tokio::task::block_in_place(|| tokio::runtime::Handle::current().block_on(task));
        }
    }""",
"""    pub fn stop_and_join(&mut self) {
        self.cancel();
        if let Some(task) = self.task.take() {
            let _ = task.join();
        }
    }""")
# start(): replace the whole async spawn block
sub(p, """        self.cancellation_token = CancellationToken::new();
        let cancellation_token_clone = self.cancellation_token.clone();
        self.task = Some(tokio::spawn(async move {
            let mut reader = crossterm::event::EventStream::new();
            let mut tick_interval = tokio::time::interval(tick_delay);
            loop {
                let tick_delay = tick_interval.tick();
                let crossterm_event = reader.next().fuse();
                tokio::select! {
                    () = cancellation_token_clone.cancelled() => {
                        break;
                    }
                    maybe_event = crossterm_event => {
                      match maybe_event {
                        Some(Ok(crossterm::event::Event::Key(key))) => {
                          if key.kind == KeyEventKind::Press {
                            _ = event_tx_clone.try_send(Event::Key(key));
                          }
                        }
                        Some(Ok(crossterm::event::Event::Paste(text))) => {
                          _ = event_tx_clone.try_send(Event::Paste(text));
                        }
                        Some(Ok(crossterm::event::Event::Mouse(mouse))) => {
                          _ = event_tx_clone.try_send(Event::Mouse(mouse));
                        }
                        Some(Ok(crossterm::event::Event::Resize(cols, rows))) => {
                          _ = event_tx_clone.try_send(Event::Resize(cols, rows));
                          _ = event_tx_clone.try_send(Event::Render);
                        }
                        Some(Err(e)) => {
                          _ = event_tx_clone.try_send(Event::Error(e.to_string()));
                        }
                        None | Some(Ok(_)) => {},
                      }
                    },
                    _ = tick_delay => {
                        _ = event_tx_clone.try_send(Event::Heartbeat);
                    },
                }
            }
        }));""",
"""        self.cancellation_token = Arc::new(AtomicBool::new(false));
        let cancellation_token_clone = self.cancellation_token.clone();
        self.task = Some(std::thread::spawn(move || loop {
            if cancellation_token_clone.load(Ordering::Relaxed) {
                break;
            }
            match crossterm::event::poll(tick_delay) {
                Ok(true) => match crossterm::event::read() {
                    Ok(crossterm::event::Event::Key(key)) => {
                        if key.kind == KeyEventKind::Press {
                            _ = event_tx_clone.try_send(Event::Key(key));
                        }
                    }
                    Ok(crossterm::event::Event::Paste(text)) => {
                        _ = event_tx_clone.try_send(Event::Paste(text));
                    }
                    Ok(crossterm::event::Event::Mouse(mouse)) => {
                        _ = event_tx_clone.try_send(Event::Mouse(mouse));
                    }
                    Ok(crossterm::event::Event::Resize(cols, rows)) => {
                        _ = event_tx_clone.try_send(Event::Resize(cols, rows));
                        _ = event_tx_clone.try_send(Event::Render);
                    }
                    Ok(_) => {}
                    Err(e) => {
                        _ = event_tx_clone.try_send(Event::Error(e.to_string()));
                    }
                },
                Ok(false) => {
                    _ = event_tx_clone.try_send(Event::Heartbeat);
                }
                Err(e) => {
                    _ = event_tx_clone.try_send(Event::Error(e.to_string()));
                }
            }
        }));""")
# next(): sync
sub(p, """    pub async fn next(&mut self) -> Option<Event> {
        self.event_rx.recv().await
    }""",
"""    pub fn next(&mut self) -> Option<Event> {
        self.event_rx.recv().ok()
    }""")
# unused futures imports now
sub(p, "use futures::{FutureExt as _, StreamExt as _};\n", "", required=False)
print("patched src/tui/backend.rs")

# ---------------- src/skim.rs ----------------
p = "src/skim.rs"
sub(p, """use tokio::runtime::Handle;
use tokio::select;
use tokio::task::block_in_place;""", "")
sub(p, "type RemoteStream = interprocess::local_socket::tokio::Stream;\n", "")
s = rd(p)
s = re.sub(r"    matcher_interval: Option<tokio::time::Interval>,\n", "", s)
s = s.replace("""    #[cfg(feature = "listen")]
    listener: Option<interprocess::local_socket::tokio::Listener>,
""", "")
wr(p, s)
# run_with: sync
sub(p, """        if skim.should_enter() {
            skim.init_tui()?;
            let task = async {
                skim.enter().await?;
                skim.run().await?;
                eyre::Ok(())
            };

            if let Ok(handle) = Handle::try_current() {
                block_in_place(|| handle.block_on(task))?;
            } else {
                let rt = tokio::runtime::Runtime::new()?;
                rt.block_on(task)?;
            }
        } else {""",
"""        if skim.should_enter() {
            skim.init_tui()?;
            skim.enter()?;
            skim.run()?;
        } else {""")
# enter(): drop async
sub(p, "    pub async fn enter(&mut self) -> Result<()> {",
       "    pub fn enter(&mut self) -> Result<()> {")
# event_sender type
sub(p, "    pub fn event_sender(&self) -> tokio::sync::mpsc::Sender<Event> {",
       "    pub fn event_sender(&self) -> std::sync::mpsc::Sender<Event> {")
# tick(): full rewrite
s = rd(p)
start = s.index("    pub async fn tick(&mut self) -> Result<bool> {")
end = s.index("        Ok(self.app.should_quit)\n    }", start) + len("        Ok(self.app.should_quit)\n    }")
new_tick = """    pub fn tick(&mut self) -> Result<bool> {
        self.fire_start_event();
        let timeout = Duration::from_millis(10);
        let event = self
            .tui
            .as_mut()
            .expect("TUI should be initialized before the event loop can start")
            .event_rx
            .recv_timeout(timeout);
        match event {
            Ok(evt) => {
                if let Event::Key(k) = &evt {
                    self.final_key.clone_from(k);
                } else {
                    self.final_event = evt.clone();
                }

                // Handle reload event separately
                if let Event::Reload(new_cmd) = &evt {
                    self.handle_reload(&new_cmd.clone());
                } else {
                    self.app.handle_event(self.tui.as_mut().expect("TUI should be initialized before handling events"), &evt)?;
                }

                if let Some(action) = self.app.final_action.take() {
                    self.final_event = Event::Action(action);
                }

                // Check reader status and update
                self.check_reader();
            }
            Err(std::sync::mpsc::RecvTimeoutError::Timeout) => {
                // 10ms matcher pacing tick (was tokio interval + Notify).
                if self.app.pending_matcher_restart {
                    self.app.restart_matcher(true);
                } else {
                    self.app.restart_matcher(false);
                }
                self.try_flush_render();
            }
            Err(std::sync::mpsc::RecvTimeoutError::Disconnected) => {
                eyre::bail!("Could not acquire next event");
            }
        }

        Ok(self.app.should_quit)
    }"""
s = s[:start] + new_tick + s[end:]
wr(p, s)
# run(): sync
sub(p, """    pub async fn run(&mut self) -> Result<()> {
        self.matcher_interval = Some(tokio::time::interval(Duration::from_millis(10)));
        trace!("Starting event loop");
        loop {
            if self.tick().await? {
                break Ok(());
            }
        }
    }""",
"""    pub fn run(&mut self) -> Result<()> {
        trace!("Starting event loop");
        loop {
            if self.tick()? {
                break Ok(());
            }
        }
    }""")
# run_until: std thread + futures executor
sub(p, """    pub async fn run_until<F: Future + 'static>(mut self, user_task: F) -> Result<SkimOutput> {
        let local = tokio::task::LocalSet::new();
        local
            .run_until(async {
                let handle = tokio::task::spawn_local(async move {
                    self.run().await?;
                    Ok(self.output())
                });
                tokio::task::spawn_local(user_task);
                handle.await?
            })
            .await
    }""",
"""    pub fn run_until<F: Future + 'static>(mut self, user_task: F) -> Result<SkimOutput> {
        // z/OS: no tokio runtime; run the event loop on a std thread and
        // drive the user future with the futures crate executor.
        let (tx, rx) = std::sync::mpsc::channel();
        std::thread::spawn(move || {
            let res = self.run().map(|_| self.output());
            let _ = tx.send(res);
        });
        futures::executor::block_on(user_task);
        rx.recv().map_err(|_| eyre::eyre!("event loop thread panicked"))?
    }""")
print("patched src/skim.rs")

# ---------------- src/item.rs ----------------
p = "src/item.rs"
sub(p, "use tokio::sync::Notify;",
"""// z/OS: tokio is unavailable; the item-available wake-up was only a
// latency optimization on top of the 10ms matcher tick, so a no-op stub
// preserves the API surface used by the (synchronous) event loop.
struct Notify;
impl Notify {
    fn notify_one(&self) {}
}""")
print("patched src/item.rs")

# ---------------- src/tui/actions.rs ----------------
sub("src/tui/actions.rs",
    "        tokio::task::block_in_place(|| tokio::runtime::Handle::current().block_on(fut))",
    "        futures::executor::block_on(fut)")
print("patched src/tui/actions.rs")

# ---------------- src/popup/mod.rs ----------------
p = "src/popup/mod.rs"
sub(p, """use nix::sys::stat::Mode;
use nix::unistd::mkfifo;""", "")
sub(p, """        mkfifo(stdin_path_str, Mode::S_IRUSR | Mode::S_IWUSR)
            .unwrap_or_else(|e| panic!("Failed to create fifo {}: {}", tmp_stdin.display(), e));""",
"""        // z/OS: libc mkfifo via the libc-zos overlay
        let cpath = std::ffi::CString::new(stdin_path_str)
            .unwrap_or_else(|e| panic!("Failed to convert stdin path: {e}"));
        if unsafe { libc::mkfifo(cpath.as_ptr(), 0o600) } != 0 {
            panic!("Failed to create fifo {}: {}", tmp_stdin.display(), std::io::Error::last_os_error());
        }""")
print("patched src/popup/mod.rs")

# ---------------- src/tui/preview.rs ----------------
p = "src/tui/preview.rs"
sub(p, "use portable_pty::{PtyPair, PtySize, native_pty_system};\n", "")
s = rd(p)
s = s.replace("    pty: Option<PtyPair>,\n    pty_child: Option<Box<dyn portable_pty::Child + Send + Sync>>,\n", "")
wr(p, s)
# init_pty function removal: find and remove
s = rd(p)
m = re.search(r"    fn init_pty\(&mut self\) \{.*?\n    \}\n", s, flags=re.S)
if m:
    s = s[:m.start()] + s[m.end():]
    wr(p, s)
# pty branch in spawn(): remove the `if let Some(pty) = self.pty.take() { ... } else {` wrapper
s = rd(p)
start = s.index("        if let Some(pty) = self.pty.take() {")
# find matching else { ... } - the plain path is the else branch; capture from start to end of else block
tail = s[start:]
# locate the "        } else {" that closes the pty branch (same indent level)
idx = tail.index("\n        } else {", 0)
plain_start = idx + len("\n        } else {")
# find end of the else block: next "\n        }" at same level after plain_start
end_idx = tail.index("\n        }", plain_start)
plain_body = tail[plain_start:end_idx]
s = s[:start] + plain_body + tail[end_idx + len("\n        }"):]
wr(p, s)
# linux-only pty init in constructor
sub(p, """        #[cfg(target_os = "linux")]
        if options.preview_window.pty {
            res.init_pty();
        }
""", "", required=False)
# killpg via libc-zos
sub(p, """    #[cfg(unix)]
    if let Ok(process_group) = i32::try_from(child.id()) {
        use nix::sys::signal::{Signal, killpg};
        use nix::unistd::Pid;

        let _ = killpg(Pid::from_raw(process_group), Signal::SIGKILL);
    }""",
"""    #[cfg(all(unix, not(target_os = "zos")))]
    if let Ok(process_group) = i32::try_from(child.id()) {
        let _ = unsafe { libc::killpg(process_group, libc::SIGKILL) };
    }
    #[cfg(target_os = "zos")]
    {
        // z/OS has no process groups; kill the child directly
        let _ = child.kill();
    }""")
# process_group(0) not available on z/OS
sub(p, """            #[cfg(unix)]
            {
                use std::os::unix::process::CommandExt as _;
                shell_cmd.process_group(0);
            }""",
"""            #[cfg(all(unix, not(target_os = "zos")))]
            {
                use std::os::unix::process::CommandExt as _;
                shell_cmd.process_group(0);
            }""")
print("patched src/tui/preview.rs")

print("\nALL SURGERY APPLIED")
