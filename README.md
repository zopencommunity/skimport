# skimport

zopen community port of [skim](https://github.com/lotabout/skim) — a
general-purpose fuzzy finder written in Rust (fzf alternative).

## Building

Cross-compiles the Rust code on a Linux on Power (LoP) build machine using
IBM's `s390x-ibm-zos` rustc toolchain, then links the binary natively on
z/OS with clang++.

```
zopen build -vv
```

## z/OS specifics

- **tokio removed**: mio/epoll has no z/OS support, so the async event
  loop is rewritten synchronously (std threads, crossbeam-channel) — see
  `patches/zos.patch`
- **crossterm**: full z/OS port (libc feature path + `libc::poll()`-based
  event source; resize detection by size polling instead of SIGWINCH)
- **no PTY API**: preview commands run through plain pipes (upstream only
  enables the PTY path on Linux anyway)
- `image` and `listen` (IPC socket) features disabled
- LTO off (final link is the z/OS binder)

## Usage

```
sk --version
ls | sk --filter 'pattern'   # non-interactive filter mode
vim $(sk)                     # interactive (requires a TTY)
```


## Environment configuration

All machine-specific configuration comes from environment variables —
nothing is hardcoded. Copy `lop-env.example` to `lop-env.local`
(gitignored) and fill in your site's values, or export them before
running `zopen build`:

| Variable | Purpose | Default |
|---|---|---|
| `LOP_HOST` | `user@host` of the LoP (Linux on Power) build machine | **none — required** |
| `LOP_CARGO` | cargo matching the cross rustc version (not latest) | **none — required** |
| `LOP_CARGO_HOME_BIN` | dir containing that cargo | **none — required** |
| `LOP_PYTHON` | z/OS python3 for binary-safe transfers | `python3` from PATH |
| `LOP_RUSTC` | IBM s390x-ibm-zos cross rustc | shared GSA install |
| `LOP_LLVM_BIN` | rustcross llvm tools (llvm-ar, llc) | shared GSA install |
| `ZOS_CLANG` / `ZOS_CLANGXX` | z/OS clang for the native link | `clang` / `clang++` from PATH¹ |
| `RUST_TARGET` | Rust target triple | `s390x-ibm-zos` |
| `RUST_OVERLAYS` | LoP crate-overlay directory (rewrites the `@RUST_OVERLAYS@` placeholder in `zos.patch`) | `$HOME/rust_overlays` |

¹ zopen-build resets PATH for the build environment, so an absolute path
in `lop-env.local` is usually needed.

deltaport additionally needs `LIBONIG_A` (zopen oniguruma's `libonig.a`).

See `lop-env.example` for a ready-to-copy template.
