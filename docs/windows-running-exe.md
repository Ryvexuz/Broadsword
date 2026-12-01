# Running exe on Windows

This change is not part of nodes 1.7, 2.2, 3.6, or 3.7. It is here because `std::fs::rename` on the current GitHub Windows runners can replace a running exe. The old code treated a failed rename as "the file is in use". That failure no longer happens, so the in-use path never ran.

`in_use` asks for an exclusive write open. On Windows, error 32 or 33 means the file is open. On Linux the function is hard-coded `false`, so this branch does not run there. The five tests in `crates/broadsword/tests/buildsrc.rs` are `#[cfg(windows)]`. There is no Linux test of this branch.

## What a Windows run already showed

On procedural commit `e3234d2`, which had the kept-exe check and not yet the install rename-aside:

- `buildsrc`: 60 passed, 0 failed. That includes the five Windows-only kept-exe tests.
- `tests/install.rs`: 6 passed, 1 failed. `a_running_copy_is_renamed_aside_and_cleaned_up_by_a_later_install` saw `old.len() == 0`. The new `broadsword.exe` was already in place.

The install change renames an open `broadsword.exe` to `broadsword.old-<stamp>.exe` before the new file takes the name, and leaves an open leftover even when a delete would succeed. That install change has not been re-run on Windows.

`build-test` on `669a828` failed before any test ran: `pub(crate) use kept::in_use` cannot re-export a `pub(super)` function (`E0364`). `in_use` is now `pub(crate)`. This machine's Rust 1.83 cannot compile Broadsword (`File::try_lock` is newer), so that visibility fix was not compiled here. The CI runner's stable can.

## Not validated

- Linux does not exercise `in_use`.
- The install rename-aside has no Windows result yet.
- The five kept-exe tests were not edited.
