# Audit of Notes' mends and of Restore to another drive (28 December 2026)

Fresh eyes on `264325b4..d1ee2f6d` (kite-notes 1.1.10, `kitefiles/trash.py`). No product code was changed. Everything ran in a container without a network, with servers that are folders. The lines are those of d1ee2f6d. "Before": whether v2026.12.25 has the same fault (R: by reading, not run).

**Verdict: not yet.** The builder's own faults are mended and their tests hold; without passwords and page deletions no storm lost anything. A to F below lose what was written, or stop the sync for good; each has a small mend, and C and E were tried with it.

## Where it stands (28 December, 13:30: stopped, to go on with on another laptop)
Product code: last changed in 5b679635. After it only tests and words (49e050f3 and the commit of this section).

**The storm** (three computers, 25 s, everything at once, killed some 15 times)
| Code | Runs | |
|---|---|---|
| 4adff484 | 100 (seeds 800 to 899) | nothing wrong in any |
| 83876b58 | 100 (700 to 799) | nothing lost; one ended in an error of the program (the question that came too late), mended in 4adff484 |
| 5b679635 (one check more in `Aside.finish`, unused code gone) | 12 (950 to 961), without kills, one clock a day ahead | nothing wrong; **the hundred with kills has not been run on it** |

Every loss that was seen before is traced and mended, each with a test; none is open. (In seed 120 of an early series the pictures that were gone were taken for the same cause as in seed 125 and not traced by themselves; nothing like it came since.)

**Green on 5b679635:** `test_aside.py` (31; without a C compiler, so its two tests that end Notes at each step were passed over there).
**Green before it, not run on it:** `test_saving.py` and the real window, `tests/notes-ui/run.sh`, 124 checks (83876b58); the shell tests of Files, 495 (162bd984; nothing of kite-shell changed since).
**Not run on the new way of merging:** `KITE_CUTS=all`. It was begun three times and never came to its end; no result, good or bad. Only a few steps of each case have been, within the whole suite (last around 162bd984).
**Not run on the last commit:** all of `tests/test-notes.sh` in the container; the shell suite. **No result:** an older Notes as one of the three (`aBc`): the first try failed in the storm's own code, which is mended and has not been run since.

**Half done:** nothing in the product. Open: the runs above, a new audit of `aside.py`, `whose_password`/`united`/`join` and `_whole_again`, and the release's own version numbers (kite-notes is at 1.1.10, which never went out; kite-shell has the change of finding 14 and needs a bump).

**To run it elsewhere** (in the checkout; Docker or Podman):
```bash
tests/local/run.sh true                                     # makes the image kite-tests, some 1.8 GB, once
T=$(docker images --format '{{.Repository}}:{{.Tag}}' | grep kite-tests | head -1); mkdir -p ../keep
box() { docker run --rm --init --pids-limit 4096 --network none --memory 2500m -v "$PWD":/w:ro -v "$(realpath ../keep)":/keep -w /w -e KITE_KEEP=/keep "$@"; }
box -e KITE_SEED=1000 "$T" python3 -B tests/notes/crowd.py --runs 100 --jobs 3 25 pics,del,books,pw abc kill      # some 35 minutes
box -e KITE_CUTS=all "$T" python3 -B tests/notes/run.py test_ended_at_each      # and: battery, first_pull, test_e_what, test_a_ended
tests/local/run.sh tests/test-notes.sh; tests/notes-ui/run.sh OUT
```
`--init` is needed: without it the killed programs fill the container. An older Notes: `git archive v2026.12.25 packages/kite-notes`, unpacked in `../keep/old`, then `-e KITE_NOTES_OLD=/keep/old/packages/kite-notes/usr/lib/kite/notes`, flags `pics,books`, sides `aBc`, no `kill`.
A failure leaves its three repositories in `../keep/SEED`; `tests/notes/trace/` finds the commit: `gone.py /keep/SEED a NOTEBOOK PAGE ITEM`, `miss.py` (pages without a file), `trace.py` (which password seals an item in each commit). Nothing that is needed is only on this laptop.

## What was done about it (28 December, for a release of its own)
**Notes does not run `git merge` any more.** `kitenotes/aside.py` makes the merge beside the work tree: from git's three trees, file by file by its name, its own pages with `model.py`, the person's files among themselves with `git merge-tree`. The commit is whole in git before a file changes; the files are written in `.git/kite-notes-new`,
wait for the disk and get their names under git's own lock. Commits are made the same way (`Aside.commit`), from one look at the files. A, C, E, F and 8 had their causes in `git merge` and `git commit -- FILES`; the mends of `MERGE_HEAD`, half files and deletions (`end_merge`, `mend_files`, `_settle_deletions`) are gone with them.

| | What was done | Test (`tests/notes/`, fails without it) |
|---|---|---|
| A | Two passwords are seen before anything is written. The window asks once for the other computer's password and joins the two (`Notebook.join`): one password then, which knows the key of the other. Nothing is ever committed readable on the way | `test_aside.py`: `test_a_*` (three), one of them ended at each step |
| B | The settings say of which passwords they hold the key (their salts, `"salts"`). When neither computer's do, it asks for the former password as above, on whichever computer notices it; also when only a page was written | `test_b_*`, both ways round |
| C | Pages go by their names; there are no renames among notes. The person's own files are still followed when renamed | `test_c_*` |
| D | A sealed picture that one computer took away stays while the other one has written meanwhile. One that is added in the moment the password goes is opened in time (`open_rest`) | `test_d_*` |
| E | What is not committed is never touched. If the other computer changed the same file, it says which, and waits | `test_e_*`: ended at each step, and with the person at work |
| F | Notes never makes a MERGE_HEAD, so one is always the person's: it waits | `test_f_*` |
| 5, 6 | On opening, and after each pull, everything readable is sealed: items, pictures, PDFs, pages in no list, damaged ones kept aside. The old notebooks, too | `test_nothing_stays_readable_...` |
| 7 | The line wraps, a click shows it whole, the question has the notebook's name as the library shows it; the column keeps its 232 pixels | `notes-ui/drive_sync.py`, with pictures |
| 8 | The window waits only while files get their names: 0.1 s with 40 pages changed on both of 1,500, 0.35 s with all 1,500 changed there | `test_the_window_waits_for_moments_only` |
| 9 | "3 pictures or PDFs are not synced", and why | `test_pictures_that_the_repository_leaves_out_are_told` |
| 10 | The same item sealed by both is one; the copy of a text that lost has the same name on both computers | `test_a_text_sealed_anew_...`, `test_two_computers_that_merge_the_same_...` |
| 12, 13, 15 | The marks of the files decide, not their paths; the repository's attributes do not touch pages; the sentence is gone | `test_the_repositorys_attributes_...` |
| 14 | The next Restore of the same thing clears what a cut left there an hour ago; 61 emojis fit (kite-shell) | `test_put_back_after_a_cut_...` |
| 11 | Not done: that the branch has another name on the server cannot be told from a branch that nobody has sent yet | |

### What the auditor's storm found on the way
It is `tests/notes/crowd.py` now (three processes, killed with and without git, the way out of two passwords gone as a person would). Every loss was traced to its commit; each has its own test.
- The settings that win knew the middle password and not the first one, which the losing ones did: what each side knew is kept beside ("chains") until somebody with the key writes them anew.
- A page read before the new password was known was shown empty, and a copy of it could never be opened: the time of an item is part of what is sealed.
- A notebook deleted elsewhere and gone on with here came back without its pictures, or with one page: now whole, or not at all (`_whole_again`).
- A deletion, or a new notebook, that only git's index knew when Notes was ended: no later commit thought of it, and no merge began.
- A page was in the list and not in the commit, or deleted in the list and still a file: `git commit -- FILES` reads the files a second time. What the other computer had written on such a page was in no list any more.
- Pages without a list, left by a cut, were in the way of the same notebook from the server for ever.
- A page deleted while git merged went into a commit of its own, without the list that named it no more.
- git trusts the times in its index as far as they are older than the index, in seconds: a copy of it needs its time, too, or a file written twice in one second is not seen.
- A window with something to save wrote its former password's settings over the other computer's, when neither knew the other: every page was closed for good.
- `git add` of version 2.47 leaves out a file in a folder it does not know, without a word, when it stands beside two things to be excluded.

**Run:** a hundred storms in a row of three computers, everything at once, some 15 kills each: nothing lost, nothing that does not open (seeds 800 to 899; the hundred before had one question that came too late, and lost nothing).

**On the last code, on another laptop** (28 December, evening; seeds 1000 to 1099, with kills): 99 runs with nothing wrong. In seed 1059 a picture was gone on all three: a notebook deleted on one computer came back from another one as it was before the picture, while the third had written on the page with it. The page stayed, its picture's file had not changed there and went. Now a page that stays has what it shows (`Aside._pictures`, `test_a_page_that_stays_has_its_pictures`). `test_a_ended_at_each_step_of_a_pull_with_two_passwords` had looked at one step only; it looks at all of them now.

### The audit of the new merge (28 December, evening; on 715c9b73)
| | What | Done | Test |
|---|---|---|---|
| 1 | A readable picture came back into a notebook with a password when the other computer had copied its page meanwhile (new in 715c9b73) | git's history says whether that computer sealed the file (`Aside._sealed`), whichever page shows it now | `test_a_picture_that_was_sealed_there_is_shown_by_a_copy_here` |
| 2 | A page in the list without a file, or an id that is no text, ended every pull in an error (new in 715c9b73) | passed over | `test_odd_pages_do_not_stop_the_sync` |
| 3 | Ended while the files get their names, then `git gc`: the merge was gone, nothing was synced any more | a ref holds it for those moments (`refs/worktree/kite-notes/merge`); if it is gone all the same, it is made anew | `test_a_merge_that_was_cut_off_outlives_git_gc` |
| 4 | SHA-256 repositories: no commit | the length of git's names is asked for | `test_a_repository_with_long_names` |
| 5 | Undo of an eraser stroke deleted what had come in while the eraser was down, everywhere (old) | it belongs to what Undo goes back to | `test_what_comes_while_the_eraser_is_down_is_not_undone_with_it` |
| 6 | Deleted there just after its password was changed, open here: came back without its pictures | it comes back as it was when it last had the password it is open with (`Git.bring_back`) | `test_a_notebook_deleted_there_with_a_new_password_...` |
| 7 | An older Notes that changes the password of a notebook in which two passwords came together loses the keys of one | not mended: the release notes say so | |
| 8 | `.kite-notes-back-ID`, left by a cut, was committed | left out | `test_a_notebook_that_is_just_put_together_is_in_no_commit` |
| | git that cannot say what both had counted as "nothing" | the pull stops and says so | `test_git_that_cannot_say_what_both_had_is_no_empty_past` |

**The second look (on 1497038b)** found three more:

| | What | Done | Test |
|---|---|---|---|
| 11 | High, old: notes in a sub-folder of the repository (`Meine Notizen`, `Documents/notes`): new pages and notebooks stayed out of git, "Pushed" it said. git 2.47.3 passes over files it does not know when `add -A -- FOLDER` stands beside a path to be excluded; it depends on the path | the files are listed (`ls-files`) and added by name; what was left out goes with the first sync | `test_notes_in_a_folder_of_the_repository_are_committed`, `test_pages_that_an_older_notes_left_out_are_sent` |
| 12 | New: a merge counted as the sealing of a picture that computer never had: gone everywhere | only a commit of its own counts, and only for what was still shown after it | `test_a_merge_is_no_sealing` |
| 13 | New, low: odd `log.date` or `diff.orderFile` settings stopped such a merge | `rev-list` in place of `log` | |

**The third look (on 8a96bc3c), the storm and the histories:**

| | What | Done | Test |
|---|---|---|---|
| 14 | The storm, seed 2040: two computers sealed a picture under two names, one took its password off again; the page looked for the name that was gone, the other file was there | the name counts of which there is a file (`crypt.former_names`) | `test_a_picture_that_two_have_sealed_and_one_has_opened_again` |
| 15 | A picture that was deleted and sealed in one go came back readable when it had been copied there | sealed is what became an `.enc` of the same kind and length (`Aside._became`) | `test_a_picture_that_was_sealed_there_is_shown_by_a_copy_here` |
| 16 | A sealed picture that a restored older copy no longer has counted as sealed | it must be there now | `test_a_merge_is_no_sealing` |
| 17 | A file or link in a notebook's folder that became a folder stopped that notebook's commits | the old name is taken out first | `test_a_file_that_became_a_folder_is_committed` |
| 18 | The storm, seed 2048: a commit in the moment in which a notebook was deleted took its list and pages, and left its pictures in git for good | git looks again while nobody writes, as for a page (`Aside._torn`) | `test_a_notebook_that_is_deleted_while_git_looks_goes_whole` |
| 19 | The fourth look ("release it"): a pull read every sealed picture only to learn its length, 302 MB for 150 MB of them | git is asked for the lengths (`Aside._lengths`) | (measured) |
| 20 | The storm, seed 2090: a picture added after git had listed the files and before it read the page: the commit had the page without it (the next one has it, unless the notebook is deleted in that second) | the pictures are looked for once more after the pages | `test_a_commit_never_has_a_page_without_its_picture` |

Random histories with git's past modelled, whole notebooks put back older by hand among them: 4,500 without a fault. Known and
left: a readable picture still lies in a notebook with a password, one computer deletes it and another copies it in the same
moment (seeds 51349, 81232; it is in git's history). Lesson: a tool's silence is no proof. The tests had
notebooks only at the top of the repository; the check that found it asks the server for what is on the disk.

Open, all low: a notebook's folder that is moved while the other computer writes gives two with one id; 60,000 ignored files make each commit 0.3 s longer; a pull closes the text box in mid-typing (nothing typed is lost); a notebook that `.gitignore` names stops syncing without a word; the last stroke drawn on a page that is deleted elsewhere in that moment goes with it.

### Not covered
A real power cut, a stick (FAT, NTFS); a computer whose Notes is older than 1.1.10 makes its merges in the old way, so all of them should get it. Git's history keeps what was once readable. A server that is only a folder and is cut off itself keeps git's lock there.

## Findings
| | Severity | What a person sees | Before |
|---|---|---|---|
| A | **High** | Both have set a password, and Notes is ended in the middle of the pull that is refused: what the other computer wrote can never be opened again | other fault |
| B | **High** | A password is taken off and later another put on; what a computer that was away wrote with the first can never be opened | yes |
| C | **High** | Pages deleted and pages added: the sync stops for good, "... were changed on both computers", and nothing in Notes helps | R |
| D | **High** | A password taken off here while a page with a picture is copied, or the picture moved, there: the picture is gone on both | other fault |
| E | **High** | Uncommitted work of the person's own in the repository is gone when Notes is ended in a pull, and sometimes without that | yes |
| F | **High** | A merge the person has begun by hand after an accident of Notes is undone at the next start, with all that was resolved in it | new |
| 5 | Medium | What the other computer wrote before it had heard of the password stays readable on the disk, pictures for ever | R |
| 6 | Medium | A picture that was rubbed out, a page whose adding was cut off and a damaged page set aside stay readable when the notebook gets a password | yes |
| 7 | Medium | Two passwords: the way out does not fit in the line, and the notebook has another name there | new words |
| 8 | Medium | The window stands while git merges, when the person does more than write: 2.4 and 3.7 s with 60 pages | new |
| 9 | Medium | Pictures that the repository's `.gitignore` leaves out never arrive on the other computer, and the line says "Synced" | R |
| 10 | Low | After a password change a text written meanwhile is there twice (`_merge_items`, both seal it anew) | R |
| 11 | Low | The branch has another name on the server: "Up to date" for ever, nothing comes | R |
| 12 | Low | A notes folder reached by a link: the open page does not show what came until something is saved (`_files_changed` compares paths with `/link/...`) | R |
| 13 | Low | The person's `.gitattributes` for `*.json` wins over Notes' merge: `merge=union` leaves a damaged page, `-merge` stops the sync | R |
| 14 | Low | Restore: a computer switched off in the middle leaves the hidden `.NAME.kite-part-...` folder there for ever (`journal.clean` takes files only); a name of 61 emojis (244 bytes) cannot go back to another drive | new |
| 15 | Low | "some files has changes not committed in git" (`sync.py:234`) names no file, and is no English | yes |

### A. Half of a merge that was refused stays
`mend_files` leaves a page that was merged from both computers, "as it is whole" (`sync.py:600`). After a merge refused for two passwords it is not: it has the other computer's items, which only that one's password opens. They are committed as this computer's.
- B's pull ended at each step from 130 to 369: after 23 of them B's page has items B cannot open. "Remove the password" on B is then refused in all 23 ("... written with a password that this notebook does not know").
- Taken off on A instead, as the message says: A's stroke is `enc` on both computers, and the settings of the password that opens it are gone from both. A's texts survive, beside copies that nobody opens.
- By itself in a storm of 20 s with two computers that were killed at times.

**Mend:** look for two passwords before the merge begins (the three `notebook.json` of base, here and there), so that no half of it is ever on the disk.

### B. A new password that does not know the old one
`change_password` seals the former keys under the new one; `decrypt` and then `encrypt` begin anew without them. A computer that was away goes on with the first password; git takes the new settings (`model.py:950`, only one side "changed" them) and the other's items. Both computers, no accident needed, deterministic, also when each step was synced by itself: the item is `enc` for ever, and "Remove the password" is refused from then on.
**Mend (half tried):** each `encrypt` gives the settings a name of their own that `change_password` keeps; two settings with different names are two passwords, and the same way out holds. Without a change to the format: the settings that win have no "previous" while the other side had a password. A page written by `_save_with_the_old_key` alone does not change `notebook.json`, so the look must be before the merge here, too.

### C. Renames
Git takes a deleted page and a new one that look alike for a renamed page. Two pages with little on them always look alike.
- **Stuck:** both computers delete the same page and each adds one. Deterministic. In the storm of three computers it came by itself in 2 of 7 runs of half a minute; in one, 97 of 527 strokes and texts never reached the others.
- **In the wrong place:** a page is deleted here and another added, and there somebody writes on the deleted one: the writing lands on the new page. Across notebooks, too: a notebook deleted here and a new one made, a page added there to the old one: the page is in both, and with passwords it cannot be read in the new one. The page itself stays readable in the old notebook.
- Pages in the list without a file (shown empty): 3 to 5 in some runs, none with the mend.

Cause: `sync.py:1056` (`git merge` with rename detection), then `_settle_deletions` at `:961` gives up on a conflict that has neither side.
**Mend (tried):** `-s recursive -Xno-renames`. `-Xno-renames` or `merge.renames=false` alone does **not** help: git 2.47's `ort` ignores both (shown with three files and no Notes). The same for the `merge-tree` in `mend_files` (`:582`), which has no such choice: compare there with the names the merge itself would touch, or accept that a rename is mended as deletion and addition.
With the mend: no conflict, nothing lost in all storms below.

### E. `git merge` resets the person's files
When git refuses a merge ("your local changes would be overwritten"), it has already made a stash, and puts everything back with `git read-tree --reset -u` and `git stash apply` (GIT_TRACE shows it). All uncommitted changes in the repository are away for that moment. Notes tries this at each pull as long as something is uncommitted.
- Ended at each step of a pull with two uncommitted files of the person's own: **44 of 410 steps** lose them, one or both. They are only in a stash that no list shows (`git fsck --lost-found`). `mend_files` does not know of it.
- Without any end: a person who saves his file and commits in a terminal while Notes syncs lost five lines or more of some fifty in both runs of 25 s, one with the old Notes ("127 -> 55 bytes by git merge").

Cause: `sync.py:1056`. The builder's cut tests commit the person's files first, so they do not see it.
**Mend (tried):** look before merging. Anything staged, or a file changed or untracked here that the merge touches: say so, and do not begin. With it no step loses anything, nor did two runs with the person at work.

### F. The person's own merge undone
`end_merge` (`sync.py:509`) knows Notes' merge only by the commit it merges. Notes is killed in a merge; the person sees git stuck, does `git merge --abort` and `git merge origin/main` himself, resolves for an hour, and opens Notes: `git merge --abort` in `_before_anybody_writes`. `own.txt` was back at the old words, MERGE_HEAD gone.
**Mend:** tell the two apart, for example by MERGE_MSG (Notes merges a bare commit, "Merge commit '…'"; a person's says "branch") or by MERGE_HEAD being newer than the note by more than the merge can take. When in doubt it is the person's: wait and say so. A rebase of the person's is left alone (tried).

### D. The picture that goes with the password
Here the password is taken off: the sealed picture gets a plain name and the sealed file goes. There the page is duplicated, or the picture moved, meanwhile. The merge keeps the password (as intended) and the other computer's item, which names the sealed file, and deletes that file. `asset_bytes` is None on both; the picture is on the disk under its plain name, but nothing says so.
Cause: `model.py:384-388` drops the sealed files, and no list of old names is left without "encryption" (`_keep_names`).
**Mend:** after a merge, each picture or PDF that a page names and that is missing is taken from either parent of the merge (`git checkout PARENT -- FILE`).

### 5 and 6. Readable in a notebook with a password
- After everything was synced, 37, 59, 55 and 11 items stood readable in locked notebooks (4 of 6 storms with passwords). They are sealed only when their page is next written on. A picture is never sealed: `save_page` seals items, not files.
- `encrypt()` goes by `used_assets()` and `page_ids` (`model.py:712`, `:393`): a picture whose item was deleted, `pages/ID.json` that is in no list, and `*.damaged-*.json` stay. The dialog says "Its pages, title, pictures and PDFs are encrypted".

**Mend:** on opening with the key, write anew what has plain items or plain files; in `encrypt()`, seal or delete what no page names. Git's history keeps what was there before; the dialog says that.

### 7. The way out of two passwords
The way itself works in both directions, and when both take theirs off (tried). But the line is cut: "… Remove the password on …", in a column much wider than KiteOS's 232 pixels; the whole is only in a tooltip, which a finger does not get. It names the notebook by its old title, or "A notebook", while the library calls it "Locked notebook". Only the computer that pulls hears of it; the other one says "Synced". It does not say which password is left (the other computer's).
**Mend:** a message once, with the notebook's name as shown, a button "Remove the password here", and the sentence "Afterwards it opens with the other computer's password."

### 8. The window waits
The pen does not: a save that is due looks again after 0.2 s, 0.1 s at most. Adding, moving and deleting a page, closing the notebook or Notes and signing out go through `with self.files` (`window.py:246`) and wait for the whole merge, some 40 to 60 ms for each page changed on both, up to MERGE_TIMEOUT of 300 s.
**Mend:** ask with `take(wait=False)` first and say "Getting changes…" meanwhile.

## The storm
Mine is another than the builder's: each computer is a process of its own, two or three of them, that write strokes, texts and pictures, change and rub out, add, copy, move and delete pages, make and delete notebooks, set passwords on any side, and are killed (git with them, or not). Every thing written goes into a list; at the end each has to be there unless somebody deleted it who had seen it.

| | Runs | |
|---|---|---|
| as it is, 2 computers, no password | 6 | nothing lost |
| as it is, 3 computers, no password | 7 | 2 stopped for good (C), 2 more with pages without a file |
| with C's mend: 2 or 3 computers; the old Notes on one side (2); a clock a day ahead (2); killed 16 to 20 times (3) | 10 | nothing lost |
| with C's mend, passwords, killed or not, 2 or 3 computers | 21 | something lost or never to be opened in 7: A traced in one, D in one; one lost 20 strokes without an unreadable item, not traced; the others stopped at "written with a password that this notebook does not know" (A or B) |

## Do the tests fail without the mends?
23 mutations; 20 were caught. **Not caught:** the note of a merge without waiting for the disk (`Cut.note`), Restore without `write_out` before the original goes (nothing can show either without a real power cut; a test may look for the call), and an ORIG_HEAD cut short (`sync.py:466`), with the six steps a case that run by default; `KITE_CUTS=all` was not tried with it.
The tests do not have: deleted pages in the storm, files of the person's own that are not committed, an end in a merge that is refused for two passwords, pictures with a password that is taken off.
`test_a_disk_that_is_full_in_the_middle_of_a_merge` failed once in the unchanged tree on a busy computer, its words not kept; 17 runs after that passed, 12 of them four at a time.

## What held
- Kill, half files and empty battery with the person's files committed; locks: a living `git commit` in its editor is seen when run with `cd`, `-C`, `--git-dir` or `GIT_DIR`; a rebase of the person's is left alone; hooks and signing never run; a submodule and a file of 30 MB beside it.
- A server that never answers: 8 s of a limit set to 8, saves meanwhile at most 141 ms, nothing left running. History rewritten by force: both have all, also with other strokes on both; with another password, the message of two passwords.
- The way out of two passwords, on either side and on both, when nothing was cut off.
- 500 pages of 40 strokes: open 0.47 s (before 0.49), save 18 to 35 ms (31 to 36), a page added 153 ms (149). Idle for ten seconds: no processor time, woken twice, as before.
- Restore: no room (said before a byte is copied), name taken, also by a broken link, its folder gone or a file by now, read-only place, links kept as links, rights and times, killed at six moments: always whole on one side.
- No readable temporary files of a notebook that has a password; what `.kite-notes-*` a kill leaves is sealed and goes a day later.

## Not proved
A real power cut and a real stick (FAT, NTFS: no loop devices here), a full disk of my own and a read-only `.git` (root in the container writes anyway; the builder's test has the first), git older than 2.38 (`merge-tree --write-tree`; Debian 13 has 2.47), a real touch screen, KiteOS's own look for the picture of finding 7.

Scripts: `~/Project/Personal/kite-os-wt/film/audit26n/t` on the Linux laptop (`storm.py`, `w.py`, `cutpw.py`, `cutown.py`, `hand.py`, `h1.py` to `h6.py`, `mut.py`, `rest.py`).
