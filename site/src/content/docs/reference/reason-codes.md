---
title: Reason codes and alerts
description: What each code from oarbank explain, a job's attempts, a node's protection log and an alert means, how severe it is and what to run to fix it.
type: reference
core: '2.14.5'
sidebar:
  order: 2
---

Oarbank explains itself with codes. `oarbank explain job <id>` and `oarbank explain node <id>` answer with the
scheduler's own codes, every attempt ends with one, host protection logs one for each action, and alerts name a rule.
These tables are generated from the core's contracts (`oarbank.contracts`) for Oarbank 2.14.5.

Severity runs from P1 (information) to P5 (needs a person now). A **remedy** is an operation you can run with
`oarbank op <operation> <target>` (preview it with `--dry-run`), or its matching command in
[the command-line reference](/oarbank/reference/cli). Module codes look like `<module-short>/<code>`.

## New in 2.14

### macOS guests

A job of a stage that runs commands in a macOS guest
([Give a module macOS guests](/oarbank/operate/host-session-pools#give-a-module-macos-guests)) can also wait with this
one.

| Code | Meaning | What you do |
|---|---|---|
| `MACOS_GUEST_IMAGE_MISSING` | An image the module names is missing on the node | An administrator builds it on the Mac: `sudo oarbank-node macos-guest build <name>` |

## New in 2.13

What the codes added in 2.13 mean for you, and what to do. The full messages are in the tables below.

### Declared host-session pools

A pool you declare from the coordinator ([Give a module host sessions](/oarbank/operate/host-session-pools#declare-a-pool-from-the-coordinator))
is made by root on the Mac only after you sign the node's statement. While it is not there, a job that needs it says
why instead of `HOST_SESSION_POOL_MISSING`. The same codes answer a pool operation that is refused.

| Code | Meaning | What you do |
|---|---|---|
| `HOST_SESSION_POOL_APPLYING` | The pool is declared for the node but not applied yet: its statement waits for your signature, or is signed and root has not reported it | `oarbank node sign <node>`; then wait for the node's next report |
| `HOST_SESSION_POOL_FAILED` | Root on the node could not apply the declared pool; the message carries the error | Read it on the node page's Host sessions card or in `oarbank host-session pool list <node>`; change or remove the pool and sign again |
| `HOST_SESSION_POOLS_FORBIDDEN` | The node keeps its host-session pools local (`host_session_pools = local`, which its managed policy can force) | Make the pool on the Mac with `sudo oarbank-node host-session-pool create`, or set `host_session_pools` to `declared` where the policy allows it |
| `HOST_SESSION_POOLS_UNSIGNED` | The fleet does not sign, and root accepts only a statement signed by the owner keys it pins | Turn release signing on, or make the pool on the Mac |

## New in 2.12

What the codes added in 2.12 mean for you, and what to do. The full messages are in the tables below.

### Host sessions

A job of a stage that holds a host session waits with one of these until a node can give it a session
([Give a module host sessions](/oarbank/operate/host-session-pools)).

| Code | Meaning | What you do |
|---|---|---|
| `HOST_SESSION_NOT_ASSIGNED` | The module is not assigned host sessions on the node, or the node has not applied the signed statement yet | `oarbank host-session assign <node> <module>`; with release signing on, sign the node's statement |
| `HOST_SESSION_POOL_MISSING` | The node has no pool of the name the module asks for, or its root helper is not running | Declare the pool (2.13: `oarbank host-session pool set <node> <pool> --slots N`, then sign), or on the Mac: `sudo oarbank-node host-session-pool create <pool> --slots N`; `oarbank-node doctor` shows the helper |
| `HOST_SESSION_NETWORK_UNENFORCED` | The node's packet filter did not prove the session network the module asks for (`none`, `allowlist` or `open`) | Nothing: the job runs on a node that proved it; `oarbank host-session list` shows each node's proved modes |
| `HOST_SESSION_DISABLED` | `host_sessions` is off on the node, or its managed policy forces it off | Turn the setting on for the node, unless the policy is meant to forbid it |
| `HOST_SESSION_OPEN_NETWORK_OFF` | The session asks for open network and open network is off on the node | `oarbank open-network resume --node <node>`, or turn `open_network` on, if you want it there |
| `HOST_SESSION_UNSUPPORTED` | The node runs no host sessions: another OS, a personal install, or an agent older than 2.12 | Use a Mac with a system install of 2.12 or later |
| `HOST_SESSION_BUSY` | Every slot of the pool is in use | Nothing: it starts when a slot is free; make a bigger pool for more at once |
| `HOST_SESSION_UNAVAILABLE` | An attempt was released: the pool could give it no slot (one being cleaned, or the helper stopped); requeued | Nothing, usually; if it repeats, run `oarbank-node doctor` on the node |

### Open network

These are the container broker's answers to a module's runner; you see them in a job's failure and logs, not as
reason codes.

| Code | Meaning | What you do |
|---|---|---|
| `network_not_granted` | A container asked for network and its module version has no approved `open = ["containers"]` grant | Install and approve a version of the module that declares it, if you trust it with any address ([Open network for containers](/oarbank/operate/containers#open-network-for-containers)) |
| `network_disabled` | Open network is off on the node or the fleet (`oarbank open-network disable`, or `open_network` off): the request was refused, or a running container was stopped | `oarbank open-network resume --node <node>` or `--all`, if you want it back |

### Run-to-completion jobs

| Code | Meaning | What you do |
|---|---|---|
| `WAITING_FOR_FULL_SPEED` | A run-to-completion job waits for a node where nothing in host protection acts on fleet work | Nothing: it starts when a node is at full speed (the node page says why one is not) |
| `EXCLUSIVE_CLASS_BUSY` | A run-to-completion job waits: another job of its exclusive class runs on that node | Nothing: it starts when that one ends, or on another node |
| `PREEMPT_RTC` | A run-to-completion job was stopped instead of slowed, because host protection had to act; requeued | Nothing: never charged to the job or the node |
| `RTC_STOP` | The agent released run-to-completion jobs instead of slowing them | Nothing |

## New in 2.11

What the codes added in 2.11 mean for you, and what to do. The full messages are in the tables below, except for
`E_RETIRED` (a node's status) and `adopt_refused` (the error an approval answers with), which are not reason codes.

### Containers

| Code | Meaning | What you do |
|---|---|---|
| `CONTAINERS_STOPPED` | `containers = on_demand` and the node's container runtime is stopped: it starts when container work waits for it and the running runtimes are busy | Nothing: the work runs there once the VM is ready ([Containers on nodes](/oarbank/operate/containers)) |
| `CONTAINERS_DISABLED` | `containers = off` on the node: its container stages run elsewhere | Set `containers` to `on_demand` or `always` on the node to run them there |

### Module data

| Code | Meaning | What you do |
|---|---|---|
| `MODULE_DATA_SCHEDULED` | A module left the node (turned off there, no longer in its release, the node retired, purged): what it left is deleted at the time shown | Nothing, or turn it back on to keep it; `oarbank module purge <module> --node N` deletes it now |
| `MODULE_CLEANUP_FAILED` | The module's cleanup stage failed on the node; its data was deleted anyway | Report it to the module's author, or release what the module held outside the node yourself |
| `DISK_CACHE_OVER_CAP` | The node's dataset cache is over its `disk_gb` cap, and what is left is in use by its jobs or wanted by pending work | Raise `disk_gb`, or let the jobs finish |

### Session helpers and retired nodes

| Code | Meaning | What you do |
|---|---|---|
| `PROTECTION_SESSION_HELPER_OUTDATED` | A person's session helper runs another version than the installed agent; the agent asks it to exit so the installed one starts | Nothing, usually; if it stays, install the node package again, which replaces old helpers |
| `E_RETIRED` | Shown by `oarbank-node status` on a node the owner retired: its agent stopped its work and waits | `oarbank-node leave`, then join again to make it a node ([Remove a node](/oarbank/operate/update-and-remove#remove-a-node)) |
| `adopt_refused` | `oarbank node approve … --adopt-settings-from` was refused: the old node is retired, still online, not a node this machine looks like, or the request already proves a node's key | Approve the machine without carrying settings over, or wait until the old node is offline ([Adding machines](/oarbank/operate/adding-machines)) |

`release_awaiting_owner` no longer opens for a platform no enabled module runs on: its release is empty and needs no
signature.

## New in 2.10

What the codes added in 2.10 mean for you, and what to do. The full messages are in the tables below.

### Inbound listeners

| Code | Meaning | What you do |
|---|---|---|
| `LISTENER_UNAVAILABLE` | A listener assigned to the node is not open; the detail names why (no grant, nothing serves it, the kill switch, managed policy, `strict_yield`, a port the OS refused) | Follow the fix for that reason in [Make a node reachable](/oarbank/operate/make-a-node-reachable#when-a-listener-stays-closed) |
| `PORT_TAKEN` | The router forwards the listener's external port to another device | Free it on the router, choose another external port, or allow a fallback range (`oarbank listener set … --fallback next_free:A-B`) |
| `NO_MAPPING_PROTOCOL` | The router accepts no automatic port mapping | Turn on UPnP or NAT-PMP, or forward the port by hand and set `--mapping manual` |
| `DOUBLE_NAT` | The machine is behind two routers | Bridge mode on the outer device, a forward on both, or another machine |
| `CGNAT` | The provider shares one public address among many customers | Ask for a public IPv4 address, use IPv6, or run the module elsewhere |
| `MAPPED_UNREACHABLE` | Mapped, but connections from outside do not arrive | Check the router's own firewall and whether the provider blocks inbound ports; `oarbank listener probe` checks again |
| `FIREWALL_BLOCKED` | This machine's firewall blocks the agent | `sudo oarbank-agent firewall allow` on the node |

### Workloads

| Code | Meaning | What you do |
|---|---|---|
| `WORKLOAD_UNASSIGNED` | The workload is not assigned to this node | `oarbank workload assign <module>/<workload> --node N` |
| `WORKLOAD_SEAT_ELSEWHERE` | Its identity's seat is held by another node | Nothing, or unassign it there; two nodes given one key share one seat |
| `WORKLOAD_SEAT_LEASE_EXPIRED` | The node lost word from the coordinator past the 30-minute lease (often a long sleep): stopped | Nothing: it asks for the seat again when it reconnects |
| `WORKLOAD_SECRETS_NOT_SET` | A secret it receives has no value for this node | `oarbank secret set <module> <name> --node N` |
| `WORKLOAD_IDENTITY_SHARED` | A per-node identity's secret is set for a group or the whole module | Set it for each node instead |
| `WORKLOAD_HELD` | Host protection keeps it down for now | Nothing: it starts again when the cause clears |
| `WORKLOAD_WITHDRAWN` | It failed too many times in a row (alert `workload_withdrawn`) | Read its last error and log tail, fix the cause, `oarbank workload restart` |
| `WORKLOAD_NO_CONTAINMENT` | The node cannot contain a workload (Linux without a delegated cgroup) | Use another node |
| `WORKLOAD_POLICY_OFF` | The node's `workloads` setting is off | Turn it on, unless a managed policy forces it off |
| `WORKLOAD_NOT_OFFERED` | It cannot run on this node (module not enabled, platform, `egress-any` on Linux, a retired node) | Enable the module, or choose another node |
| `WORKLOAD_NODE_NOT_ACTIVE` | The node is paused or draining | `oarbank node state <node> active` |

The protection codes `WORKLOAD_PAUSE`, `WORKLOAD_RESUME`, `WORKLOAD_LOWER`, `WORKLOAD_RESTORE`, `WORKLOAD_THROTTLE`,
`WORKLOAD_HOLD`, `WORKLOAD_PAUSE_TOLERANCE`, `WORKLOAD_RELEASE`, `WORKLOAD_STOP` and `MEMORY_HARD_FLOOR_WORKLOAD` record
what host protection did to a workload ([Workloads](/oarbank/operate/workloads#host-protection-and-workloads)).

### Sites

| Code | Meaning | What you do |
|---|---|---|
| `SITE_UPLINK_BUSY` | A network-heavy job waits: its site holds such work while a protected program there uploads | Nothing: it starts when the phase ends |
| `SITE_UPLINK_BUDGET` | A network-heavy job waits: the site already runs as many as its budget allows | Raise the budget: `oarbank sites update <site> --heavy-jobs N` |
| `PREEMPT_SITE` | A network-heavy job was released for its site (it could not pause, or paused too long) | Nothing: requeued, never charged |
| `TRANSFER_PAUSED`, `TRANSFER_RESUMED`, `SITE_PAUSE`, `SITE_RESUME` | The agent paused and resumed transfers and network-heavy jobs for the site | Nothing |

### Protection, co-tenancy and the GPU duty

| Code | Meaning | What you do |
|---|---|---|
| `PROTECTION_SOURCE_UNREADABLE` | A rule's source cannot be read by the agent: fleet work under the rule is held back | Fix the path or its permissions, or move the file where the agent's account can read it |
| `PROTECTION_SOURCE_NEEDS_HELPER` | A rule's source is in a person's home and no session helper reports it (nobody logged in) | Log in, or put the source outside the home |
| `PROTECTION_PHASE_ON`, `PROTECTION_PHASE_OFF` | A `during` phase began or ended, and how it was seen | Nothing |
| `GPU_NOT_CERTIFIED` | `gpu_jobs = "certified"`, but no valid certificate covers the rules that hold GPU work back: GPU work waits | `oarbank protection ab sweep <node> --rule <id>` |
| `AB_STARTED`, `AB_ON`, `AB_OFF`, `AB_IDLE`, `AB_FINISHED` | A harness run started, switched windows, ended | Read the report: `oarbank protection ab show <run>` |
| `AB_REFUSED` | The node refused a harness run (the detail says why) | Fix what it names and start again |
| `GPU_DUTY_START`, `GPU_DUTY_BASELINE`, `GPU_DUTY_GROW`, `GPU_DUTY_HALVE`, `GPU_DUTY_CLAMP` | The duty governor's budget steps | Nothing |
| `GPU_DUTY_TAKE_BACK` | The budget went to 0 (harm over twice the target, a collapse, the memory guard, an unreadable source) | Nothing: after the lockout it grows back a step at a time |
| `GPU_DUTY_EXCEEDED` | A unit kept the GPU busier than its duty: held, and on the third time in an hour stopped, its module not trusted for an hour | Report it to the module's author: its runner does not hold its `gpu_duty` |
| `GPU_DUTY_UNVERIFIED` | A unit's GPU time cannot be read, so its duty cannot be checked: held | Nothing on that node: `certified` needs per-process GPU time |
| `DELEGATE_PAUSE`, `DELEGATE_RESUME`, `DELEGATE_LOWER`, `DELEGATE_RESTORE` | Protection paused, resumed, lowered or restored [delegated processes](/oarbank/operate/delegated-processes) | Nothing |
| `DELEGATE_PAUSE_LIMIT` | Delegated processes reached the longest pause: resumed and lowered instead, never stopped | Nothing |

### New alerts

`listener_unreachable` (P3), `listener_saturated` (P4) and `workload_withdrawn` (P3) are new; their runbooks are in
the table below.

## Alerts

A rule with a pending period notifies only if its condition outlives it; a flap rule turns N trips per window into one
`<rule>:flapping` alert. P5 alerts re-notify every 30 minutes until acknowledged or snoozed. Acknowledge with a verdict:
`oarbank alerts ack <id> --useful` or `--noise`. `oarbank alerts precision` is the monthly review.

| Rule | Severity | Pending | Flap | Runbook |
|---|---|---|---|---|
| `audit_chain_broken` | P5 | 0 min | – | The audit hash chain does not verify: compare with the off-host digest copy before trusting the log. |
| `audit_copy_failed` | P3 | 0 min | – | The off-host copy of the audit digests failed: check the `audit_digest_copy` command (ssh key, destination); the chain itself is fine. |
| `breaker` | P3 | 15 min | 3 in 60 min | Repeated job failures on one node: open the node's failures and attempt logs; the node re-doctors on its own. If it keeps tripping, quarantine it. |
| `certifying_stuck` | P3 | 0 min | – | Golden jobs have not finished: is the node asleep or yielding? Check its goldens on the node page; `nodes.recertify` retries. |
| `coordinator_platform_unsupported` | P4 | 0 min | – | The coordinator moved to a platform this module's coordinator side does not run on (requires.coordinator_platforms), so the module was disabled. Install a version that supports this platform and enable it, or move the coordinator back. |
| `coordinator_update_rolled_back` | P4 | 0 min | – | The coordinator's own update failed its probation and was restored from its snapshot: data written during the probation is gone. Read the coordinator card on the Updates page and coordinator-result.json in the coordinator's updates directory; the rollout is halted. |
| `dispute` | P4 | 0 min | – | Replicas disagree and no third node can break the tie: the job is quarantined. Retry it once another node is certified. |
| `doctor_failed` | P3 | 5 min | – | A module's doctor check fails on the node: see the failing checks on the node page, fix the dependency, then run the doctor. |
| `golden_failed` | P4 | 0 min | – | Golden jobs keep failing: compare the golden results with the expected values; a module or tool change may need a new version. |
| `invariant` | P5 | 0 min | – | A safety invariant failed: the condition is latched. Read the message on the Verify page; resolving needs a note. |
| `listener_saturated` | P4 | 0 min | 3 in 60 min | A listener refuses connections at its caps (the listener's connection cap, or the per-address cap). If the clients are legitimate, drop a limit lowered on the node or raise the module's ceilings in a new version; if not, narrow the listener's allowed addresses (oarbank listener set <node> <key> --allow ...). |
| `listener_unreachable` | P3 | 10 min | – | A module's inbound listener cannot be reached from the internet for 10 minutes (router port taken, two routers, carrier-grade NAT, no mapping protocol, a firewall). Read the listener's result and fix on the node page's Network card (oarbank listener show <node> <key>); Check now probes it again. It resolves when a probe reaches it. |
| `module_host_down` | P4 | 0 min | – | A module's coordinator process is down: completions wait (nothing is charged). See the module's health page and stderr; restart it. |
| `no_golden` | P4 | 0 min | – | The module returned no goldens for this node class: it cannot be certified. Fix the module's golden.list or its settings. |
| `node_offline` | P3 | 0 min | – | Check the machine is awake and reachable, then that its agent service (dev.codonic.oarbank.agent) runs: launchctl on macOS, systemctl on Linux, the service manager on Windows. Leases were already requeued. |
| `pinned_dataset_conflict` | P3 | 0 min | – | A bootstrap job brought a module's pinned dataset, but another dataset with other files is registered under its id (often a hand registration), so it was left as it is. Delete that dataset; the next bootstrap job registers the pinned one. |
| `placement_rebound` | P2 | 0 min | – | A unit of work with rebind = "if-stranded" moved to another platform class because its class had no eligible node; its finished jobs run again there. Nothing to do unless the move was unwanted. |
| `placement_stranded` | P3 | 0 min | – | A unit of work is bound to a platform class with no eligible node left: bring a node of that class back (online, certified), or move the campaign with campaigns.rebind_platform; its finished jobs run again in the new class. |
| `protection_flapping` | P3 | 0 min | – | A protection rule escalates and relaxes too often: widen its thresholds or timing in the node's protection editor. |
| `protection_probe_harm` | P3 | 0 min | – | Fleet work measurably slowed a protected process: consider strict_yield on that node or a tighter rule. |
| `quarantined` | P4 | 0 min | – | The node gave wrong answers (dispute lost or nondeterminism): its results were invalidated. Investigate before clearing the quarantine. |
| `release_awaiting_owner` | P3 | 5 min | – | A release holding module code waits for the owner's signature, so its nodes get no new module code (an enrolled node gets no first release). A platform no enabled module runs on never raises it: its release is empty and needs no signature. On the machine that holds the owner key run the command the alert names: `oarbank release sign <release> --promote` for a platform's release, `oarbank release sign <release>` for a canary or pinned node's own. `oarbank release list` shows every waiting release. The alert clears once the release is signed and current, or a newer build replaces it. |
| `revoked` | P4 | 0 min | – | A golden mismatch revoked the module on the node: its results are not trusted until it re-certifies. Check the node's tools. |
| `rollout_halted` | P4 | 0 min | – | A rollout stopped granting updates: its ring's failure budget was exceeded, the fleet was unhealthy at a ring's start, the coordinator's own update failed, or an operator halted it. Read the reason on the Updates page (`oarbank update status`), look at the failed nodes' errors and runner logs, then resume it or roll it back. |
| `rollout_rolled_back` | P4 | 0 min | – | A rollout is being rolled back: the nodes it moved reinstall the release they ran. Watch the rollback on the Updates page; a node without the previous release imported is skipped and needs its old package by hand. Find why the release failed before starting it again. |
| `secret_unreadable` | P3 | 0 min | – | A module secret is stored but this coordinator cannot decrypt it (a backup restored or a home copied to another machine, whose secrets key stayed behind): set it again with `oarbank secret set`. Jobs needing it wait with SECRETS_NOT_SET. |
| `update_available` | P4 | 0 min | – | A signed fleet release is ready and update_auto is notify: open the Updates page, review the plan (Update fleet) and start it, or `oarbank update plan <version>` then `oarbank update start <version>`. It clears once a rollout of it starts or a newer release replaces it. |
| `update_node_stuck` | P3 | 0 min | – | A node has been draining, installing or confirming an update for over 45 minutes and still holds a rollout slot. Check the node: a job that will not finish (drain), the update runner's log in <system data>/update/logs, or an agent that never confirmed. Skip it (`oarbank update skip <node>`) to free the slot. |
| `workload_withdrawn` | P3 | 0 min | – | A workload failed again and again on the node and was withdrawn: read its last error and log tail (the module's Workloads tab, `oarbank workload logs`), fix the cause (a secret, a setting, the module), then `oarbank workload restart` it. The alert clears once it runs again. |

## Reason codes

The **Node / job fault** column says whether the code counts against the node and against the job. **End reasons** are
the values the agent and the coordinator write on an attempt that ended with the code.

### job_pending

| Code | Message | Severity | Node / job fault | Remedies | End reasons |
|---|---|---|---|---|---|
| `NO_ELIGIBLE_NODE` | No node can run this job right now | P1 | – | `jobs.set_priority` | – |
| `QUEUED_BEHIND` | Eligible, but behind {ahead} higher-priority jobs | P1 | – | `jobs.set_priority` | – |
| `DEPENDENCY_UNMET` | Waiting for stage {stage} (job {job_id}) | P1 | – | – | – |
| `CAMPAIGN_PAUSED` | Campaign {campaign} is not running | P1 | – | `campaigns.resume` | – |
| `CAMPAIGN_SETTING_HOLDS` | Its campaign's settings hold its jobs here: {setting} ({have}) | P1 | – | `settings.apply` | – |
| `OARBANK_PAUSED` | The fleet is paused | P1 | – | `fleet.resume` | `fleet_halt` |
| `BACKOFF` | Retrying after {seconds} s (backoff) | P1 | – | – | – |
| `POOL_EXHAUSTED` | No free {pool} token ({free} free, {need} needed) | P1 | – | – | – |
| `POOL_ABSENT` | The node offers no {pool} pool | P1 | – | – | – |
| `CONTAINERS_DISABLED` | Containers are off on this node (containers = off): its container stages run elsewhere; set containers to on_demand or always there to run them | P1 | – | `settings.apply` | – |
| `CONTAINERS_STOPPED` | The node's container runtime is stopped (containers = on_demand): it starts when container work waits for it and the fleet's running runtimes are busy, in about {seconds} s | P1 | – | – | – |
| `HOST_SESSION_DISABLED` | Host sessions are off on this node (host_sessions = off, or the machine's managed policy): its host-session stages run elsewhere | P1 | – | `settings.apply` | – |
| `HOST_SESSION_NOT_ASSIGNED` | Module {module} is not assigned host sessions on this node (or the node has not applied the signed statement yet) | P1 | – | `hostsessions.assign`, `nodes.sign_statement` | – |
| `HOST_SESSION_UNSUPPORTED` | This node runs no host sessions ({detail}): they need a macOS system install of core 2.12 or later | P1 | – | – | – |
| `HOST_SESSION_POOL_MISSING` | This node has no host-session pool {pool} for {module}, or its root helper is not running (declare the pool, or oarbank-node host-session-pool create on the node) | P1 | – | `hostsessions.pool_set` | – |
| `HOST_SESSION_POOLS_UNSIGNED` | Declared host-session pools need owner signing: root on the node accepts only a statement signed by the owner keys it pins, and this fleet does not sign | P1 | – | – | – |
| `HOST_SESSION_POOLS_FORBIDDEN` | This node keeps its host-session pools local (host_session_pools = local, a machine's managed policy can force it): they are made on the machine | P1 | – | – | – |
| `HOST_SESSION_POOL_APPLYING` | Host-session pool {pool} is declared for this node but not applied yet ({detail}): sign the node statement, then root on the node makes it | P1 | – | `nodes.sign_statement` | – |
| `HOST_SESSION_POOL_FAILED` | The node's root job could not apply the declared host-session pool {pool}: {detail} | P1 | – | `hostsessions.pool_set`, `hostsessions.pool_remove` | – |
| `HOST_SESSION_NETWORK_UNENFORCED` | This node cannot enforce the host-session network {network} for pool {pool} (its packet filter did not prove it): the job runs only where it can | P1 | – | – | – |
| `HOST_SESSION_OPEN_NETWORK_OFF` | Open network is off on this node (the owner's kill switch or the open_network setting): its open host sessions run elsewhere | P1 | – | `network.resume_open`, `settings.apply` | – |
| `HOST_SESSION_BUSY` | Every slot of host-session pool {pool} is in use ({free} free): the job waits | P1 | – | – | – |
| `MACOS_GUEST_IMAGE_MISSING` | Module {module} runs commands in macOS guests, and an image it names is missing: {images}; an administrator builds it on the Mac (sudo oarbank-node macos-guest build &lt;name&gt;) | P1 | – | – | – |
| `INSUFFICIENT_CPU` | Needs {need} cores, {free} allocatable | P1 | – | – | – |
| `INSUFFICIENT_MEM` | Needs {need} GB, {free} GB allocatable | P1 | – | – | – |
| `USER_CAP_BINDING` | Owner cap {cap} is binding | P1 | – | `settings.apply` | – |
| `MODULE_NOT_READY` | Module {module} is not ready on this node (doctor: {health}) | P1 | – | `nodes.run_doctor` | – |
| `MODULE_NOT_CERTIFIED` | Module {module} is not certified on this node yet | P1 | – | `nodes.recertify` | – |
| `MODULE_DISABLED` | Module {module} is disabled | P1 | – | `modules.enable_canary` | `module_disabled` |
| `PLATFORM_UNSUPPORTED` | Module {module} does not run on {platform} (requires.platforms) | P1 | – | – | – |
| `STAGE_PLATFORM_UNSUPPORTED` | The job runs only on {platforms} (its stage, its own platforms and its unit's feasible classes), not {platform} | P1 | – | `jobs.cancel` | – |
| `PLATFORM_BOUND_ELSEWHERE` | Its unit of work is bound to {class_}; this node is {platform} | P1 | – | `campaigns.rebind_platform` | – |
| `PLACEMENT_UNPINNED` | Its unit of work binds only to a pinned class (bind = explicit) and none is pinned yet | P1 | – | `campaigns.rebind_platform` | – |
| `STAGE_CAPABILITY_MISSING` | Its stage needs {capabilities}; this node's services, probes and module doctor do not provide {missing} | P1 | – | `nodes.run_doctor` | – |
| `GPU_API_MISSING` | Needs {need}; this node provides {have} (its doctor's GPU APIs) | P1 | – | `nodes.run_doctor` | – |
| `SECRETS_NOT_SET` | Its stage receives secrets {missing}, which have no value for this node | P1 | – | `secrets.set` | – |
| `SETTINGS_NOT_SET` | Module {module} needs settings {missing}, which have no value for this node | P1 | – | `settings.apply` | – |
| `DATASET_PLATFORM_MISMATCH` | Its dataset is bound to {platforms}; this node is {platform} | P1 | – | `jobs.cancel` | – |
| `OS_VERSION_UNSUPPORTED` | Module {module} needs another OS version than {os_version} (requires.os) | P1 | – | – | – |
| `TOOL_NOT_FOUND` | Module {module} needs a host tool this node does not have: {tools} | P1 | – | `tools.detect`, `tools.define` | – |
| `TOOL_VERSION_UNMET` | Module {module} needs another version of a host tool: {tools} | P1 | – | `tools.detect` | – |
| `TOOL_REFUSED` | Module {module} needs a host tool whose path this node refused: {tools} | P1 | – | `tools.detect` | – |
| `FOLDER_UNAVAILABLE` | Module {module} needs folders this node does not provide (unmapped, another access, refused by the node, or awaiting the owner's signature) | P1 | – | `settings.folders.update` | – |
| `SANDBOX_BACKEND_MISSING` | The agent on this node cannot sandbox module processes | P1 | – | – | – |
| `CAPABILITY_NOT_ENFORCED` | The node's sandbox cannot enforce {capability}, which module {module} needs | P1 | – | – | – |
| `AGENT_TOO_OLD` | Module {module} needs agent {need}; the node runs {have} | P1 | – | `updates.start`, `agent.promote` | – |
| `PINNED_ELSEWHERE` | Pinned to node {node} | P1 | – | – | – |
| `POOL_JOBS_ONLY` | The node is yielding and takes only short pool jobs | P1 | – | – | – |
| `GPU_BLOCKED` | A GPU job: the node admits no more GPU jobs now (owner setting or a protected process is using the GPU) | P1 | – | – | – |
| `RETRIES_EXHAUSTED` | It failed {failures} times: its stage allows {max_attempts} attempts on {platform} (stages[].retry) | P1 | – | `jobs.cancel` | – |
| `FAILED_HERE` | It failed on this node before and another node can take it | P1 | – | – | – |
| `COMPARED_ON_PLATFORM` | A replica or tie-break that must run in class {class_}: the module compares results within one {scope} class (results.determinism_scope) | P1 | – | – | – |
| `DISPUTE_PARTY` | This node is a party to the job's dispute; a third node must break the tie | P1 | – | – | `dispute_party` |
| `DATASETS_NOT_REGISTERED` | Waiting for {missing} to be registered (a bootstrap job brings a module's pinned datasets) | P1 | – | – | – |
| `DATASETS_NOT_STAGED` | The node has not staged {missing} yet | P1 | – | – | – |
| `SITE_UPLINK_BUSY` | Network-heavy: site {site} holds such work while {why} | P1 | – | – | – |
| `SITE_UPLINK_BUDGET` | Network-heavy: site {site} already runs {running} of its {max} network-heavy jobs | P1 | – | `sites.update` | – |
| `WAITING_FOR_FULL_SPEED` | Run to completion: waits for a node at full speed (here: {why}) | P1 | – | – | – |
| `EXCLUSIVE_CLASS_BUSY` | Run to completion: {running} job(s) of class {exclusive} already run here | P1 | – | – | – |

### node_admission

| Code | Message | Severity | Node / job fault | Remedies | End reasons |
|---|---|---|---|---|---|
| `NODE_PAUSED_BY_ADMIN` | Paused by {actor}: {reason} | P1 | – | `nodes.resume` | – |
| `NODE_DRAINING` | Draining | P1 | – | `nodes.resume` | – |
| `NODE_QUARANTINED` | Quarantined: {reason} | P3 | – | `nodes.clear_quarantine` | `node_quarantined` |
| `NODE_RETIRED` | Retired | P1 | – | – | `node_retired` |
| `RELEASE_PENDING` | Installing release {release} | P1 | – | – | – |
| `NO_RELEASE` | No release yet: install and enable a module | P1 | – | `modules.install`, `modules.enable` | – |
| `RELEASE_UNSIGNED` | Release {release} for {platform} is waiting for the owner's signature: oarbank release sign {release} --promote | P1 | – | `releases.attach_signature` | – |
| `NOT_ADMITTING` | The agent admits no new work: {why} | P1 | – | – | – |
| `CLOCK_SKEW` | The node's clock is {offset_s} s off the coordinator's: jobs and moves use the coordinator's time, but certificates and update metadata need a correct clock; set the node's time | P3 | – | – | – |
| `LISTENER_UNAVAILABLE` | Listener {listener} is not open on this node: {why} | P1 | – | `listeners.configure` | – |
| `PORT_TAKEN` | Listener {listener}: the router forwards its external port to another device: {text} | P3 | – | `listeners.configure` | – |
| `DOUBLE_NAT` | Listener {listener}: this machine is behind two routers: {text} | P3 | – | – | – |
| `CGNAT` | Listener {listener}: the provider shares one public address among many customers: {text} | P3 | – | – | – |
| `NO_MAPPING_PROTOCOL` | Listener {listener}: the router accepts no automatic port mapping: {text} | P3 | – | `listeners.configure` | – |
| `MAPPED_UNREACHABLE` | Listener {listener}: mapped, but connections from outside do not arrive: {text} | P3 | – | `listeners.probe` | – |
| `FIREWALL_BLOCKED` | Listener {listener}: this machine's firewall blocks incoming connections: {text} | P3 | – | – | – |
| `MODULE_DATA_SCHEDULED` | What module {module} left on this node ({size}) is deleted {when} ({why}) | P1 | – | `modules.purge`, `settings.apply` | – |
| `MODULE_CLEANUP_FAILED` | Module {module}'s cleanup stage failed on this node, and its data was deleted anyway: {detail} | P3 | – | – | – |
| `DISK_CACHE_OVER_CAP` | The node's dataset cache holds {used}, over its {cap} cap (disk_gb): what is left is in use by its jobs or wanted by pending work | P3 | – | `settings.apply` | – |

### protection

| Code | Message | Severity | Node / job fault | Remedies | End reasons |
|---|---|---|---|---|---|
| `PROTECTION_CONFIG` | Protection config applied (mode {mode}, rules {rules}) | P1 | – | – | – |
| `PROTECTION_CONFIG_ERROR` | A protection config part is broken and ignored: {error} | P3 | – | – | – |
| `PROTECTION_ACTIVE` | Rule {rule} is active | P1 | – | – | – |
| `PROTECTION_CLEARED` | Rule {rule} is no longer active | P1 | – | – | – |
| `PROTECTION_RESERVED` | {mem_gb} GB and {cpu} cores held for {rules} | P1 | – | – | – |
| `PROTECTION_BINDING` | Rule {rule} binds the node's capacity | P1 | – | – | – |
| `CONSTRAINT_CHANGED` | The fleet constraint changed: {constraint} | P1 | – | – | – |
| `PROTECTION_EVICT` | Evicted by rule {rule}; requeued | P1 | no / no | – | `preempt_protection` |
| `PROTECTION_PAUSE` | Fleet attempts paused by rule {rule} | P1 | no / no | – | – |
| `PROTECTION_LOWER` | Fleet attempts lowered by rule {rule} | P1 | no / no | – | – |
| `RTC_STOP` | Run-to-completion attempts {attempts} released instead of being slowed ({why}) | P1 | no / no | – | – |
| `PROTECTION_RESUME` | Paused attempts resumed | P1 | no / no | – | – |
| `PROTECTION_RESTORE` | Lowered attempts restored | P1 | no / no | – | – |
| `MEMORY_CLEAR` | Memory guard clear (free {free_pct}%) | P1 | – | – | – |
| `MEMORY_SOFT` | Memory soft floor: free {free_pct}%; admitting no new work | P2 | – | – | – |
| `MEMORY_HARD` | Memory hard floor: free {free_pct}%; evicting fleet jobs | P2 | – | – | – |
| `MEMORY_HARD_FLOOR` | Attempt {attempt} evicted by the memory hard floor ({why}) | P2 | – | – | – |
| `MEMORY_HARD_FLOOR_SERVICE` | Service {service} stopped by the memory hard floor ({why}); its jobs requeued | P2 | no / no | – | – |
| `PROTECTION_SERVICE_STOP` | Service {service} stopped by host protection ({reason}); its jobs requeued | P1 | no / no | – | – |
| `MEMORY_HARD_FLOOR_WORKLOAD` | Workload {workload} stopped by the memory hard floor ({why}) and held until the guard is clear | P2 | – | – | – |
| `WORKLOAD_PAUSE` | Workload {workload} paused (it tolerates {tolerance_s} s) | P1 | – | – | – |
| `WORKLOAD_RESUME` | Workload {workload} resumed | P1 | – | – | – |
| `WORKLOAD_LOWER` | Workload {workload} lowered to background scheduling | P1 | – | – | – |
| `WORKLOAD_RESTORE` | Workload {workload} restored from background scheduling | P1 | – | – | – |
| `WORKLOAD_THROTTLE` | Workload {workload} throttled: {threads} threads, a CPU cap of {cpu_cap} cores | P1 | – | – | – |
| `WORKLOAD_HOLD` | Workload {workload} stopped and held by host protection ({cause}) | P2 | – | – | – |
| `WORKLOAD_PAUSE_TOLERANCE` | Workload {workload} was paused for its tolerance ({tolerance_s} s): stopped and held while the pause would last | P2 | – | – | – |
| `WORKLOAD_RELEASE` | Workload {workload} released from its hold ({cause} cleared after {held_s} s) | P1 | – | – | – |
| `WORKLOAD_STOP` | Workload {workload} stopped by the agent | P1 | – | – | – |
| `DELEGATE_PAUSE` | Delegated processes of rule {rule} paused ({processes}) | P1 | – | – | – |
| `DELEGATE_RESUME` | Delegated processes of rule {rule} resumed ({processes}) | P1 | – | – | – |
| `DELEGATE_LOWER` | Delegated processes of rule {rule} lowered ({processes}) | P1 | – | – | – |
| `DELEGATE_RESTORE` | Delegated processes of rule {rule} restored ({processes}) | P1 | – | – | – |
| `DELEGATE_PAUSE_LIMIT` | Delegated processes of rule {rule} were paused for the pause ceiling: resumed and lowered instead (a delegation never stops them) | P2 | – | – | – |
| `RUNG_0` | Dynamic rung 0: no constraint ({why}) | P1 | – | – | – |
| `RUNG_1` | Dynamic rung 1: admitting no new work ({why}) | P1 | – | – | – |
| `RUNG_2` | Dynamic rung 2: the fleet CPU budget is under the allocatable cores ({why}) | P1 | – | – | – |
| `RUNG_3` | Dynamic rung 3: fleet jobs lowered to background scheduling ({why}) | P1 | – | – | – |
| `RUNG_5` | Dynamic rung 5: fleet jobs paused ({why}) | P1 | – | – | – |
| `RUNG_6` | Dynamic rung 6: fleet jobs evicted ({why}) | P1 | – | – | – |
| `L2_EMERGENCY_LOWER` | Harm over twice its target ({pressure}) for two samples: fleet jobs lowered at once | P1 | – | – | – |
| `L2_RESTORED` | Harm back under its target for 30 s: lowered fleet jobs restored | P1 | – | – | – |
| `L1_TAKE_BACK` | Fleet CPU budget taken back to 0 (harm {pressure} or a memory guard); growth locked out | P1 | – | – | – |
| `L1_HALVE` | Fleet CPU budget halved to {budget} after a violation | P1 | – | – | – |
| `L1_GROW` | Fleet CPU budget grown to {budget} | P1 | – | – | – |
| `L1_HOLD_UNVALIDATED` | Fleet CPU budget held at {budget}: no validated signal for {rule} | P1 | – | – | – |
| `PROBE_HARM` | A pause probe measured harm {harm} to {rule} | P1 | – | – | – |
| `S16_GUARD` | Refused to act on process {pid}: it is not in the spawn registry ({why}) | P3 | – | – | – |
| `PROTECTION_FRONT_UNKNOWN` | The front app cannot be read here ({why}); frontmost rules count it as in front | P4 | – | – | – |
| `PROTECTION_PRESENCE_UNKNOWN` | Whether someone is at the machine cannot be read ({why}); it counts as someone present | P4 | – | – | – |
| `PROTECTION_SESSION_HELPER_UNAVAILABLE` | Session helper unavailable ({why}): other accounts' processes are evaluated without session helper (fail-safe) (rules: {rules}) | P3 | – | – | – |
| `PROTECTION_SESSION_HELPER_OUTDATED` | Session helper running another version than the installed agent {expected}: {helpers} | P4 | – | – | – |
| `PROTECTION_UNREADABLE` | Rule {rule} matched {n} processes whose path, arguments or identity could not be read (counted as matches) | P5 | – | – | – |
| `PROTECTION_WITHOUT_HELPER` | Rule {rule}: {n} processes evaluated without session helper (fail-safe): what only their helper reads counts as matching, unknown use as active | P4 | – | – | – |
| `PROTECTION_NO_LOWERING` | This node cannot lower fleet jobs (no delegated cgroup with the cpu controller): pausable jobs are paused instead | P3 | – | – | – |
| `PROTECTION_NO_IPC_COUNTERS` | Rule {rule} protects ipc_ratio, but this node's processes have no instruction or cycle counters (a virtual machine): the metric is unknown and the fleet's CPU budget does not grow | P4 | – | – | – |
| `PROTECTION_SOURCE_ERROR` | The process table cannot be read: {error} | P3 | – | – | – |
| `PROTECTION_SOURCE_UNREADABLE` | Rule {rule}: source {source} cannot be read by the agent; protection holds fleet work back until it reads | P3 | – | – | – |
| `PROTECTION_SOURCE_NEEDS_HELPER` | Rule {rule}: source {source} is in a person's home and no session helper reports it (nobody logged in?); protection holds fleet work back | P3 | – | – | – |
| `PROTECTION_PHASE_ON` | A phase of rule {rule} began ({via}) | P1 | – | – | – |
| `PROTECTION_PHASE_OFF` | A phase of rule {rule} ended ({via}) | P1 | – | – | – |
| `GPU_NOT_CERTIFIED` | gpu_jobs = certified, but no valid co-tenancy certificate covers {rules}: fleet GPU work waits | P4 | – | `protection.ab.sweep` | – |
| `AB_STARTED` | Harness run {run_id} started on rule {rule} ({work}) | P1 | – | `protection.ab.abort` | – |
| `AB_ON` | Harness run {run_id}: the work under test runs (an ON window) | P1 | – | – | – |
| `AB_OFF` | Harness run {run_id}: the work under test is held (an OFF window) | P1 | no / no | – | – |
| `AB_IDLE` | Harness run {run_id} ended: its work runs as protection allows | P1 | – | – | – |
| `AB_FINISHED` | Harness run {run_id} ended: {decision} ({why}) | P1 | – | – | – |
| `AB_REFUSED` | Harness run {run_id} refused by the node: {why} | P4 | – | – | – |
| `GPU_DUTY_START` | GPU duty budget {duty} beside the protected GPU work (certified ceiling {ceiling}): {why} | P1 | – | – | – |
| `GPU_DUTY_BASELINE` | Fleet GPU work held for a minute to measure the protected program without it ({why}) | P1 | – | – | – |
| `GPU_DUTY_GROW` | GPU duty budget grown to {duty} after a clean minute (certified ceiling {ceiling}) | P1 | – | – | – |
| `GPU_DUTY_HALVE` | GPU duty budget halved to {duty}: the protected program slowed to its target | P1 | – | – | – |
| `GPU_DUTY_TAKE_BACK` | GPU duty budget taken back to 0: {why} | P3 | – | – | – |
| `GPU_DUTY_CLAMP` | GPU duty budget lowered to the certified ceiling {ceiling} | P1 | – | – | – |
| `GPU_DUTY_EXCEEDED` | {unit} kept the GPU {measured} busy against a gpu_duty of {duty} for three samples: {action} (the third time within an hour stops it, and it gets no duty for an hour) | P3 | – | – | – |
| `GPU_DUTY_UNVERIFIED` | The GPU time of {unit} cannot be read, so its gpu_duty cannot be checked: {action} | P4 | – | – | – |
| `TRANSFER_PAUSED` | A {transfer} transfer paused: {why} | P1 | no / no | – | – |
| `TRANSFER_RESUMED` | A {transfer} transfer resumed after {paused_s} s | P1 | – | – | – |
| `SITE_PAUSE` | Network-heavy attempts paused: their site is in an uplink phase | P1 | no / no | – | – |
| `SITE_RESUME` | Network-heavy attempts resumed: their site's uplink phase ended | P1 | no / no | – | – |

### workload

| Code | Message | Severity | Node / job fault | Remedies | End reasons |
|---|---|---|---|---|---|
| `WORKLOAD_UNASSIGNED` | {workload} is not assigned to this node | P1 | – | `workloads.assign` | – |
| `WORKLOAD_SEAT_ELSEWHERE` | {workload}'s seat (its identity) is held by another node until that node gives it up or its lease ends | P1 | – | `workloads.unassign` | – |
| `WORKLOAD_SEAT_LEASE_EXPIRED` | {workload}'s seat lease ran out on this node (no word from the coordinator in time): stopped | P2 | – | – | – |
| `WORKLOAD_HELD` | {workload} is held down by host protection ({reason}) | P1 | – | – | – |
| `WORKLOAD_WITHDRAWN` | {workload} failed {failures} times in a row and was withdrawn: {error} | P2 | – | `workloads.restart` | – |
| `WORKLOAD_RESTART` | {workload} restarted by the owner | P1 | – | – | – |
| `WORKLOAD_SECRETS_NOT_SET` | {workload} receives secrets that have no value for this node | P1 | – | `secrets.set` | – |
| `WORKLOAD_IDENTITY_SHARED` | {workload} has a per-node identity, and a secret it receives is set for a group or the whole module: set it for each node | P1 | – | `secrets.set` | – |
| `WORKLOAD_NO_CONTAINMENT` | This node cannot contain a workload ({detail}) | P1 | – | – | – |
| `WORKLOAD_POLICY_OFF` | This node's workloads setting is off | P1 | – | `settings.apply` | – |
| `WORKLOAD_NOT_OFFERED` | {workload} cannot run on this node ({detail}) | P1 | – | – | – |
| `WORKLOAD_NODE_NOT_ACTIVE` | The node is not active (paused or draining): its workloads are stopped | P1 | – | `nodes.resume` | – |

### attempt_end

| Code | Message | Severity | Node / job fault | Remedies | End reasons |
|---|---|---|---|---|---|
| `OK` | Completed | P1 | no / no | – | `ok` |
| `EXIT_NONZERO` | The runner exited with code {code} | P1 | yes / yes | – | `exit_nonzero` |
| `INVALID_SPEC` | The runner rejected the spec (exit 2) | P1 | no / yes | – | `bad_input` |
| `MISSING_DEPENDENCY` | A node dependency is missing (exit 3); re-doctoring | P1 | yes / no | – | `doctor` |
| `RETRYABLE` | Transient failure (exit 75); released and retried | P1 | no / no | – | `transient` |
| `TRANSIENT_LIMIT` | A transient failure that kept coming back; the job is quarantined | P1 | no / yes | – | `transient_limit` |
| `TIMEOUT` | Hit the {timeout_s} s limit | P1 | yes / yes | – | `timeout` |
| `LEASE_EXPIRED` | Lease expired (no heartbeat for {seconds} s) | P1 | yes / no | – | `lease_expired` |
| `AGENT_RESTARTED` | The agent restarted without the attempt | P1 | no / no | – | `agent_restart` |
| `AGENT_STOPPED` | The agent on the node was stopped (its service stopped or restarted); released and requeued | P1 | no / no | – | `agent_stop` |
| `RELEASE_INVALID` | Granted under a release the node no longer runs | P1 | no / no | – | `release_invalid` |
| `STALE_GENERATION` | The job was requeued after this attempt was granted | P1 | no / no | – | `stale_generation` |
| `LOST_RACE` | Another attempt finished first | P1 | no / no | – | `lost_race` |
| `MODULE_REVOKED` | Module {module} was revoked on the node | P1 | no / no | – | `module_revoked` |
| `GOLDEN_FAILED` | Golden jobs kept failing on the node; its certification stopped | P1 | no / no | – | `golden_failed` |
| `GOLDEN_SUPERSEDED` | A new golden set replaced this golden job | P1 | no / no | – | `superseded` |
| `OOM` | Killed for memory | P1 | no / yes | – | `oom` |
| `SANDBOX_ESCAPE` | A process of the attempt ran outside the module sandbox; the attempt was killed | P1 | no / yes | – | `sandbox_escape` |
| `PREEMPT_MEMORY` | Preempted by the memory guard | P1 | no / no | – | `preempt_memory` |
| `HOST_SESSION_UNAVAILABLE` | Released: the node's host-session pool could give it no slot (being cleaned, or its helper stopped); requeued | P1 | no / no | – | `host_session_unavailable` |
| `PREEMPT_RTC` | Released: a run-to-completion job that host protection would have slowed or paused; requeued | P1 | no / no | – | `preempt_rtc` |
| `PREEMPT_SITE` | Released: a network-heavy job that cannot pause, or paused too long, while its site was in an uplink phase; requeued | P1 | no / no | – | `preempt_site` |
| `RELEASED_CAP_CPU` | Released: the CPU cap was lowered | P1 | no / no | – | `limit_cpu` |
| `RELEASED_CAP_MEM` | Released: over its declared memory under a memory floor, or the memory cap was lowered | P1 | no / no | – | `limit_mem` |
| `RELEASED_SCHEDULE` | Released: outside the owner's schedule | P1 | no / no | – | `limit_schedule` |
| `USER_CANCEL` | Cancelled by {actor} | P1 | no / no | – | `user_cancel` |
| `INPUT_INVALIDATED` | The upstream stage result was demoted | P1 | no / no | – | `input_invalidated` |
| `PLACEMENT_REBOUND` | Its unit of work moved to another platform class | P1 | no / no | – | `placement_rebound` |
| `JOB_CANCELLED` | The job was cancelled | P1 | no / no | – | `job_cancelled` |
| `JOB_QUARANTINED` | The job was quarantined | P1 | no / no | – | `job_quarantined` |
| `JOB_FAILED` | The job failed: its runner declared it can never succeed (not retried) | P1 | no / no | – | `job_failed` |
| `ATTEMPT_CLOSED` | The attempt was already closed | P1 | no / no | – | `attempt_closed` |
| `JOB_DONE` | The job was already done | P1 | no / no | – | `job_done` |

### verdict

| Code | Message | Severity | Node / job fault | Remedies | End reasons |
|---|---|---|---|---|---|
| `NO_METRICS` | The result carries no metrics | P1 | yes / yes | – | `no_metrics` |
| `BAD_ARTIFACT` | The result names an artifact without a name or files | P1 | no / yes | – | `bad_artifact` |
| `ARTIFACT_MISSING` | The result references artifacts the coordinator does not hold | P1 | yes / no | – | `artifact_missing` |
| `INPUT_MISSING` | A stage input (a dataset, a blob or the upstream result) was unavailable | P1 | yes / no | – | `input_missing` |
| `BOOTSTRAP_PIN_MISMATCH` | A bootstrap result is not exactly the module's pinned datasets: {detail} | P1 | no / yes | – | `pin_mismatch` |
| `RESULT_INVALID` | The result payload does not match the module's results.schema or exceeds results.max_inline_kb | P1 | no / yes | – | `result_invalid` |
| `MODE_MISMATCH` | The runner's effective mode is not the job's expected mode | P1 | yes / no | – | `mode_mismatch` |
| `INPUT_MISMATCH` | The score does not match its call's input digest | P1 | yes / no | – | `input_mismatch` |
| `GOLDEN_MISMATCH` | Golden job {golden} produced a different digest | P5 | yes / no | `nodes.recertify` | `golden_mismatch` |
| `DISPUTED` | Replicas disagree | P3 | no / no | – | `disputed` |
| `SELF_INCONSISTENT` | The node disagrees with its own earlier result | P5 | yes / no | – | `self_inconsistent` |

### invariant

| Code | Message | Severity | Node / job fault | Remedies | End reasons |
|---|---|---|---|---|---|
| `INVARIANT_VIOLATED` | Invariant {invariant} is false: {detail} | P5 | – | – | – |
| `INVARIANT_UNKNOWN` | Invariant {invariant} could not be checked: {detail} | P4 | – | – | – |
