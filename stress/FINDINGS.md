# Stress harness findings (2026-10-26)

First runs of `stress/run.py` (22 scenarios, `--scale 0.2`, Windows, Python
3.13, built from `feat/stress-harness` on top of PR #77). Of 8 initial
failures, 2 were harness bugs (fixed) and 6 trace to **5 native bugs** in
vanillapdf 2.3.0. None is in the binding layer: each is native code that the
bindings now reach concurrently (every call releases the GIL since #76).

Status: 16/22 scenarios pass. Every close()-during-call scenario passes on
this branch (PR #77). The 6 failures below are the native bugs.

Reproduce one scenario:

```bash
pip install -e .
python stress/run.py <scenario> --scale 0.2 --timeout 60
python stress/run.py --list
```

## 1. Weak-reference promotion race (use-after-free)

Scenarios: `close_document_during_page_traversal` (alternates `abort()` -
"Fatal Python error: Aborted", exit 3 - and access violation),
`close_parent_while_children_are_used` (heap corruption, 0xC0000374).

```cpp
// utils/unknown_interface.h - WeakReference<T>::GetReference
if (!IsActive()) { throw ...; }   // check
return Deferred<T>(m_ptr);         // AddRef - not atomic with the check

// utils/unknown_interface.cpp - IUnknown::Release
if (--m_ref_counter == 0) delete this;
```

Pages and objects reach their `File` through a `WeakReference`. Thread A passes
`IsActive()`; thread B drops the last reference (`close()`) and the File is
deleted; thread A then AddRefs freed memory (resurrection). Results: access
violation, a pure-virtual call on a half-destroyed object (`abort()`), or a
double delete (heap corruption).

Fix (native): promote like `std::weak_ptr::lock()` - increment the reference
count only if it is still non-zero, with a compare-and-swap on the count itself.
Deactivating the weak counter in the destructor is too late.

## 2. Dictionary iterator does not own its dictionary

Scenario: `close_dictionary_during_iteration` (access violation).

`DictionaryObject_GetIterator` (implementation/syntax/c_dictionary_object.cpp)
builds `DictionaryObject::Iterator(obj->begin(), obj->end())` from raw
`std::map` iterators without a reference to the dictionary. Releasing the
dictionary leaves the iterator dangling.

Fix (native): the iterator holds a `DictionaryObjectPtr`.

## 3. Iteration and compound operations bypass the object locks

Scenarios: `concurrent_dictionary_mutation`, `concurrent_page_appends` (access
violations).

- `DictionaryObject` and `MixedArrayObject` lock every single-element
  operation (`ACCESS_LOCK_GUARD(m_access_lock)`), but `begin()` / `end()` are
  unlocked inline header functions, and the iterators' `++` / `First()` /
  `Second()` / `IsValid()` (utils/base_iterator.h) never take the lock.
  Iterating while another thread inserts or erases follows invalidated
  iterators.
- `PageTree` (semantics/objects/page_tree.cpp): `Append` reads
  `kids->GetSize()`, `Insert` inserts, `UpdateKidsCount` range-iterates every
  kids array (`for (auto kid : kids)`), then `InvalidatePageCache` - with no
  lock across the sequence. Concurrent appends race on the size and iterate
  arrays being reallocated.

Fix (native): iteration takes the container lock, or detects concurrent
modification (a version counter that invalidates the iterator with an error
instead of crashing); `PageTree::Insert` / `Remove` / `Append` hold one lock
across the whole operation. The architecture notes call the library
thread-safe, but that currently covers single operations only.

## 4. A signing key holds the state of one signing session

Scenario: `shared_signing_key` (access violation).

Isolated with `probe_sign.py` variants (8 threads x 15 iterations, 3 runs each):
concurrent `open_bytes`, concurrent key loading, and concurrent signing with
**separate** keys all survive; only a **shared** key/settings crashes (3/3).

`ISigningKey` (utils/signing_key_interface.h) is a stateful sequence:
`SignInitialize` -> `SignUpdate` -> `SignFinal` -> `SignCleanup`, with the state in
the shared `PKCS12KeyImpl`. Two signatures with one key interleave it.

Fix (native): a per-sign session object, or a key-level lock held across the
whole sequence in the signer. At minimum, document that a key signs one
document at a time. Binding stopgap possible: a lock per `SigningKey` around
`Document.sign`.

## 5. The rotating-file log sink can only be set once

Found while fixing the "hang" below. A second `Logging.set_rotating_file()`
raises `PdfError: Logging_SetRotatingFileLogger: VANILLAPDF_ERROR_GENERAL
(logger with name 'file_logger' already exists)`:
`Logging_SetRotatingFileLogger` (implementation/utils/c_logging.cpp) calls
`spdlog::rotating_logger_mt("file_logger", ...)` with a fixed name, so a
process can never reconfigure the sink or move it to a new path.

Fix (native): `spdlog::drop("file_logger")` before creating the new logger.

## Harness bugs found and fixed

- `shared_document_reads` read page 0, which `Document.create` adds without a
  media box (`OBJECT_MISSING`). The fixture now gives it one. (Same root cause
  as `examples/inspect_pages.py` failing on `examples/create_document.py`
  output.)
- `logging_reconfigured_under_load` "hung": the reconfiguring thread raised
  (bug 5) before setting `stop`, so workers spun until the timeout. Stop events
  are now set in `finally`; the scenario sets the file sink once and calls
  `Logging.shutdown()` at the end (otherwise the open log file blocks deleting
  the scratch directory on Windows).

## Evidence for PR #77 (handle references)

Racing `File.initialize()` against `close()` (now scenario
`close_file_during_initialize`): `main` without #77 segfaults 3/3 runs within
300 rounds; with #77 it survived 5 x 300 rounds. `Document.save` racing
`close()` did not crash even on `main`: `Document::Save` copies its `File` into
a smart pointer (AddRef) at once, so whether a method is exposed depends on
native details - hence the systematic scenarios.

## Next steps

1. File native issues on vanillapdf for bugs 1-5 (draft for review first).
2. Finish the harness PR:
   - a known-failures list mapping each failing scenario to its issue, so CI
     stays green but fails on new problems;
   - `stress.yml` (Linux, Windows, macOS) and a run under the AddressSanitizer
     job (`sanitizers.yml`);
   - ruff cleanup (`ruff check stress`: line length, SIM117, B023).
3. Optional binding stopgap for bug 4 (per-key lock around `sign`).
