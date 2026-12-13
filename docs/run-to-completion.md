# Run a stage at full speed or not at all

Host protection slows fleet work down when the owner needs the machine: it lowers a job's priority, gives a cooperative
runner fewer threads or a GPU duty, pauses it, and stops it last. For most work a slow run is still a correct run. For
a test with real deadlines or a benchmark it is not: the result is wrong, not late. Mark such a stage
**run-to-completion** (core 2.12): its jobs start only on a node at full speed and are stopped and requeued, never
slowed. The contract is [manifest.md, "Run-to-completion stages"](../spec/manifest.md#run-to-completion-stages).

## Mark the stage

```toml
[requires]
core = ">=2.12,<3"

[runner]
capabilities = ["cancellable"]

[[stages]]
name = "integration"
determinism = "none"
timeout_s = 900
run_to_completion = true    # admit only at full speed; never lowered, throttled or paused
exclusive = "timing"        # optional: never beside another job of class "timing" on the same node
```

- **Admission.** A job is granted only by a node where nothing in host protection acts on fleet work: no active rule,
  pause, lowering, CPU or GPU cap or uplink hold, no memory pressure, no A/B measurement. Until then it waits, and
  `oarbank explain job` says `WAITING_FOR_FULL_SPEED` with the node's reason. With `exclusive` it also waits while
  another job of a stage with the same class runs on that node (`EXCLUSIVE_CLASS_BUSY`).
- **During the run.** Protection never slows the job. When it must act, the agent stops the job and requeues it: the
  attempt ends `preempt_rtc`, which uses no retry and counts against neither the job nor the node. The owner still
  wins; only the way your job yields changes.
- **Not every stage.** A bootstrap or cleanup stage is never run-to-completion, and workloads cannot use it. Goldens
  of such a stage run the same way.

## Write the runner for it

- Declare `cancellable` and stop at your safe points when the agent asks (`Control.safe_point()`), so a release ends
  cleanly within the stage's stop grace instead of being killed.
- Keep jobs short. They wait for an idle machine, which on a fleet of personal computers can take a while, and a
  release loses everything since the start. Split a long suite into many jobs.
- Do not keep checkpoints for a result that is valid only for one continuous run: a released job would resume from
  its checkpoint on another node.

## Check it

`oarbank-sdk check` warns about a run-to-completion stage whose runner is not `cancellable`, which keeps
checkpoints, or whose `timeout_s` is over 30 minutes. It refuses `exclusive` without `run_to_completion`, the flag on
a bootstrap or cleanup stage, and either key with a `requires.core` below 2.12. Owners see the stage marked on the
module and job pages, and whether each node is at full speed on its node page.
