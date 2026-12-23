# Manifest (schema 1)

Every module bundle has a `oarbank-module.toml` at its root. It holds every fact the core needs **before** running module code: identity, compatibility, entry points, stages and resources, services and probes, result fields, dataset kinds, goldens, the declarative UI and the module CLI. Behaviour stays in code (the module protocol verbs).

**Rule of thumb:** if the scheduler, the installer or the console needs a fact to decide something, declare it in the manifest. If deciding needs the module's judgement, it is a verb.

- Every key, with its type, default and stability label: [manifest-reference.md](manifest-reference.md), generated from the models.
- Schemas: `schemas/manifest-1.schema.json` (lenient, what the core reads) and `schemas/manifest-1.strict.schema.json` (for editors: unknown keys are errors).
- Validate a manifest with `oarbank-sdk check oarbank-module.toml`.
- Worked examples: [toy](../examples/toy/oarbank-module.toml) (minimal, the reference module), the bench module's manifest in its repository, oarbank-module-bench (typical), and [render](../tests/fixtures/manifests/render.toml), an invented module the SDK's tests use (a stage chain, a service and a probe, datasets, result fields, a CLI).

## Names and interpreters

- **The module's short name** ("module-short") is the last dot-separated part of `module.id`
  (`dev.example.primes` → `primes`). It names the module in operation ids (`mod.<short>.<verb>`, with `-`
  as `_`), schema references (`<short>/spec@N`), reason codes (`<short>/<code>`), the release layout
  (`modules/<short>/`) and `OARBANK_MODULE`.
## Exec

An exec (`coordinator.exec`, `runner.exec`, coordinator and runner variants, services, probes, workloads, `cli.exec`)
is an argv array, never a shell string.

- **Element 0** is either:
  - the token **`python`**: the Python of the module's own environment on every OS (`bin/python`, or
    `Scripts\python.exe` on Windows), never whatever `python` is on the PATH. It needs `runtime.kind` `python` (the
    host's managed CPython with the SDK, plus the bundle's requirements installed from wheels) or `uv` (a locked
    environment, wheels-only for every declared platform); or
  - **`{bundle}/<PortablePath>`**: a native executable in the bundle (`runtime.kind = "native"`). On Windows it names
    its `.exe`; the host never appends extensions. Shebang scripts are valid only in darwin and linux variants.
- `.bat`, `.cmd` and `.ps1` are never valid as element 0.
- **`{bundle}`** may appear in any element and is replaced by the bundle's absolute native path. Nothing else is
  rewritten: relative paths are **not** resolved for you.
- **cwd:** the bundle root for the coordinator, services and probes; the work directory for `run`; the data directory
  for `doctor`; the run directory for a workload's `run` and `status`.
- `oarbank_sdk.manifest.resolve_exec` is the reference resolver.

## Platforms

- `requires.platforms` is required: the node platform tokens the module runs on ([platforms.md](platforms.md)).
- `requires.coordinator_platforms` lists the coordinator host platforms the coordinator side runs on (absent: any), and
  `[requires.unsupported]` gives reasons for what is not supported.
- `requires.os` gives per-OS version ranges (`darwin`, `windows`, and `linux = {kernel, glibc}`).
- `[runner.variants."<platform>"]` (or `[runner.variants.<os>]`) overrides `exec`, `runtime`, `capabilities`,
  `stop_grace_s`, `gpu` and `env` for that platform. The most specific key wins. `[coordinator.variants.<key>]` does
  the same for the coordinator host (`exec`, `runtime`, `timeouts_s`, `concurrency`, `env`), and
  `[stages.variants.<key>]` for a stage (`timeout_s`, `requires.resources`, `retry`). `env`, `timeouts_s` and
  resources merge key by key; every other field replaces
  ([platforms.md](platforms.md#per-platform-declarations)).
- `platforms` on services, probes, workloads and `stages[].requires` restricts them to some declared platforms.
- One bundle carries every platform's files: one digest, one approval, one `compat`. `[bundle.platform_files]` says
  which files only some platforms' nodes receive.
- `[placement]` keeps each campaign, group, dataset or pipeline on one platform class
  ([platforms.md](platforms.md#placement)).
- These per-platform and placement keys need `requires.core >= 2.2`.

## Sections

| Section | What it declares |
|---|---|
| `manifest` | The schema major, `1`. |
| `[module]` | `id` (reverse DNS; never reused), `version` (SemVer), `compat` (part of every job key), publisher, SPDX license, codeowners, stability. |
| `[requires]` | Supported core, agent and OS ranges, node and coordinator platforms, `unsupported` reasons, the protocol majors spoken, and must-understand `features`. `experimental` lists opt-ins. |
| `[coordinator]` | The module-protocol process: `exec`, `runtime`, optional-verb `capabilities`, `concurrency`, per-verb `timeouts_s`, host-callback `permissions`, the effects `campaign.tick` may request, `env`, and per-platform `variants`. |
| `[coordinator.move]` | The module's part in a coordinator move: `rules` (a files prefix or a store collection, with class `carry`, `rebuild` or `drop`) and the `effects` the move verbs may request ([module-protocol.md](module-protocol.md#coordinator-moves)). |
| `[runner]` | The runner-protocol executable: `exec`, `runtime`, `capabilities`, `stop_grace_s`, `checkpoint_grace_s`, `gpu`, `bandwidth_class`, `env`, and per-platform `variants`. |
| `[[stages]]` | At least one. Each has `name`, optional `after`, and `requires` (node capabilities, reserved `pools`, `needs_pools` that must merely exist, and `resources` cpu/mem_gb/network), plus `timeout_s` and `retry`, per-platform `variants`, a `placement` constraint with its `after` stage, and, for a standalone stage, `default` (the stage a job runs when it names none) and its own `determinism` (`none` for work whose results depend on when it ran, such as ingesting a moving feed: the host never replicates, compares, caches or golden-tests it, and with no capability or pool required it runs before certification: [Stages that run before certification](#stages-that-run-before-certification)). A stage's `checkpoint` (`max_mb`, `min_interval_s`) keeps portable checkpoints ([Portable checkpoints](#portable-checkpoints)). A stage may be `run_to_completion` (full speed or not at all, optionally `exclusive` within a class: [Run-to-completion stages](#run-to-completion-stages)). One stage may be the `cleanup` stage, which no job runs ([Cleanup stage](#cleanup-stage)). |
| `[[services]]` | Node helpers the agent manages through the [service protocol](service-protocol.md): lifecycle, timeouts, restart policy, which pools and capabilities they `provide`, the memory, yield and pause flags, GPU use (`gpu`), `endpoint` for a service jobs reach through the agent (a warm model server), and the inbound `listeners` it serves. |
| `[sandbox]` | What the module's node-side processes need beyond their own directories, each an operator approves per version: the network (`net.mode`, `net.allow`), inbound listeners the agent opens for it (`net.inbound`), host tools, the GPU, container images and image sets, folders ([sandbox.md](sandbox.md)). |
| `[[probes]]` | Read-only capability checks (`fingerprint` only), each run every `period_s`. |
| `[[workloads]]` | Supervised long-running processes that are the work itself, run by the agent through the [workload protocol](workload-protocol.md) on the nodes the owner assigns them to: `exec`, `seat` and `identity`, the `secrets` and `listeners` each receives, `resources`, `gpu`, `control` (what host protection may do besides stopping it), `pause_tolerance_s`, `stop_timeout_s`, `restart`, `health` and `reports` ([Workloads](#workloads)). |
| `[settings]` | `schema`: a JSON Schema file whose properties are the module's settings, each with its type, default, constraints, title, description and an `x-oarbank` annotation (scope `fleet` or `node`, `required`, `unit`, `advanced`, `campaign`). The core validates every value against it ([Settings](#settings)). Settings are visible to the owner: never put a credential in them. |
| `[[secrets]]` | Write-only credentials the owner sets through the core: `name`, `description` ([Secrets](#secrets)). |
| `[placement]` | Which unit of work stays on one platform class (`mix`, `unit`), how it binds (`bind`) and what happens when its class has no eligible node (`rebind`, `stranded_after_s`). |
| `[results]` | The payload schema and its version, `determinism` and its `determinism_scope`, the digest (`version`, `over`), the objective `value`, the inline size limit, and declared `fields` (typed; `indexed` promotes a field to a sortable column; `ui` sets column, format and unit). |
| `[datasets]` | The dataset `kinds` the module registers (short names, scoped by the owning module), their typed `attrs`, and the `platform_bound` kinds. |
| `[bundle]` | `executables` globs (mode 755) and `platform_files` (glob → the platforms or OSes whose nodes receive the files). |
| `[goldens]` | The fixtures glob and the comparison mode (`digest`, or `verb` to call `golden.compare`). |
| `[ui]` | Declarative contributions only: a `digest_line` template, `study_columns`, `icon`. |
| `[cli]` | The module CLI. `oarbank cli <module> [args...]` runs it on the coordinator, sandboxed (its bundle read-only, a scratch directory writable, only the admin API reachable), with `OARBANKD_URL` and `OARBANK_TOKEN`: a one-hour token limited to the module's own operations and reads. |

## Cross-field rules

The models enforce these, beyond the per-field types:

1. Stage names are unique. `after` must name another stage, and stage dependencies form no cycle.
2. Every pool a stage requires (`pools` or `needs_pools`) is provided by a declared service, or is a core pool the module's grants bring (`containers` and `gpu` with containers, `host_session` with a host session, `macos_guest` with its `guests`). Every required capability is provided by a service or a probe.
3. If services or probes are declared, `requires.service_protocol` lists at least one major.
4. `results.value.field` is a declared result field.
5. A module with more than one stage that jobs run (the cleanup stage does not count) implements `result.merge` (listed in `coordinator.capabilities`). The `campaign.tick.results` capability requires `campaign.tick`.
6. `goldens.compare = "verb"` requires the `golden.compare` capability.
7. With `runtime.kind = "uv"`, both `lock` and `python` are set.
8. A move rule names exactly one of `files` or `store`. A `rebuild` rule requires the `move.postflight` capability, and `coordinator.move.effects` requires at least one move verb.
9. Variant keys (runner, stages) and `bundle.platform_files` values are declared platforms or OSes of one. Coordinator variant keys are coordinator platforms or their OSes when `requires.coordinator_platforms` is set.
10. `requires.unsupported` never contradicts the allow-lists: a `runner` key is not a declared platform or the OS of one, and `coordinator` keys need `requires.coordinator_platforms` and are not in it.
11. `env` names (runner, coordinator, their variants) match `^[A-Z][A-Z0-9_]*$` and are never reserved: `OARBANK_*`, `PATH`, `HOME`, `USERPROFILE`, `SYSTEMROOT`, `TEMP`, `TMP`, `TMPDIR`, `LOCALAPPDATA`, `APPDATA`, the XDG base directories and the other variables the host sets ([platforms.md](platforms.md#per-platform-declarations)). Stage variant resources keep the stage's bounds.
12. A key older cores would ignore needs a `requires.core` range whose lower bound is at least the core that understands it ([versioning.md](versioning.md#additive-changes-within-manifest-1)):
    - **2.2:** the per-platform and placement keys (`requires.coordinator_platforms`, `requires.unsupported`, `requires.features`, `coordinator.env`, `coordinator.variants`, `runner.env` and runner variant `env`, `stages[].variants`, `stages[].placement`, `[placement]`, a `determinism_scope` other than `global` or `platform`, `bundle.platform_files`, `datasets.platform_bound`);
    - **2.3:** `stages[].determinism`, `stages[].default`, the coordinator capability `campaign.tick.results`, and the effects `datasets.update` and `datasets.delete` in any effects list (`coordinator.campaign_effects`, `operations[].effects`, `coordinator.move.effects`).
    - **2.4:** `stages[].bootstrap` and `datasets.pinned`.
    - **2.5:** `[[secrets]]`, `stages[].secrets`, the permission `secrets:read:self`, `sandbox.container_sets`, a
      stage reserving the agent's `gpu` pool, `runner.gpu.apis_any` (or a runner variant's), `services[].endpoint`,
      `services[].gpu`, `sandbox.folders`,
      `stages[].checkpoint`, `runner.checkpoint_grace_s`, the runner capability `checkpoint` and the view cell type
      `artifact_ref`.
    - **2.9:** a `sandbox.tools[]` entry with a `version` or an `arch` other than `any`
      ([sandbox.md](sandbox.md#host-tools)), and, in the settings schema, a key with `x-oarbank` scope `node`, a
      required key (`x-oarbank.required` or the schema's `required` list) or `x-oarbank.campaign`
      ([Settings](#settings)). `oarbank-sdk check`, `bundle build` and `bundle verify` apply the settings part, since
      the schema is a bundle file.
    - **2.10:** `sandbox.net.inbound`, `services[].listeners`, `[[workloads]]`, `requires.workload_protocol`, the
      coordinator capability `workload.report` and `coordinator.workload_effects`.
    - **2.11:** `stages[].cleanup`.
    - **2.12:** `sandbox.net.open`, `stages[].run_to_completion`, `stages[].exclusive`, `sandbox.host_session` and a
      stage reserving the `host_session` pool.
    - **2.14:** `sandbox.host_session.guests`, `sandbox.host_session.guest_only` and a stage reserving the `macos_guest`
      pool.

    Every entry of `requires.features` is one this SDK knows.
13. Every bundle path a node exec names (argv[0], or the script a `python` exec runs) reaches each platform that runs it under `bundle.platform_files`. `datasets.platform_bound` kinds are declared kinds.
14. `stages[].default` is set on at most one stage, a standalone one; when several stages are standalone, exactly one sets it. `stages[].determinism` is set only on standalone stages (neither `after` another nor depended on): a chain is one evaluation and compares as `results.determinism`. At least one stage compares (its effective determinism is `exact` or `within_tolerance`): goldens run only on such stages, and every module is certified on golden evidence.
15. `stages[].bootstrap` is set only on a standalone stage that is not the default stage, whose effective determinism is `none` and which reserves and needs no pools. A module with a bootstrap stage pins at least one dataset (`[[datasets.pinned]]`), pins need a bootstrap stage, and its `sandbox.net.mode` is `none` or `egress-allowlist`. Pinned dataset ids are unique; each pin's `kind` is a declared kind, its `platform` is set exactly when the kind is platform-bound and is a declared platform, its file paths are unique, and no two pins hold the same files ([Pinned datasets](#pinned-datasets)).
16. Secrets: names are unique; a stage lists only declared secrets, each once, and a bootstrap stage lists none; every
    declared secret reaches something (a stage or a workload lists it, or the coordinator has `secrets:read:self`).
17. Container sets: names are unique; each `key` is a bundle file holding one ECDSA P-256 public key (checked by
    `oarbank-sdk check` and bundle verification). A stage that reserves the `gpu` pool also reserves `containers`, and
    the runner declares `gpu.in_container = true` with `gpu.use` `shared` or `exclusive`
    ([sandbox.md](sandbox.md#gpu-passthrough)).
18. An endpoint service (`endpoint = true`) provides at least one pool (a job reaches it through a pool its stage
    reserves) or lists at least one listener (rule 22), and its `lifecycle` is `on_demand` or `always` (the agent never starts a `manual` service, so it could never
    hand it its channel). A service whose `gpu.use` is not `none` needs `[sandbox].devices.gpu = "compute"`.
19. `sandbox.folders` ids are unique, each with `access` `read` or `write` ([sandbox.md](sandbox.md#folders)).
20. A stage with `checkpoint` needs the runner capability `checkpoint`, and the capability needs at least one such
    stage; a bootstrap stage never sets `checkpoint`.
21. `gpu.apis_any` (the runner's, a runner variant's, a service's) is set only with `gpu.use` `shared` or `exclusive`: it
    places GPU work ([runner-protocol.md](runner-protocol.md#gpu-use)).
22. Inbound listeners ([sandbox.md](sandbox.md#inbound-listeners)): `sandbox.net.inbound` names are unique; each
    entry is listed in `listeners` by exactly one service or workload, and every name in a service's `listeners` is an
    entry, once;
    a service with `listeners` is an endpoint service with `lifecycle = "always"` (a listener is wanted for as long as
    the module is enabled on the node). An entry's `protocol` is `tcp`, `port_hint` 1024–65535, `max_conns` and
    `max_conns_per_ip` 1–65535, `new_conns_per_ip_per_s` and `max_bytes_per_s` above 0, `idle_timeout_s` 1–86400.
    `inbound` needs no network mode: answering an accepted connection is not egress. A workload may serve listeners
    too (rule 24).
23. **Lint** (warnings, not errors): an unknown `mix`; a stage `placement` on a stage without `after`; an unknown `determinism_scope`; a placement mix coarser than `determinism_scope` while `results.value` is set (values in one campaign would come from classes whose results are not comparable); stages receiving secrets while the network mode is `egress-any`; a `gpu.apis_any` entry no core detects yet (outside `cuda`, `directml`, `metal`, `opencl`, `rocm`, `vulkan`: such work is placed nowhere); a listener with `handover = "listen_fd"` whose service runs on a declared Windows platform (Windows nodes refuse it: `LISTENER_HANDOVER_UNSUPPORTED`). `oarbank-sdk check` prints them; `oarbank_sdk.manifest.lint` returns them.
24. Workloads ([Workloads](#workloads)):
    - names are unique among workloads and services (both appear as `<module>/<name>` in node reports);
    - a workload lists only declared secrets, each once; `identity = "per_node"` lists at least one (its seat is named
      by the node's values of them);
    - `gpu.use` other than `none` needs `[sandbox].devices.gpu = "compute"`, and `gpu.apis_any` needs `use` `shared` or
      `exclusive`;
    - `control` lists each item once; `pause_tolerance_s` above 0 needs `cooperative_pause` or `freeze_ok`. It defaults
      to 20 for a workload that declares either of them and to 0 otherwise (such a workload is never paused: it is
      throttled where it can be, lowered, or stopped); it is at most 600, the pause ceiling;
    - `listeners` name `[sandbox].net.inbound` entries (rule 22: each served by exactly one service or workload) with
      handover `connections` (a workload is handed its connections, never a listening socket);
    - `restart.backoff_max_s` is at least `restart.backoff_initial_s`;
    - declared workloads need `requires.workload_protocol` (and, rule 12, `requires.core >= 2.10`);
    - `reports = true` needs the coordinator capability `workload.report`, the capability needs a workload with
      `reports = true`, and `coordinator.workload_effects` needs the capability;
    - lint: a workload under `sandbox.net.mode = "egress-any"` while the module's platforms include Linux (Linux nodes
      cannot enforce that mode, so the core places such workloads on macOS and Windows nodes only), and workloads that
      receive secrets under `egress-any`.
25. `stages[].cleanup` is set on at most one stage: a standalone stage that is not the default stage and not a
    bootstrap stage, whose determinism is `none` or unset, which requires no capability, reserves and needs no pools,
    lists no secrets and sets no `checkpoint` or `placement`. A module has at least one other stage. The cleanup stage
    is not counted as standalone (rule 14) or as a stage for `result.merge` (rule 5), and it never compares
    ([Cleanup stage](#cleanup-stage)).
26. `stages[].exclusive` needs `run_to_completion = true`; a bootstrap or cleanup stage is never `run_to_completion`.
    `sandbox.net.open` lists each scope once, from `containers`, and `containers` needs `sandbox.containers` or
    `sandbox.container_sets`. Lint: a module that runs containers under a network mode other than `none` without
    `open = ["containers"]` (its containers have no network), a module with `open = ["containers"]` (full trust), and a
    run-to-completion stage that keeps checkpoints, whose `timeout_s` exceeds 1800 s, or whose runner is not
    `cancellable` (a release kills it).
27. Host sessions ([sandbox.md](sandbox.md#host-sessions)): `sandbox.host_session.pool` matches
    `^[a-z][a-z0-9-]{0,31}$` and `network` is `none` (default), `allowlist` or `open`; `allowlist` needs
    `sandbox.net.mode = "egress-allowlist"` (the same `allow` list applies). A stage that reserves the core pool
    `host_session` reserves exactly one token and needs `sandbox.host_session`; a module that requests it has at least
    one such stage. `host_session` is never in `needs_pools`, and bootstrap and cleanup stages never reserve it (rules
    15 and 25). No service provides `host_session`, `macos_guest`, `containers` or `gpu`.
28. macOS guests ([sandbox.md](sandbox.md#macos-guests)): `sandbox.host_session.guests` lists at most 4 distinct image
    names, each matching `^[a-z][a-z0-9-]{0,31}$`, and `guest_only` needs `guests`. A stage that reserves the core pool
    `macos_guest` reserves exactly one token, also reserves `host_session`, sets `run_to_completion = true`, and needs
    `guests`. `macos_guest` is never in `needs_pools`, and bootstrap and cleanup stages never reserve it (rules 15 and
    25). Lint: `guests` that no stage can use, a stage of a `guest_only` module that reserves `host_session` without
    `macos_guest` (its every command is refused), and a guest stage with less than 6 GB of memory.

A module may offer both forms of an evaluation. For example, render declares a single `eval` stage and a `render → score` chain; the operator's pipeline setting picks the form for jobs that name no stage. A module may also declare standalone utility stages (an ingestion `sync`, a `fetch` that provisions tools) and enqueue jobs that name them; it then marks its evaluation stage `default = true`.

## Run-to-completion stages

Host protection slows fleet work down when the owner needs the machine: it lowers a job, sends a cooperative runner a
thread count or a GPU duty, pauses it, and only then stops it. A slow run of most work is still a correct run. A stage
whose results are **wrong, not merely slow,** when the machine is shared (tests with real deadlines, benchmarks) marks
itself run-to-completion:

```toml
[[stages]]
name = "integration"
run_to_completion = true    # admit only at full speed; never lowered, throttled or paused
exclusive = "timing"        # optional: never beside another job of class "timing" on one node
```

- **Admission.** A job is granted only by a node at full speed: no active protection rule acting on fleet work, no
  pause, lowering, CPU or GPU cap or uplink hold, no memory pressure, no A/B measurement in progress. With `exclusive`,
  also only where no other job of a stage with the same class runs. Otherwise it waits, and explain names the reason
  (`WAITING_FOR_FULL_SPEED`, `EXCLUSIVE_CLASS_BUSY`).
- **During the run.** Protection never lowers, throttles, duty-cycles or pauses the job. If it must act, the agent
  stops the job (a checkpointing runner is asked for a checkpoint first) and requeues it: the attempt ends `preempt_rtc`,
  which is never charged to the job (no retry is used) or to the node.
- **The owner still wins.** The flag changes how fleet work yields (stop instead of slow), never whether it yields.
- **Use it rarely.** Such jobs wait for idle machines, so they queue longer on a fleet of personal computers. Keep them
  short: a release loses the work since the last checkpoint, or all of it. A result that is valid only for one
  continuous run should not declare `checkpoint`.
- Workloads cannot use it: they never complete. Goldens of such a stage run the same way.

## Stages that run before certification

A node runs a module's work only once the module is **certified** there: its doctor is healthy and its goldens passed
(golden jobs on the stages that compare). Certification is what lets a node's results count: it shows that the node
computes the module's comparable results exactly as the goldens expect. Two kinds of stage need no certification,
because the goldens say nothing about their results and no other node's result is ever checked against theirs:

- a **bootstrap stage** ([Pinned datasets](#pinned-datasets)): its output counts only when it is exactly the pinned
  datasets, which the host checks file by file;
- a stage that **compares nothing and needs nothing a node must prove**: its effective determinism is `none` (never
  replicated, compared, cached or golden-tested, rule 14) and it requires no capability (`requires.capabilities`) and
  no pool (`requires.pools`, `requires.needs_pools`). An ingestion `sync` that pulls a moving feed is the usual case.

`Manifest.certification_exempt(stage)` says which stages these are. Their jobs run on any node where the module's
runner starts (the agent ran its doctor and got a `DoctorOutput`), whatever the doctor's `health`: a module that is
`unhealthy` or `undetected` on a node is not certified there, but its exempt stages still run. A failed doctor check
gates only the stages that need what it proves: a check named after a capability (a probe's name, or a capability a
service provides) that fails takes that capability away from the module on that node, so a stage that requires it
waits there (`STAGE_CAPABILITY_MISSING`), and a stage that does not keeps running. Everything else is checked as for
any job (platforms, sandbox, secrets, placement, retries). A stage with `determinism = "exact"` or
`"within_tolerance"`, or one that needs a capability or a pool, always waits for certification: its result is
replicated, compared and served from the result cache, and only certified nodes' results may enter that.

Results of exempt stages are still judged by the module (`result.evaluate`) and fenced by job generation; they never
count toward certification. A node whose jobs keep failing trips its breaker as for any job, which revokes the module
there until its doctor runs again.

## Pinned datasets

A module that provisions its own tools or reference data (downloads from public origins) does it with a **bootstrap
stage**: on a fresh fleet its goldens mount those datasets, so the jobs that fetch them must run before any node is
certified.

```toml
[[stages]]
name = "fetch"
bootstrap = true            # runs where the module's runner starts, before the goldens pass
determinism = "none"        # never compared, cached or golden-tested
timeout_s = 3600
requires = { resources = { cpu = 1, mem_gb = 1.0 } }

[[datasets.pinned]]
dataset_id = "tool:gatk-4.5.0.0"
kind = "tool"
meta = { version = "4.5.0.0" }        # optional: the registered dataset's meta
files = [{ path = "gatk-package-4.5.0.0-local.jar", sha256 = "<64 hex>", size = 1234567 }]
```

- A bootstrap job runs with the bootstrap grants ([sandbox.md](sandbox.md#bootstrap-jobs)): the module's egress
  allowlist, its work directory and nothing else.
- Its result has an empty `payload` and one artifact per dataset it fetched, each holding exactly one pin's files
  ([runner-protocol.md](runner-protocol.md#bootstrap-results)). The host registers each such dataset itself (the
  pin's id, kind, meta, platform and files, owned by the module) and calls no module verb on the result. Anything
  else is refused with `pin_mismatch`, counted against the job and never against the node, and nothing is registered.
- `datasets.create` of a pinned id succeeds only with the pinned contents, so the module's own code may register a
  pinned dataset too.
- The pins are part of the manifest, so the bundle digest an operator installs and approves covers them.
- A job runs a bootstrap stage only when it names it (`jobs.enqueue` `stage`); its results never count toward
  certification.

## Cleanup stage

When a module leaves a node (the owner turned it off there, it is no longer in the node's release, or the node was
retired), the agent deletes what the module put there: its data directory, the datasets it cached and the container
images it pulled ([sandbox.md](sandbox.md#cleanup-runs)). The module's processes can only write there, so the core
needs no help from the module. A module that also holds state outside the node (a registration with an outside
service, a lease, a remote resource) declares a **cleanup stage** to release it:

```toml
[[stages]]
name = "release"
cleanup = true              # the agent runs it before it deletes the module's data on a node
timeout_s = 120             # at most 600 s
requires = { resources = { cpu = 0.5, mem_gb = 0.5 } }
```

- The agent runs it on the node, once, just before the deletion, with the cleanup grants
  ([sandbox.md](sandbox.md#cleanup-runs)) and the spec the runner protocol describes
  ([runner-protocol.md](runner-protocol.md#cleanup-runs)). No job ever runs it: `jobs.enqueue` refuses a job that
  names it.
- It is best effort. A run that fails, crashes or outlasts its timeout is logged and reported to the owner, and the
  deletion goes ahead anyway.
- It runs only on the platforms the stage's `requires.platforms` admits (every declared platform when empty), and
  only while the node still has the module's bundle.
- Most modules need none: the core already deletes everything on the node.

## Settings

A module's settings are the choices an owner makes for it: a VM size, a pipeline threshold, a gate's numbers. The
module declares each one in the JSON Schema file `[settings].schema` names, one property per setting:

```toml
[settings]
schema = "schemas/settings.schema.json"
```

```json
{
 "type": "object",
 "properties": {
  "vm_mem_gb": {"type": "number", "minimum": 2, "maximum": 64, "default": 8,
                "title": "VM memory", "description": "Memory the module's VM gets on a node.",
                "x-oarbank": {"scope": "node", "unit": "GB"}},
  "credits_per_round": {"type": "number", "minimum": 0,
                        "title": "Credit pool per round", "description": "For the gate's expected value.",
                        "x-oarbank": {"scope": "fleet", "unit": "credits", "required": true}}
 }
}
```

- **The property is the contract.** Its `type` (`boolean`, `integer`, `number`, `string`, `array` or `object`,
  optionally with `"null"`) and every JSON Schema constraint on it (`minimum`, `maximum`, `enum`, `pattern`,
  `maxLength`, `items`, `format`, ...) are what the core checks each value against, on every write. `default` must be
  valid itself. `title` is the label the owner reads (at most 80 characters; the key's name otherwise) and
  `description` its one line of help (at most 500). A name is lower-case letters, digits and `_`, starting with a
  letter, at most 64 characters; a schema declares at most 128 settings.
- **`x-oarbank`** says how the core treats it:

  | Field | Default | Meaning |
  |---|---|---|
  | `scope` | `"fleet"` | `fleet`: one value for the whole fleet, which the module's coordinator side reads (`host.settings.get`, `initialize`). `node`: a value the owner sets for the fleet, a node group or one node (the most specific wins); each node's runners, doctor and services receive it in `OARBANK_SETTINGS_FILE` |
  | `required` | `false` (or the schema's own `required` list) | The owner must set it: until a value exists the module's work waits (`SETTINGS_NOT_SET`) and its readiness checklist shows the step "Required settings". A required setting has no `default` |
  | `unit` | none | A short word shown beside the value (`GB`, `s`, `credits`) |
  | `advanced` | `false` | Shown under the module's Advanced disclosure |
  | `campaign` | `false` | A campaign of the module may override it while the campaign runs (`campaigns.create` or `campaigns.update` `settings`, or the owner on the campaign's page), bounded by the owner's locks. The campaign's value reaches that campaign's jobs only: a `node` key in their runners' `OARBANK_SETTINGS_FILE`, every key in `campaign.tick` (`campaign.settings`). Core 2.9 and later (`requires.core >= 2.9`, rule 12) |

- **What a process receives.** Runners, `doctor` and services get the node-scoped settings, resolved for their node:
  every `node` key with the owner's value, else its default (a key with neither is absent), and nothing else, in
  `OARBANK_SETTINGS_FILE` (`oarbank_sdk.settings.read()`). Bootstrap jobs get `{}`. The coordinator side gets every
  key at fleet scope the same way. A change to one module's setting never touches another module's.
- **Writes are validated.** The owner sets values in the module's Settings tab or with
  `oarbank settings set <key> <value> --module <module> [--node N | --group G]`. A module's own operations change
  its settings with the `module_settings.update` effect ([module-protocol.md](module-protocol.md#effects)): each key
  must be declared and each value valid, or the whole effect is refused; `null` resets a key to inherit.
- **Upgrades.** The core reads the schema of the module's current version (before it is enabled, the newest
  installed one). A key a new version drops keeps its values, unused, until the owner resets them or a later version
  declares it again; a value a new version's schema no longer accepts is dropped, and the module event names it.
- **The core's keys per module** are not yours to declare: `enabled` (the module on the fleet or on one node),
  `services.disabled`, `pipeline` and `replica_rate` exist for every module and are set as `[module] <key>`.
  `oarbank-sdk check` warns about a property with one of those names.
- **Credentials are never settings.** A property with `writeOnly`, `x-secret` or `x-oarbank.secret` is refused, and a
  name that looks like a credential gets a warning: declare it in [`[[secrets]]`](#secrets).

`oarbank-sdk check`, `bundle build` and `bundle verify` refuse a schema the core would not read, and the conformance kit
checks the fixtures' settings against it ([conformance.md](conformance.md)).

**Which core.** Cores before 2.9 stored a module's settings as one opaque object, so a schema that relies on a `node`
key, a required key or a campaign override needs `requires.core >= 2.9` ([cross-field rule 12](#cross-field-rules));
`oarbank-sdk check`, `bundle build` and `bundle verify` refuse it otherwise. Fleet keys with a `unit` or `advanced`
need no newer core.

**Migrating a module written for SDK 1.5 or earlier.** The core used to store a module's settings as one opaque
object. Now: (1) declare every key the module reads or writes in its settings schema, (2) mark those its runners or
services need on a node `"x-oarbank": {"scope": "node"}` (only those reach `OARBANK_SETTINGS_FILE`), (3) move any
credential to `[[secrets]]`, (4) drop a `pipeline` property (the core's `[module] pipeline` replaces it). An
undeclared key in `module_settings.update` is refused, and values an owner set before are kept only for declared keys
that validate.

## Secrets

A credential (an API key for a model provider, a token for a private package registry, a licence key) is a secret,
never a setting:

```toml
[[secrets]]
name = "llm_api_key"
description = "API key for the model provider the agent harness calls"

[[stages]]
name = "attempt"
secrets = ["llm_api_key"]            # only this stage's runner receives it
```

- **The owner sets it** through the core (`oarbank secret set <module> <name> [--node N]`, or the module's Settings
  page), for the module or for one node; a node's own value wins. The core stores it encrypted, and no page, API read,
  plan, audit row, export or error message ever shows it: only whether it is set, a fingerprint and when it changed.
- **Delivery.** Only the runners of stages that list it, and workloads that list it, get it, in
  `OARBANK_SECRETS_FILE`: an owner-only file inside the job's work directory, deleted with it
  ([runner-protocol.md](runner-protocol.md#environment); `oarbank_sdk.secrets.get`), or in the workload's private
  directory, deleted when the run ends ([workload-protocol.md](workload-protocol.md#environment);
  `oarbank_sdk.workload.secrets`). Other stages, services, probes, doctor and bootstrap jobs never do. A job waits
  (`SECRETS_NOT_SET`) on a node with no value for a secret its stage lists, and so does a workload's seat.
- **The coordinator side** reads the module's value with `host.secrets.get` only when `coordinator.permissions` lists
  `secrets:read:self` ([module-protocol.md](module-protocol.md#host-callbacks-module--host)). Few modules need it; a
  value a verb puts in a spec reaches every stage, which the conformance kit refuses.
- **Redaction** of exact values in captured logs is a safety net, not a guarantee: never log a value, write it into
  results or artifacts, or pass it on a command line.
- **Pair it with an egress allowlist** naming only the service the key is for, so a leaked key can reach only that host.
- Coordinator moves carry secrets re-encrypted for the new coordinator; the move preview lists them by name.

## Workloads

Some work is a long-running process that is the work itself: a node of a peer-to-peer network, a pool worker, an
inference provider. Declare it as a workload; the owner assigns it to nodes, and the agent runs it there through the
[workload protocol](workload-protocol.md):

```toml
[requires]
core = ">=2.10,<3"
workload_protocol = [1]

[[workloads]]
name = "worker"
exec = ["python", "-I", "{bundle}/worker.py"]     # the agent appends `run` or `status`; usually the SDK's supervisor shim
seat = "node"                     # one seat per assigned node; "fleet": the owner asks for a count and the core places them
identity = "none"                 # "per_node": the seat is named by the node's values of its secrets (at most one node runs it)
secrets = []                      # declared secrets this workload receives (only it, of all the module's processes)
resources = { cpu_cores = 2, mem_gb = 1.0 }
control = ["cooperative_throttle", "freeze_ok"]
pause_tolerance_s = 20            # the longest pause its peers survive: protection stops it instead of pausing longer
stop_timeout_s = 30               # from the stop request to the kill
restart = { backoff_initial_s = 10, backoff_max_s = 600, max_failures = 5, jitter = "full" }
health = { period_s = 15, timeout_s = 5, failures = 3 }    # the `status` op; absent: a running process is healthy
reports = true                    # its report events reach the module's workload.report verb

[coordinator]
capabilities = ["workload.report"]
workload_effects = ["store.write"]
```

- **Not a job.** A workload has no leases, results, goldens or retries elsewhere: it runs where it is assigned, in the
  module sandbox with the module's approved grants, in a process container of its own, until it is unassigned or held.
- **Seats.** `seat = "node"`: the owner assigns it to nodes (`workloads.assign`). `seat = "fleet"`: the owner asks for a
  count and the core places the seats once, on eligible nodes; it never moves one on its own. With `identity =
  "per_node"` a seat runs only under a coordinator lease with a fence, named by the node's values of the workload's
  secrets, so two nodes given the same key compete for one seat; every such secret must be set for the node itself.
- **Host protection** treats a running workload as fleet work with its own ladder: no new start while work is not
  admitted, then the `threads` hint (`cooperative_throttle`), then lower, then pause (`cooperative_pause` through the
  control document, or `freeze_ok`) for at most `pause_tolerance_s`, then stop and hold for as long as the cause lasts.
  A workload that declares neither pause item is never paused.
- **Network-heavy.** `resources.network = "heavy"` says the workload moves a lot of data over the node's internet line.
  At a site it counts against the site's budget of network-heavy work, and while a protected process at the site is in
  an upload phase the agent pauses it on every node of the site (`cooperative_pause` or `freeze_ok`, at most
  `pause_tolerance_s`), or stops and holds it until the phase ends ([Network-heavy stages](#network-heavy-stages)).
- **Secrets** a workload lists reach only that workload, in an owner-only file deleted when its run ends ([Secrets](#secrets)).
- **Reports.** With `reports = true` the workload's `report` events reach the coordinator's `workload.report` verb, whose
  effects are limited to `coordinator.workload_effects`, the module's own records (`store.*`, `files.*`)
  ([module-protocol.md](module-protocol.md#workload-reports)).
- `oarbank_sdk.workload.Supervisor` wraps a third-party daemon as a workload; `oarbank-sdk conform` runs the workload
  suite ([conformance.md](conformance.md)). The how-to: [workloads.md](../docs/workloads.md).

## Portable checkpoints

A long job on a machine people also use may be paused or moved by host protection. A runner that keeps **portable
checkpoints** loses only the work since its last one:

```toml
[runner]
capabilities = ["cooperative_pause", "checkpoint"]
checkpoint_grace_s = 120          # from a checkpoint-then-stop request to the kill

[[stages]]
name = "train"
checkpoint = { max_mb = 4096, min_interval_s = 600 }
```

- The runner announces each checkpoint with a `checkpoint` event naming its files; the agent takes them away and
  uploads them (at most `max_mb`, at most one per `min_interval_s`), and the coordinator keeps the job's latest.
- When protection would evict the job, the agent asks for a checkpoint first (`stop` with `checkpoint` in the control
  document) and waits `checkpoint_grace_s`.
- The job's next attempt, on any node, starts with the checkpoint under `<W>/checkpoint/` and `resume` in its spec
  envelope ([runner-protocol.md](runner-protocol.md#checkpoints)). A resumed attempt must give the same result as an
  uninterrupted one; the conformance kit replays an interrupted run to check it.

## Network-heavy stages

Nodes that share one internet line slow each other's large transfers, and an owner's own program may have to upload on
time. The owner groups such nodes into a **site** with an uplink budget; a stage whose jobs move a lot of data over the
line themselves says so:

```toml
[[stages]]
name = "publish"
requires = { resources = { cpu = 1, mem_gb = 1.0, network = "heavy" } }
```

- At a site, such a job is admitted only while the site runs fewer network-heavy jobs than its budget allows, and never
  while a protected process at the site is in an upload phase (explain names `SITE_UPLINK_BUSY` or
  `SITE_UPLINK_BUDGET`).
- While such a phase lasts, the agent pauses the job on every node of the site: through `pause` in the control document
  (`cooperative_pause`) or a freeze (`freeze_ok`); a runner that can do neither is released (`preempt_site`, requeued,
  never charged). A job paused longer than its node's longest pause is released the same way.
- The agent's own transfers for a job (staging datasets, uploading results and checkpoints) are paced and paused by the
  site without any declaration; `network` is for traffic the job makes itself.
- `normal` (the default) changes nothing. The spec envelope's `resources` carries the value. Cores before 2.10 ignore
  it: the job then runs as any other.

## Declarative UI: formats and templates

Module UI is data. Core templates render it and escape it, and no module HTML or JS is ever executed.

- **Field formats** are one of these:

  | Format | Renders as |
  |---|---|
  | `.Nf` | fixed-point, N decimals |
  | `.Ne` | exponent notation, N decimals |
  | `.N%` | percentage, N decimals |
  | `d` | integer |
  | `,d` | integer with thousands separators |
  | `s` | string |
  | `.Ns` | string truncated to N characters |

  N is one or two digits.
- **`digest_line`** is plain text with `{field}` or `{field:FORMAT}` placeholders (field names in lower snake case), and `{{`/`}}` for literal braces. Nothing else is allowed.
- **`icon`** comes from a fixed set: `cpu`, `gpu`, `dna`, `chart`, `flask`, `cube`, `bolt`.

## What a manifest cannot declare

- **Host protection:** exemptions, priority over the owner's protected processes, or node selection by identity. Protection is owner-set only (see the public-surface statement).
- **Secret values.** A manifest declares secrets by name; only the owner sets their values.
