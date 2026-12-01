# Ready-to-publish project repos

Each Broadsword project is its own Git repository. This folder holds a copy that can be published when this session cannot create the GitHub repository itself. The copy does not replace the files in this repo. Nothing here was deleted from Broadsword's history.

## timeline

`timeline.bundle` is the headless timeline crate (roadmap node 1.8). It was made with `git subtree split -P projects/timeline`, which rewrites that directory to the root of a new commit and keeps the commit message and author of the change that added it. The new commit is `13a468a783e04b8020e635b26ccae96c34d9dbe1`. The source commit in this repo is `5c99864` (merged as `75fc064`). The file bytes match `projects/timeline` at that commit, including `TICKS_PER_SECOND` (`254_016_000_000`) and `tests/fixtures/timeline_v1.tl` (blob `792625b3c0bd97e6721fff1a11d9623dd3a85bfe`).

Only one commit in this repo touches `projects/timeline`, so the split history is that one commit. `git log -- projects/timeline` in this repo still shows `5c99864`.

To publish:

```
git clone timeline.bundle timeline
cd timeline
git push -u <new-remote> main
```

`git clone` checks out `main` at `13a468a`. Creating the GitHub repository was not possible from this session: the available GitHub tools are read-only, and this agent does not open repositories. After it exists, point the node 1.8 row at `commit:projects/timeline@13a468a` once the checkout at `projects/timeline` is that repo. Until then the tracked tree in this repo remains the working copy, and it is the same bytes.
