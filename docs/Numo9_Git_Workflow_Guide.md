# Numo9 — Commit & Merge Guide (for every batch)

How to take a batch of work from Claude and land it on `main` without conflicts.
All commands are for **Windows cmd** in:

```
cd "C:\Users\obada\Desktop\web projects\open\original\profitex\numo9"
```

---

## 0. What Claude delivers each batch

Claude commits the work itself (one commit per atomic task, `status.txt` updated in each), then
puts everything in a **bundle** in `profitex\Claude outputs\`:

| File | What |
|---|---|
| `numo9-<IDs>.bundle` | The branches, ready to fetch (you don't commit anything yourself) |
| `pr-body-<id>.md` | The PR description for each branch |

Claude's final message also lists, for every branch, its **tip hash** (the last commit). Write
them down — you need them in step 3. Example from batch B-03 → A-07:

| Branch | Tip hash |
|---|---|
| `feature/B-03-contact-import` | `f1b23b1` |
| `feature/C-01-coa-import-export` | `143a636` |
| `feature/C-02-posting-engine` | `dc55988` |
| `feature/A-07-notifications-email` | `bb5b637` |

> If Claude forgets to give the hashes, run step 1 and then:
> `git log --oneline -1 feature/<branch>` for each branch, **before** rebasing anything.

---

## 1. Before you start — clean state

```
git status
git checkout main
git pull
```

`git status` must say *nothing to commit, working tree clean*. If a rebase was left half-done:
`git rebase --abort`.

## 2. Fetch the branches from the bundle

```
git bundle verify "..\Claude outputs\numo9-<IDs>.bundle"
git fetch "..\Claude outputs\numo9-<IDs>.bundle" feature/X:feature/X feature/Y:feature/Y
git push -u origin feature/X feature/Y
```

(`verify` must end with `... is okay`. List every branch in the bundle in both commands.)

---

## 3. Merge — two cases

### Case A — the branches are independent (each one cut from `main`)

For each branch, in any order:

```
gh pr create --base main --head feature/X --title "X: ..." --body-file "..\Claude outputs\pr-body-x.md"
gh pr checks feature/X --watch
gh pr merge feature/X --squash
```

If two independent branches both touched `status.txt`, the second one will conflict after the
first is merged — use Case B for it (rebase it onto the new `main`).

### Case B — the branches are **stacked** (each built on the previous one)

Claude stacks branches when a deliverable needs the previous one (e.g. C-01-T13 used B-03).
GitHub **squash** merges create a new commit on `main`, so the next branch must be moved onto
the new `main` with `rebase --onto`, giving the **old tip hash of the previous branch**:

```
git rebase --onto origin/main <OLD TIP HASH OF THE PREVIOUS BRANCH> <THIS BRANCH>
```

Full sequence for branches 1 → 2 → 3:

```
:: ---- branch 1 (sits on main already)
gh pr create --base main --head feature/ONE --title "..." --body-file "..\Claude outputs\pr-body-one.md"
gh pr checks feature/ONE --watch
gh pr merge feature/ONE --squash

:: ---- branch 2: move it onto the new main, cutting at branch 1's OLD tip
git fetch origin
git rebase --onto origin/main <TIP-OF-ONE> feature/TWO
git push --force-with-lease origin feature/TWO
gh pr create --base main --head feature/TWO --title "..." --body-file "..\Claude outputs\pr-body-two.md"
gh pr checks feature/TWO --watch
gh pr merge feature/TWO --squash

:: ---- branch 3: cut at branch 2's OLD tip (the hash from Claude, not the rebased one)
git fetch origin
git rebase --onto origin/main <TIP-OF-TWO> feature/THREE
git push --force-with-lease origin feature/THREE
gh pr create ...
gh pr checks feature/THREE --watch
gh pr merge feature/THREE --squash

:: ---- finally
git checkout main
git pull
```

**The rule that caused the conflict last time:** after you rebase branch 2, its *name* points to
new commits. So for branch 3 you must use branch 2's **old hash** (from Claude's list), never
`feature/TWO`. Using the name makes git replay branch 1's commits again → `status.txt` conflict.

The rebase is correct when git prints `Successfully rebased` and
`git log --oneline origin/main..feature/THREE` shows **only branch 3's own commits**.

---

## 4. When something goes wrong

| Symptom | What it means | What to do |
|---|---|---|
| `CONFLICT ... status.txt` during a rebase | Wrong cut point — old commits are being replayed | `git rebase --abort`, re-run with the **old tip hash** (step 3, Case B) |
| `skipped previously applied commit` | Harmless when it's the previous branch's commits | Continue, but check for conflicts |
| `gh pr checks` → *no checks reported* | The PR conflicts with `main`; GitHub doesn't run CI | Fix the branch (rebase as above) and force-push |
| `gh pr merge` → *not mergeable* | Same as above | Same as above |
| `push --force-with-lease` → *Everything up-to-date* | The rebase didn't finish | `git status`; finish or abort the rebase first |
| `push --force-with-lease` → *stale info* / rejected | Someone (or Claude) pushed to that branch | `git fetch origin`, then `git reset --hard origin/feature/X` and redo the rebase |
| One CI job red, but the PR didn't touch that area | Probably a flaky test | `gh run rerun <run-id> --failed` (run id is in the check URL); tell Claude if it fails twice |
| CI/i18n red: `missing msgid` | Translation catalogues out of date | Send Claude the log; Claude regenerates the catalogues and pushes a fix commit |
| Claude pushed a fix to a branch you already have locally | Your local copy is stale | `git fetch origin` then `git checkout feature/X` and `git reset --hard origin/feature/X` |
| A rebase got stuck and you're lost | — | `git rebase --abort` — nothing is lost; ask Claude with the output |

### Never

- `git push` to `main` directly (it's protected; always via PR).
- Merge with `--merge` (linear history is required — use `--squash`).
- `git push --force` without `--with-lease`.
- Resolve a `status.txt` conflict by hand during a stacked rebase — it means the cut point is wrong.

---

## 5. Checklist per batch

1. `git status` clean, on `main`, `git pull`.
2. Note the tip hash of every branch (from Claude's message).
3. `git bundle verify` → `git fetch` the bundle → `git push -u origin` the branches.
4. For each branch in order: (rebase `--onto` if stacked) → push → `gh pr create` → `gh pr checks --watch` → `gh pr merge --squash`.
5. `git checkout main` → `git pull` → `status.txt` line 5 shows the new progress.
6. Move the delivered bundle to `numo9\To_delete` when everything is merged.

---

## 6. Ask Claude for this in the next batches

Add to your instructions: *"Put the tip hash of every branch, and the exact rebase commands with
those hashes, in the final message."* Claude also runs the i18n check
(`makemessages` + `check_i18n.py`) before bundling, so catalogue errors should not reach CI.
