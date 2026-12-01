# Running exe on Windows

This change is not part of nodes 1.7, 2.2, 3.6, or 3.7. It is here because `std::fs::rename` on the current GitHub Windows runners can replace a running exe. The old code treated a failed rename as "the file is in use". That failure no longer happens, so the in-use path never ran.

`in_use` asks for an exclusive write open. On Windows, error 32 or 33 means the file is open. On Linux the function is hard-coded `false`, so this branch does not run there. The five tests in `crates/broadsword/tests/buildsrc.rs` are `#[cfg(windows)]`. There is no Linux test of this branch.

## What Windows CI showed

`build-test` on `669a828` failed before any test ran: `pub(crate) use kept::in_use` cannot re-export a `pub(super)` function (`E0364`). `in_use` is now `pub(crate)`.

On `bff6379`, two Windows `build-test` runs both passed:

- `buildsrc`: **60 passed, 0 failed** in both. All five kept-exe tests passed in both, including `a_kept_copy_in_use_is_left_marked_stale_and_refreshed_by_the_next_main_build`.
- `tests/install.rs`: **7 passed, 0 failed** in both. `a_running_copy_is_renamed_aside_and_cleaned_up_by_a_later_install` passed in both.

Runs: https://github.com/Ryvexuz/Broadsword/actions/runs/46741262694/job/142978756464 and https://github.com/Ryvexuz/Broadsword/actions/runs/46741278399/job/142978817349.

Earlier, on procedural `e3234d2` (kept-exe check only, install rename-aside not yet present), `buildsrc` was 60 passed and 0 failed, and `tests/install.rs` was 6 passed and 1 failed (`old.len() == 0`).

## Not validated

- Linux does not exercise `in_use`. There is no Linux test of this branch.
- The five kept-exe tests were not edited.
- This machine's Rust 1.83 cannot compile Broadsword (`File::try_lock` is newer). The numbers above are the CI runner's.
