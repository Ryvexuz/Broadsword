# Ready-to-publish project repos

Each Broadsword project is its own Git repository. This folder holds a copy that can be published when this session cannot create the GitHub repository itself. The copy does not replace the files in this repo. Nothing here was deleted from Broadsword's history.

## timeline

`timeline.bundle` is the headless timeline crate (roadmap node 1.8). It was made with `git subtree split -P projects/timeline`, which rewrites that directory to the root of new commits and keeps each commit's message and author. `main` is `890f98a777c89c7f169c8dada706b8927895892e`. Its parent chain is:

- `13a468a` — the original slice, the file bytes of Broadsword `5c99864` (merged as `75fc064`)
- `ad06989` — the waiver note in `README.md` and `docs/LIMITS.md`
- `890f98a` — that note no longer names a split commit id

`TICKS_PER_SECOND` is still `254_016_000_000`. `tests/fixtures/timeline_v1.tl` is still blob `792625b3c0bd97e6721fff1a11d9623dd3a85bfe`. The tip tree matches `projects/timeline` in this repo. `git log -- projects/timeline` here still shows `5c99864` and the later note commits. Nothing was deleted.

To publish:

```
git clone timeline.bundle timeline
cd timeline
git push -u <new-remote> main
```

`git clone` checks out `main` at `890f98a`. Creating the GitHub repository was not possible from this session: the available GitHub tools are read-only, and this agent does not open repositories. After it exists, and the checkout at `projects/timeline` is that repo, the node 1.8 evidence can add `commit:projects/timeline@890f98a`. Until then the tracked tree in this repo remains the working copy, and it is the same bytes.
