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

