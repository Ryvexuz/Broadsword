# Consistency audit: summary for Lazlo

2 January 2027. **No code was changed.** Nothing was built, tested or deleted.

## What was done

Thirteen AI agents each read one part of Forge or Broadsword and looked for places where the same job is done in two or more ways. Three more reports covered comments. I then merged the overlapping findings, checked a sample against the code, and ranked the results.

- The agents reported **304** findings. Many were the same problem seen from different places, and they merge into **135 items**.
- I checked 107 specific claims. **94 were right (88%)**, 9 were partly right and 4 were wrong. The wrong ones were all about comments, and I removed them.
- **26 items are quick wins**: small, low risk and worth doing. Another 74 are medium-sized, of lower value or need a decision first, 24 are large, and 11 are best left as two versions on purpose.

## Look at these first

1. **Our nightly CI still installs the GPL version of FFmpeg** in two jobs, which breaks our own rule.
2. **The nightly CI uploads Pixar's Kitchen_set scene** as part of a build file, although its licence is limited and our own note says never to upload it. Broadsword's copy of the package list also gives it the wrong licence. I did not check who can download those files.
3. **Some AI code-review runs lack a safety step.** The reviewer is told to distrust marked text, but the marks are never added. One of these calls also sends its content without removing secrets first.

## The ten most valuable items

| | Problem | Recommendation |
|---:|---|---|
| 1 | GPL FFmpeg and Kitchen_set in nightly CI (U01) | Use only our approved FFmpeg, and keep Kitchen_set out of uploads. |
| 2 | Missing protection in some AI review runs (U132) | Use the safe prompt and the safe client we already have. |
| 3 | Forge and Broadsword have different package lists (U02) | Fix the wrong licence now, then keep one master list. |
| 4 | Two different lists of secrets to hide (U129) | Test both against one shared list. |
| 5 | More than 25 ways to save a file safely, some not safe (U10) | Write one good version and use it everywhere. |
| 6 | File-path safety checks that disagree (U11) | Put one strict set of checks in the shared base. |
| 7 | More than 26 home-made settings readers, some of which ignore typing mistakes (U14) | Use the shared reader, which reports the exact line. |
| 8 | 13 copies of the same publish-and-undo code (U12) | Move them to one shared version, one at a time. |
| 9 | Two Studio programs (U93) | Build new screens only in the newer one (`host/studio`), and move the rest over step by step. |
| 10 | Two game engines and two level editors (U102) | Keep the newer set and retire the older one as a planned project. |

Smaller faults also turned up along the way:

- Windows users who read Japanese, Korean or Traditional Chinese probably get the wrong letter shapes (U97).
- Map positions in western Norway and Svalbard use the wrong zone (U78).
- Two pipe-flow functions disagree at one exact value (U67).
- `broadsword test` runs only 33 of 83 Python test files (U131).

## Where two versions are right

Some pairs should stay. Often the in-house version is being compared with the borrowed one before we switch, as the replacement plan intends. Others do different jobs, or exist to check each other. 51 of the 135 items touch the replacement plan, and the full report says where.

## Comments

The agents flagged **272 comments** in our own code that could mislead someone, or an agent, into a bad shortcut:

| Type | Count |
|---|---:|
| Makes a shortcut sound normal | 39 |
| Skipped test with no issue link | 57 |
| Out of date or misleading | 176 |

Our own code has no real TODO or FIXME notes. The 369 lines with such markers are all in borrowed code and should be left alone. The bigger problem is comments that are no longer true. For example, one skipped test says CI runs it, but no CI job does. Several finished crates still call themselves empty skeletons, which may be why agents keep copying helpers instead of sharing them.

**Proposed comment policy, for your approval:**

- Delete notes about finished work and leftover thinking aloud.
- Rewrite comments that no longer match the code.
- Keep comments that explain why something is done.
- Require an issue link for every TODO, "temporary" note and skipped test.
- Have CI check this. Existing cases go on a list that can only get shorter, and only new ones are blocked. Borrowed code is exempt.

## What I recommend next

1. Fix the three urgent points above, and bring the secret lists into line.
2. Build the shared helpers for saving files, checking paths and reading settings. Much of the later work depends on them.
3. Work through the other quick wins, one crate at a time.
4. Plan the two big moves, Studio and the game engine, as separate projects.

**Decisions for you**

- Do you approve the comment policy and the CI check?
- Is `host/studio` the one to keep, and the newer game set?
- May the unused second copy of one renderer be deleted (about 3,770 lines, U49)? Nothing in the product uses it.

The full report is `SYNTHESIS.md` in this folder.
