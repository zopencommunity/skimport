# skimport patches

## zos.patch
Applied to the skim v5.9.0 source for z/OS cross-compilation:

1. **Async -> sync rewrite** (tokio requires mio/epoll, no z/OS support):
   - `src/tui/backend.rs`: event reader is a std::thread running
     crossterm::event::poll/read; tokio mpsc -> crossbeam-channel;
     CancellationToken -> Arc<AtomicBool>
   - `src/skim.rs`: run_with/enter/run/tick are synchronous;
     recv_timeout(10ms) replaces the tokio::select! event loop;
     run_until drives the user future on a std thread with the
     futures executor (event loop holds non-Send Rc state)
   - `src/item.rs`: tokio Notify -> no-op stub (was a latency
     optimization only; the 10ms matcher tick covers it)
   - `src/tui/actions.rs`: block_in_place -> futures::executor::block_on
2. **Dependency removals**: tokio, tokio-util, mio/signal-hook (via
   crossterm), portable-pty (no z/OS PTY API; preview commands run
   through plain pipes — upstream only enables the PTY path on Linux
   anyway), mimalloc (system allocator), nix (replaced with libc-zos
   calls: mkfifo in popup, killpg, poll-based cursor position query)
3. **crossterm**: full z/OS port via the `libc` feature path +
   poll()-based event source (see crossterm-zos overlay)
4. **Features**: `image` and `listen` (interprocess/tokio) off
5. **[profile.release] lto = false** (final link is the z/OS binder)

## smoke_test.sh (not a patch)
Non-interactive filter-mode test: `sk --filter 'ap'` over a fixed item
list must output the two matching lines.

## Overlay dependencies (on LoP, ~/rust_overlays/)
- **libc-zos** — z/OS libc bindings (poll, termios, ioctl, mkfifo, killpg)
- **crossterm-zos** (v0.29.0) — full crossterm port: libc feature path,
  libc::poll() event source, resize detection by size polling (no SIGWINCH)
- **tempfile-zos** — stub + tempdir()
- **time-zos** (v0.3.55) — nightly feature gates (integer_sign_cast,
  unsigned_is_multiple_of, inherent_str_constructors)
- **frizbee-zos** (v0.13.0) — let_chains feature gates
- **ratatui-core-zos** (v0.1.2) — const_vec_string_slice feature gate
- **ratatui-widgets-zos** (v0.3.2) — const_vec_string_slice, let_chains
