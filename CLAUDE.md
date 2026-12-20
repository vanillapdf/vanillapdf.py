# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

VanillaPDF Python Bindings - Python wrapper around the [Vanilla.PDF](https://github.com/vanillapdf/vanillapdf) C++17 library for creating, editing, and signing PDF documents.

## Build Commands

```bash
# Install in editable mode (development)
pip install -e .

# Install with test dependencies
pip install -e .[test]

# Run tests
pytest tests/

# Build wheel for distribution
pip install build
python -m build --wheel
```

After bumping `VCPKG_GIT_TAG`, a reused local `build/` can fail to configure
with `document schema version N is not supported by this version of vcpkg`:
vcpkg only bootstraps its executable when it is missing, so the old binary
stays next to the new scripts. Delete `build/vcpkg/vcpkg[.exe]` (or `build/`)
and rebuild. CI is unaffected (fresh checkout every run).

### Platform-Specific Setup

**Windows:**
```bash
python -m venv venv
venv\Scripts\activate
pip install -e .
```

**Linux:**
```bash
sudo apt install -y build-essential cmake ninja-build python3-dev git curl unzip pkg-config
python3 -m venv venv
source venv/bin/activate
pip install -e .
```

## Architecture

### Layer Structure

```
vanillapdf (Python package)
    ├── Document, Buffer classes (src/vanillapdf/*.py)
    └── _vanillapdf (C extension module)
            └── vanillapdf C++ library (via vcpkg)
```

### Python API (`src/vanillapdf/`)

- **Document** - Open, save, and manage PDF documents
- **Buffer** - In-memory data buffer for PDF operations

Both classes support context managers and require explicit `close()` or `with` statements for resource cleanup.

### C Extension (`src/vanillapdf_native/`)

The `_vanillapdf` module bridges Python to the C++ library. Sources are **C++**
(`.cpp`) and organized to mirror the upstream C API layout — one file per object
type in subdirectories:

- `vanillapdfmodule.cpp` - Module definition + method table
- `common.cpp/.h` - Shared infrastructure: capsule helpers (`capsule_new`,
  `capsule_release`, `capsule_cast<T>` returning a `HandleRef<T>` that holds a
  reference for the call), `raise_last_error` + the `PdfError` exception,
  `ScopeGuard`, `py_malloc<T>`, `narrow_unsigned<T>`
- `utils/` - buffer, errors, logging, library_info, license_info
- `syntax/` - object (+ `object_cast<T>` helper), file, and one file per object
  type (integer_object, boolean_object, string_object, ...)
- `semantics/` - document (and higher-level PDF constructs)

Includes are resolved from the native source root (e.g. `#include
"syntax/object.h"`), configured via `target_include_directories` in CMake.
Native library handles are wrapped as PyCapsule objects; every syntax object is
exposed as a single `"VanillaPDF.Object"` capsule, with typed accessors
converting to concrete handles internally via `X_FromObject`.

See [`docs/STYLE.md`](docs/STYLE.md) for the coding conventions (casts, error
handling, handles/memory, Python wrappers).

### Build System

- **CMake** with **scikit-build-core** for Python packaging
- **vcpkg** manages C++ dependencies, fetched via CMake `FetchContent` (no submodule)
- The vanillapdf C++ library itself is also fetched via `FetchContent` (pinned tag in `CMakeLists.txt`)
- Static linking by default; dynamic linking available via `BUILD_SHARED_LIBS`

### Key Files

| File | Purpose |
|------|---------|
| `CMakeLists.txt` | Build configuration, defines `_vanillapdf` module, pins vcpkg + vanillapdf versions |
| `pyproject.toml` | Python packaging, scikit-build-core config |
| `vcpkg.json` | Declares the C++ dependencies this project needs from vcpkg |

## Testing

Test files in `tests/` use `assets/pdf-test.pdf` for document operations:

```bash
pytest tests/                    # Run all tests
pytest tests/test_document.py    # Run single test file
pytest tests/ -v                 # Verbose output
```

### Zero tolerance for flakiness

Flaky tests are treated as **bugs, not noise**. This project must not ship any
non-deterministic test behaviour.

- **Never assume a re-run fixes a failure.** A test that fails then passes on
  re-run is a defect to be root-caused immediately — inspect logs, error
  messages, crash dumps, allocator diagnostics, whatever it takes. Do not
  proceed until the cause is understood and eliminated.
- **Debug immediately and empirically.** Reproduce in a loop, bisect the
  trigger (isolate operations/tests, vary one factor at a time), and prove the
  fix by hammering the previously-failing case many times (dozens of runs).
- **Fix the trigger, don't mask it.** Removing the actual cause (see below) is a
  fix; loosening an assertion or retrying is masking and is not acceptable.
- **A test that cannot decide the question does not belong in the suite.** If a
  property has no reliable observation, leave it to code review rather than
  encode a guess. Timing as synchronisation — `sleep` and then sample, or a
  spinner thread expected to advance — is weak design: it measures how the OS
  scheduled threads in one window, so it fails on a loaded runner and can pass
  while the property is broken. A GIL-release test built that way was removed
  for exactly that: it false-failed on a `macos-15-intel` nightly, and measured
  locally it also passes when the GIL is held for the entire call (CPython
  forces a handoff at the first bytecode boundary after the call, worth hundreds
  of thousands of iterations to the other thread). GIL release itself is
  unconditional (`GilRelease` in `common.h`); what can regress is a call site
  forgetting `without_gil`, which `scripts/check_gil_release.py` catches
  statically (every native call must release the GIL; CI runs it in `lint.yml`).

Native logging must never reach stdout (root-caused native bug, fixed at the
binding boundary). The native library defaults to an **stdout log sink at INFO**.
When stdout (fd 1) is redirected onto a file and juggled with `dup2` (exactly
what pytest's `--capture=fd` does to its capture buffer), the sink's
stale/aliased handle intermittently writes **log text into the PDF the library
is saving**, clobbering the trailer — the file on disk is genuinely corrupt and
the parser correctly rejects it (`PARSE_EXCEPTION`). It is not a parser race and
not a PyMem/bindings issue. Isolated in pure C (no Python) in
`repro/logging_fd_capture_parse_bug.c` (see `repro/README.md`).

**Fix (in the bindings):** `PyInit__vanillapdf` calls `install_native_logging()`
(`utils/logging.cpp`), which replaces the default stdout sink with a
**discarding** callback sink — so spdlog never writes to stdout. Do not restore
a stdout sink.

The sink is a no-op that never touches the Python C-API. Routing native logs
into Python's `logging` (the earlier design) re-enters Python — needs the GIL —
synchronously from inside the native log path, while the native logger holds its
own mutex; once native calls release the GIL for parallelism (`without_gil` in
`common.h`, #40) that dead-locks against a thread holding the GIL while blocked
on that mutex. So native logs are **silent by default**; callers opt into a real
destination with `Logging.set_rotating_file()` — the native rotating-file sink,
streamed to disk (scales to heavy debug output) and entirely native (no GIL, no
dead-lock). The underlying stdout-sink default should also be fixed in the native
library (don't emit to stdout implicitly).

### Linting

Ruff enforces style/quality (config in `pyproject.toml`, incl. `SIM117`
multiple-with-statements). Run `ruff check .`; CI runs it in `lint.yml`.

### Type checking

The Python layer is checked under **pyright `strict`** (config in
`pyproject.toml`; CI runs it in `lint.yml`). The native `_vanillapdf` extension
is typed by a generated stub, `src/vanillapdf/_vanillapdf.pyi`, which gives each
native handle a distinct marker type so a mismatched handle is a static error.
**Do not hand-edit the stub** — after changing the native surface, regenerate it:

```bash
python scripts/generate_native_stub.py            # rewrite the stub
python scripts/generate_native_stub.py --check     # verify it is in sync
```

See [`docs/STYLE.md`](docs/STYLE.md) for the `Handle[H]` / `_handle_of` typing
conventions in the wrappers.

**Never silence the type checker** — no `# type: ignore`, no `# pyright:
ignore`, no `cast()` to get around an error, anywhere in the repo (library,
tests, scripts, `stress/`). Suppressing is a hack that hides the real problem.
Fix the type instead: annotate with the actual type (e.g. `Catalog`, not
`object`), narrow it, or restructure the code so the checker can follow it.

## CI/CD

- **sanity-check.yml** - Runs on push/PR to main; builds and tests on Ubuntu, Windows, macOS
- **release.yml** - Manual dispatch; builds one stable-ABI (`cp311-abi3`) wheel per platform, tests it on Python 3.11-3.15, and publishes to PyPI
