# The factory

A band of three Claude Code seats in a Band room. A human sends one job message per stage.
From that message on, the seats work alone.

This file is enough to stand the factory up on another problem. The three files in
`mandates/` are the seats' standing instructions, used unchanged.

Short version: on 21 December the band built stage 1 in four minutes, the supplied checks
passed, the band's own Reviewer rejected the build with five findings, and the run ended
on a plan limit before the fix. On 22 December the band built stage 2 in a second room.
There the supplied checks passed after five minutes, the Reviewer rejected two things, the
Implementer fixed both, and the stage was final 15 minutes after the job.
Stage 3 followed in a third room (see "The stage 3 run").
Everything below is measured from the room logs, the commit history and the session logs.

## Seats

| Seat | Harness | Model | Effort | Owns |
|---|---|---|---|---|
| Coordinator | Claude Code | claude-sonnet-5-5 | high | The plan, the requirements, the ledger, the decision that a stage is final, the final report. Writes no source. |
| Implementer | Claude Code | claude-sonnet-5-5 | high | The product: source, build and run files, run instructions, its own commits. Never declares its own work accepted. |
| Reviewer | Claude Code | claude-sonnet-5-5 | high | The verdict on a committed revision. Runs every check itself. Changes no product source. |

## The loop

1. The human posts the job in the room, addressed to the Coordinator. It names the
   workspace, the result repository, the specification file, the check command and a stop
   time. It is the only human message in the room.
2. The Coordinator adds the other two seats to the room, opens the stage's specification
   and turns it into numbered requirements.
3. The Coordinator hands the complete specification and the numbered requirements to the
   Implementer and the Reviewer in the same step, so both work from the first minute. The
   Implementer builds. The Reviewer prepares its checklist and probes meanwhile.
4. The Implementer commits and posts the full revision, the commands it ran and the
   results.
5. The Reviewer checks that the working tree is at that revision, builds the product by
   following its run instructions, runs the supplied checks and its own probes, and posts
   accept or reject with evidence.
6. On reject, the fix goes back through the room and the whole verification runs again on
   the new revision.
7. The Coordinator records the accepted revision and reports.

## How to stand it up

Tested with Band 0.6.3 (the `band` command and its daemon) and Claude Code 2.1.353 on
Ubuntu 24.04 inside WSL2, with Docker Engine in the same Ubuntu.

1. Install Band Desktop, sign in (`band init`), and install the Claude Code integration
   (`band plugin install`). Sign Claude Code in (`claude auth login`).
2. Clone the kickoff repository, create its virtual environment and install the harness
   requirements, as the participant guide says. Create an empty result repository next to
   it with `git init -b main`.
3. Create each seat with its mandate as its instructions file. The same command three
   times, with the seat's own name, handle and mandate:

   ```sh
   band agent create --name Coordinator --handle coordinator --session coordinator \
     --cwd <RESULT_REPOSITORY> --transport claude-code-cli \
     --runtime-model claude-sonnet-5-5 --runtime-effort high \
     --claude-permission-mode auto --claude-context-mode local_config
   band agent instructions set --session coordinator \
     --instructions-file <PATH>/mandates/coordinator.md
   ```

4. Check that no seat has a session left from an older room:
   `band sessions --session <seat>` must list only the parked session. The stage 1 run skipped
   that check and paid for it (see "What failed").
5. Create a room that holds only the human and the Coordinator. The Coordinator adds the
   other seats itself, because its mandate tells it to do so before its first handoff.
6. Post the job to the Coordinator. Send nothing else.

The seats ran with Claude Code's `auto` permission mode, which is the starting value in
Band. No seat had a global `CLAUDE.md` or saved memory, and the only skills were the ones
Band's own integration installs: the Ubuntu user was created for this run. The Windows
drives were unmounted from that Ubuntu before the job was sent, so the seats could reach
only the workspace.

I set the factory up, sent the job and wrote this file with the help of a separate Claude
Code session on the Windows host. That session was not a seat, was not in the room, and
wrote nothing under `stage-1/` or `verification/`.

## Design choices and why

- **Three seats with one owner each for plan, product and verdict.** A seat that builds
  does not judge its own work, and a seat that judges does not patch what it judges. This
  costs one extra round trip per defect. It buys a verdict that does not depend on the
  builder's account of its own work.
- **The Coordinator is the only seat that opens a specification.** It pastes the whole
  text into each handoff. The other seats take requirements only from the handoff. This
  costs tokens, because the specification is sent to two seats. It keeps the order of
  stages in one place and makes every handoff complete in the room log.
- **Numbered requirements.** Handovers, verdicts and defects all point at a requirement
  number, so a rejection says what failed without a long quote. In this run the
  Coordinator wrote 27 requirements (R1 to R27) and 5 decisions on unclear points (D1 to
  D5), and the Reviewer's findings cite them.
- **The Reviewer starts when the stage starts.** It writes its checklist and probes while
  the build is under way, and looks hardest where sampled checks are thin: invalid input,
  the order in which rules apply, limits on time, restarts, concurrent use and state that
  must survive.
- **One shared working tree, with rules.** Each seat stages only its own files by path,
  and no seat resets, stashes or cleans. The Reviewer keeps its material in a folder of
  its own outside the stage folders. This is simpler than one clone per seat. The risk is
  one seat picking up another seat's uncommitted files. That risk became real in this run,
  and the Reviewer handled it by testing a clean clone of the commit.
- **One heavy check run at a time.** A seat says in the room when a check run starts and
  ends. Two container builds at once make checks time out.
- **A loop limit.** When the same defect comes back three times, the Coordinator records
  what is still wrong and decides, instead of looping.
- **The same model for all three seats.** Sonnet at high effort was chosen for speed and
  for a plan limit shared by three seats. The seats differ by mandate, not by model.

## How the factory catches bad work

- No work is reported without a committed revision and the commands that were run.
- The Reviewer builds from a clean state by following the run instructions word for word.
  Instructions that do not work as written are a defect.
- Passing supplied checks is not acceptance. Each numbered requirement needs evidence, and
  the Reviewer probes the ones the supplied checks never exercise.
- The Reviewer refuses source that special-cases a check, copies a check's expected values
  or behaves differently under test.
- The Reviewer checks the repository as a stranger receives it: everything committed,
  nothing that looks like a credential, earlier stages unchanged.
- A fix for one defect is not evidence for the rest: the whole verification runs again.

### What it caught in the stage 1 run

The supplied checks passed on the first committed revision. A check run at 11:00 reported
`claimed stage: 1`, and a clean-container run at 11:03 did too. The Reviewer still
rejected the stage. Its own black-box probe against a clean clone of the commit found five
places where the service departs from the requirements. The supplied checks exercise none
of them:

1. `POST /tokens` for a role answers with `team_id: null` instead of the role (R11, D1).
2. `GET /exposures` answers 200 to an unknown query parameter instead of 422 (R20, D5).
3. The upgrades in a plan are not sorted by deployment and then package (D2).
4. `POST /_test/import` accepts a tampered document when a nested value has the wrong
   type, and changes state (R24).
5. With fifty plan requests in flight at full data volume, one request took up to 5.18 s.
   The Reviewer flagged this against the latency requirement (R3).

Nine seconds after the findings, the Coordinator recorded revision `1ee90e4` as rejected
in the room and sent the Implementer five fixes, each written as a statement that can be
checked. The run ended before the fix was committed (see "What failed"), so **these five
findings are still open in `stage-1/`**.

A second catch: the Reviewer's first clean-container run (`rv-b`) failed because
uncommitted files from another session were in the shared working tree. The Reviewer did
not count that run. It cloned the commit into a clean folder and ran everything again
there.

The Reviewer's committed probes and results are in `verification/stage-1/`.

## The stage 2 run

Stage 2 was built on 22 December 2026, the day after stage 1, as a second dark-factory
run: one job message, then no human input until the Coordinator's final report.

- **A room of its own.** The stage 1 room had been idle for a day, and its sessions still
  held the stage 1 conversation. Stage 2 ran in a new room with the same three seats and
  the same mandates, so every seat started with an empty conversation. `room-1.json` is
  the stage 1 room and `room-2.json` is the stage 2 room.
- **The job message** named the stage 2 specification, told the band to copy `stage-1/`
  forward to `stage-2/` and to leave `stage-1/` alone, and set a hard stop at 11:38,
  because submissions closed at 12:00. It is the only human message in that room.
- **What the seats could see.** The result repository as it was submitted after stage 1.
  That includes `README.md` and `FACTORY.md` in its root, which list the five stage 1
  findings. The job message did not point at them.
- **Sessions.** Before the job I stopped the idle sessions that the older rooms had left. The
  daemon started them again at once, and they stayed idle. Each new room got one new
  session per seat, so three sessions did the work in a room.

All times are New York time on 22 December 2026:

| Time | Event |
|---|---|
| 11:03:20 | Job message sent to the Coordinator |
| 11:04:08 to 11:04:26 | Handoff in two parts to both other seats: the whole specification and 10 numbered requirements |
| 11:04 | First commit: `stage-2/` as a copy of stage 1 (`c45620a`) |
| 11:06 to 11:08 | Three commits: version orders per ecosystem, the stage 2 features with the dashboard, run instructions |
| 11:08 | The Implementer's first check run reports `claimed stage: 2` |
| 11:09 | Commit that makes planning faster (`c20d610`) |
| 11:10 | The Reviewer posts early findings from its own probes, and the Implementer commits the fix (`074d633`) |
| 11:12 | The Reviewer's own check run on `074d633` reports `claimed stage: 2` |
| 11:18 | The Reviewer commits its probes and results (`9ba1b71`) and sends its verdict, which the Coordinator accepts |
| 11:18:29 | The Coordinator's final report: stage 2 is final at `074d633` |

**Result.** Stage 2 was final 15 minutes after the job message, 20 minutes before the
hard stop. The Coordinator's final report records what the verdict rests on: the Reviewer's
own run of the supplied checks, and 778 probe checks of its own with no failure. The probes
cover the four ecosystems and their version orders, yanks, freezes, idempotency and
concurrency, a build that follows `RUN.md` with a kill and a restart, the import of a real
stage 1 export, the dashboard in headless Chromium, and a randomized checker for the plan
rules. Review changed the product twice before acceptance: the order of pre-release
versions in one ecosystem was wrong and was fixed, and a tracked `__pycache__` folder was
removed. The report lists no open defects, and names the choices the specification leaves
open. The Reviewer's material is in `verification/stage-2/`.

What I did not check: whether each of the five stage 1 findings still applies to
`stage-2/`, which started as a copy of `stage-1/`.

## The stage 3 run

The stage 3 job went out 16 seconds after the stage 2 final report, in a third room
(`room-3.json`), with the same seats and mandates, the same kind of job message and a hard
stop at 11:44. Again every seat started with an empty conversation.

| Time | Event |
|---|---|
| 11:18:45 | Job message sent to the Coordinator, 16 seconds after the stage 2 final report |
| 11:19:29 | Handoff in one part to both other seats: the whole specification and the numbered requirements |
| 11:19 | First commit: `stage-3/` as a copy of stage 2 (`71be8fe`) |
| 11:21 | The Reviewer reports that its stage 3 probes are ready |
| 11:22 | First working revision `79868e4`: `requires` and `via`, dependency-aware plans, `as_of` history and the import of a stage 2 export |
| 11:24 | The Reviewer's own check run on `79868e4` reports `claimed stage: 3` |
| 11:25:52 | The Reviewer's verdict: accept `79868e4`. It commits its probes and results (`04dd3f2`) |
| 11:26 to 11:27 | The Coordinator asks the Reviewer to time the same plan request on the stage 2 code. Stage 3 is slower: 0.89 s against 0.15 s (5 slots, full volume). The Coordinator keeps `79868e4` as the accepted fallback and asks the Implementer for a faster plan with no change in behaviour |
| 11:28 | The Implementer commits the fix (`b5728a6`): the stage 3 rewrite had lost an early exit that stage 2 had |
| 11:31 | The Reviewer's check run on `b5728a6` reports `claimed stage: 3`. It commits its re-check (`741fa12`) |
| 11:32:03 | The Reviewer's verdict: accept `b5728a6`. Its plans are byte-identical to those of `79868e4` on the Reviewer's test worlds |
| 11:32:13 | The Coordinator's final report: stage 3 is final at `b5728a6` |

**Result.** Stage 3 was final 13 minutes after its job message. The first working revision
came four minutes after the job and passed the supplied checks. The Reviewer accepted it
after its own check run and its own probes: the example from the specification, the
validation of `requires`, `via` and cycles, the `as_of` boundaries, the import of a stage 2
export, a brute-force check of the plan rules, and a kill with a restart.

The verdict did not end the stage. The Coordinator asked the Reviewer to time the same plan
request on the stage 2 code. At full volume stage 3 was about six times slower (0.89 s
against 0.15 s for 5 slots). The Coordinator kept the accepted revision as a fallback and
asked for a faster plan with the same answers. The Implementer found the cause, an early
exit that the stage 3 rewrite had lost, and fixed it in `b5728a6`. The Reviewer ran the
supplied checks again, found the plans byte-identical to the first revision on its test
worlds, measured 0.26 s for the same request and accepted the new revision. The final
report lists no rejection for this stage.

Gaps the final report leaves open: in the Reviewer's most extreme test world, with
dependencies on every package, a plan with 1000 slots still takes about 1.8 s, over the 1 s
limit, and the cause was not found. The search for sets of upgrades is a heuristic with a
time budget. The Reviewer's material is in `verification/stage-3/`.

## The stage 4 run

The stage 4 job went out two minutes after the stage 3 final report, in a fourth room
(`room-4.json`), with the same seats and mandates, the same kind of job message and a hard
stop at 11:47.

| Time | Event |
|---|---|
| 11:34:20 | Job message sent to the Coordinator |
| 11:34:59 | Handoff in one part to both other seats: the specification and 13 numbered requirements |
| 11:35 | First commit: `stage-4/` as a copy of stage 3 (`dcab801`). The Reviewer commits its checklist and prepared probes (`70b558f`) |
| 11:37 | First full revision `0736be9`: amendments, withdrawals, late scans, acceptances and time-aware exposures |
| 11:39 | The Implementer commits a fix (`03e1596`): a read as of an earlier day had missed a flag that was accepted later |
| 11:40 | The Reviewer's own check run on `0736be9` reports `claimed stage: 4`. It starts again on `03e1596` |
| 11:42:33 | The Reviewer's verdict: accept `03e1596`, after its second check run (`claimed stage: 4`) and its own probes. It commits its results (`b3d75be`) |
| 11:42:38 | The Coordinator's final entry: stage 4 is final at `03e1596` |

**Result.** Stage 4 was final 8 minutes after its job message. The Reviewer prepared its
checklist and probes while the Implementer was still writing the code. The first full
revision came three and a half minutes after the job. According to the Coordinator's final
entry, the Implementer's first check run failed one stage 4 test, where a read as of an
earlier day missed a flag that was accepted later, and the Implementer fixed it in
`03e1596` before review. The Reviewer ran the supplied checks on both revisions
(`claimed stage: 4` each time) and ran its own probes against a service built from a clean
export of `03e1596`. The probes cover 12 of the 13 numbered requirements. There was no
rejection.

Gaps the final entry leaves open: the specification names no endpoint for a failed upgrade
(requirement 10), so the Reviewer could only confirm that a rescan with no change is
accepted and leaves the state as it was. Performance on very large quarters was not
measured. The band chose one reading where the specification is open: a withdrawn advisory
exposes nothing on or after its withdrawal day. The Reviewer's material is in
`verification/stage-4/`.

## What the runs cost

The first table is the stage 1 run, measured after that run. `usage.json` now holds the
totals of all runs.

Measured by `python -m harness usage` over the run's Claude Code session logs. The same
numbers are in `usage.json`.

| | |
|---|---|
| Model | claude-sonnet-5-5 for every seat |
| Sessions | 6. Three were intended. Each seat ran twice (see "What failed"). |
| Output tokens | 339,218 |
| Cache write tokens | 984,449 |
| Cache read tokens | 34,213,874 |
| Uncached input tokens | 580 |
| Session activity | 10:55:19 to 11:15:40, New York time, 21 December 2026 |

Time, all New York time on 21 December 2026:

| Time | Event |
|---|---|
| 10:55:24 | Job message sent to the Coordinator |
| 10:56:30 to 10:57:23 | Handoff in four parts to both other seats |
| 10:59 | First commit: the whole stage 1 service (`5e67f78`) |
| 11:00 | First check run reports `claimed stage: 1` |
| 11:01 | Second commit: planning about four times faster (`ec79966`) |
| 11:02 and 11:05 | Reviewer commits its probes and results (`67791e0`, `1ee90e4`) |
| 11:03 | Clean-container check run reports `claimed stage: 1` |
| 11:11:51 | Reviewer posts five findings |
| 11:12:00 | Coordinator records the revision as rejected |
| 11:13:14 | Last seat message in the room |
| 11:17:48 | First seat turn fails on the plan limit |

From the first to the last seat message: 16 minutes 44 seconds.

Money: the seats ran on one Claude Max subscription, not on an API key, so there is no
bill per token. The plan's 5-hour allowance stood at 45% used one minute before the job
and was exhausted 22 minutes after it. The Claude Code session I used to operate the run
drew on the same allowance.

The stage 2, stage 3 and stage 4 runs on 22 December: 9 sessions, 270,248 output tokens, 1,183,916 cache-write tokens and
37,140,859 cache-read tokens. These are the totals in `usage.json` minus the stage 1 numbers
above. The plan's 5-hour allowance stood at 20% used before the stage 2 job and at 43% used
at the time of this write-up. The Claude Code session I used to operate the runs drew on the
same allowance.

For scale: a practice run on the morning of 21 December, in another room with its own
repository, used 3.87 million tokens in about six minutes. `band usage` puts that at
about $2.54 at list prices.

## What failed, and what I would change

**The run stopped on a plan limit, with stage 1 rejected and open.** At 11:17 every seat
turn failed with `You've hit your 5-hour limit`. Nothing restarts a seat after that. The
rules allow no message between dispatches, so I did not nudge the room after the limit
reset. For stage 1, this entry is what the band had committed when the limit hit: a
stage 1 that passes the supplied checks and has five open findings from its own Reviewer.
The Coordinator never declared that stage final and never sent a final report for it.
Stage 2 was dispatched the next day in a room of its own (see "The stage 2 run").
Stage 3 followed in a third room. Stage 4 followed in a fourth room (see "The stage 4 run").

**Every seat ran twice.** Band keeps one session per room for each seat. A practice room
from earlier that morning had left one session per seat registered on the machine. As far
as I can tell from the session list, when the Coordinator added the seats to the new room
the daemon woke those old sessions and also started new ones, and both received the room's
messages. All six started with an empty conversation, so no memory was carried over. But
the work was done twice:

- Two Implementer sessions wrote into `stage-1/` at the same time for a few minutes. One
  of them noticed the other in its session list, stopped without committing and said so in
  the room. The Coordinator named the other session as the only author and gave the idle
  one a study task outside the repository.
- Two Reviewer sessions verified separately. One committed `verification/stage-1/`. The
  other ran its own probe on a clean clone and found the five defects.
- Token use roughly doubled, which is why the plan limit came so early.

The seats handled this better than I had prepared for it. What I would change: before
sending a job, run `band sessions --session <seat>` for every seat and go on only when it
lists no session from another room. Better still, create fresh seats for the run that
counts.

**One subscription for three seats is fragile.** A shared limit ends every seat at once,
with no warning in the room. Next time I would run the seats on an API key with a budget,
give the Coordinator a cheaper model, and tell the Coordinator in the job message to
commit and report at fixed intervals, so that a hard stop loses less.

**Pasting the whole specification into the handoff is expensive.** It made the handoff
complete in the room log, and six sessions read it. With one session per seat I would keep
it, because it is what lets the Reviewer work without opening the specification itself.

**The practice run died from the environment, not from the band.** WSL shut Ubuntu down a
few seconds after the last terminal attached to it was closed. That killed all three seats
in the middle of a turn. The fix was one long-running `wsl.exe` process that keeps the
distribution alive. Windows drives were also mounted again on every restart until
`automount` was switched off in `/etc/wsl.conf`.

**Part of the Reviewer's evidence is only in the room.** The Reviewer session that found
the five defects kept its probe output in a folder outside the repository, and the run
ended before it was committed. The findings themselves are in the room log in full.

## Using it on another problem

Nothing in `mandates/` names this track. To use the factory elsewhere, keep the three
mandates, point the seats' working directory at the new result repository, and write a new
job message that names the workspace, the specification and the check command.
