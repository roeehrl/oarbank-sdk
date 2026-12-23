# The module sandbox

Every module process runs confined: the coordinator side, the runner, services, probes, workloads and `doctor`, on
every platform. This page is the **contract**: what a module process may and may not reach. Each platform enforces it with
its own backend:

| Platform | Backend | Details |
|---|---|---|
| macOS | Seatbelt | [backends/macos.md](sandbox/backends/macos.md) |
| Linux | Landlock + seccomp, plus a cgroup v2 leaf | [backends/linux.md](sandbox/backends/linux.md) |
| Windows | AppContainer + Job Object | [backends/windows.md](sandbox/backends/windows.md) |

A module never sees the backend. It declares what it needs in `[sandbox]`, and an operator approves it.

## What every module process may touch

| Area | Coordinator | Runner | Service, probe |
|---|---|---|---|
| its bundle, its runtime, the platform's base system | read, execute | read, execute | read, execute |
| work directory | none | read, write | none |
| data directory (kept across jobs) | read, write | read, write | read, write |
| private temporary directory | read, write | read, write (inside work) | read, write (inside data) |
| approved host tools (`[sandbox].tools`) | none | read, execute | read, execute |
| approved folders (`[sandbox].folders`) | none | read (input folders); create and write only (outboxes) | none |
| everything else: homes, other modules, the agent's and coordinator's state, credential stores, devices other than null, zero, random and urandom | denied | denied | denied |

**Workloads** ([workload-protocol.md](workload-protocol.md)) get what a service gets, with their run directory (inside
the data directory) as cwd and home, plus their **private directory read-only**: the control document, the settings,
tools and limits files and, for a workload that lists secrets, the secrets file. Only that workload's profile may read
its private directory, so the module's other processes never see its secrets. A workload never gets the container
broker.

**Processes**
- A module process may spawn children, and children inherit the confinement.
- It may signal only processes in its own confinement.
- It never creates persistent or detached jobs (launchd, systemd, cron, scheduled tasks, services) and never leaves
  its process container.
- It cannot rely on sandboxing itself again: tools such as Bazel or SwiftPM must skip their own sandbox.

**Local IPC.** The only channels are the job's broker endpoint, when granted, and the endpoint handles the agent hands
out itself ([service-protocol.md](service-protocol.md#endpoints)): a job's connectors to its module's endpoint
services and an endpoint service's channel, inherited and already connected, and the listening socket of a
`listen_fd` inbound listener, inherited and already listening ([Inbound listeners](#inbound-listeners)), so no rule has to
allow a name. There are no
other sockets, pipes, D-Bus, mach services or Docker sockets. Name resolution and logging go through backend-listed
system facilities.

**Grants are whole directories or single files**, resolved to canonical absolute paths at launch. There are no globs
and no "deny inside allow" exceptions.

**Hiding which files exist is not promised** (Landlock cannot restrict `stat`). Keep secrets out of readable paths and
out of the environment.

**Identity.** A module must not depend on its user, uid or SID, or on privileges.

**Resources.** The agent may enforce `mem_gb` and CPU as hard limits where the OS does (Linux cgroups, Windows Job
Objects). Exceeding the memory limit is a job fault (`oom`).

**Verification.** The parent verifies confinement after every spawn and kills an unconfined process. No unconfined
module process ever runs.

## `[sandbox]`: grants

```toml
[sandbox]
contract = 1
net = { mode = "egress-allowlist", allow = ["api.example.org", "*.files.example.org:8443"] }
tools = [{ id = "jdk", version = ">=17, <22", arch = "native", trust = "code-exec" }]
devices = { gpu = "compute" }
containers = [{ image = "docker.io/org/tool:1.2@sha256:<64 hex>", platform = "linux/amd64" }]
exec_writable = false
folders = [{ id = "inputs", access = "read" }, { id = "outbox", access = "write" }]

[[sandbox.container_sets]]          # images approved by signature (core 2.5): see "Image sets"
name = "tasks"
registry = "ghcr.io"
repository = "example/swe-tasks/"
platform = "linux/amd64"
key = "keys/tasks.pub"
```

| Grant | What the process gets |
|---|---|
| `net.mode = "none"` (default) | No network at all. |
| `net.mode = "egress-allowlist"` | Only the `allow` hosts, `host[:port]` with port 443 by default and `*.` for subdomains, never IP addresses. Traffic goes through **the agent's local proxy**, which enforces the list and refuses a name that resolves to a non-public address (loopback, link-local, private, multicast); `oarbank_sdk.egress_proxy` is the reference. The agent sets `HTTPS_PROXY`/`HTTP_PROXY`/`ALL_PROXY`; the backend blocks every other route. |
| `net.mode = "egress-any"` | Outbound connections to any public address, plus DNS. A separately approved **full-trust** grant. |
| `net.open` | Scopes that get **open network**, independent of `mode`: `containers` (core 2.12) lets `container.run` ask for `network = true` and run on the runtime's bridge network, which reaches any address, including the node's local network and, through the container VM, the host's loopback services. A separately approved **full-trust** grant; `egress-any` does not imply it. The owner can refuse it per node or fleet (the `network.disable_open` kill switch, the `open_network` setting, which managed policy may force off) ([Open network](#open-network)). |
| `net.inbound` | Connections from the internet on nodes the owner assigns: the **agent** listens, and hands each connection it accepts to the endpoint service that lists the listener. A top-risk grant, independent of `net.mode` ([Inbound listeners](#inbound-listeners)). |
| `tools` | Read and execute one installation of each host tool, detected and version-checked on the node, never a path the module names: see [Host tools](#host-tools). The process finds each in `OARBANK_TOOLS_FILE`. `trust = "code-exec"` flags tools that run arbitrary code (a JVM, an interpreter, a shell) in the approval UI. On Windows, any readable binary is executable. |
| `devices.gpu = "compute"` | GPU compute through the platform's APIs, with no display server. Flagged at approval: it widens the kernel surface. |
| `containers` | The job's broker endpoint, for these digest-pinned images only. A stage that runs containers reserves the agent-provided `containers` pool. |
| `container_sets` | The job's broker endpoint, for digest-pinned images under a registry and repository prefix that carry a cosign signature by a pinned key (or that a signed index lists), when the job lists them ([Image sets](#image-sets)). |
| `exec_writable = true` | Runners may execute files they wrote into the data or work directory, such as downloaded tools. Windows cannot enforce `false` without application control, so nodes report it as `unavailable` there. |
| `host_session` | `{pool, network, guests, guest_only}`: the job's broker runs commands as a pooled local account of the node, **outside the sandbox** ([Host sessions](#host-sessions)). The **highest-trust** grant: approved by digest, assigned to nodes by the owner. A stage that uses it reserves the core pool `host_session`. Core 2.12, macOS. With `guests` (core 2.14), commands may run in a fresh macOS virtual machine instead, and with `guest_only` only there ([macOS guests](#macos-guests)). |
| `folders` | Runners only. Each id is a folder the operator maps to a path **per node** in the folder registry ([Folders](#folders)); the runner finds the granted ones in `OARBANK_FOLDERS_FILE`. `access = "read"`: read files and listings, never write or execute. `access = "write"`: an outbox: create files and directories and write them, never read, list, rename or delete anything there. |

**Network rules, whatever the mode:**
- never loopback or link-local;
- never listening (an endpoint service, and a workload that serves listeners, is handed its connections; an inbound
  listener is the agent's, and a `listen_fd` service only accepts on the socket the agent made; the backend refuses
  `bind` and `listen` to a workload, so a workload can never raise a firewall prompt);
- never another unix socket or pipe.

**Approval**
- A version whose `[sandbox]` requests anything cannot be enabled, canaried, pinned or promoted until an operator
  approves its exact requests. The approval is recorded by digest and audited.
- A new version needs its own approval. A version that requests nothing needs none.

**Placement.** Every node reports, per capability, whether its backend enforces it: `enforced`, `cooperative` or
`unavailable` (and `endpoints`: whether its agent hands out service endpoints; a module with an endpoint service needs
it). A module runs only where all of its grants, and the always-on rules above, are enforced. A node that
cannot enforce them advertises `SANDBOX_BACKEND_MISSING` or `CAPABILITY_NOT_ENFORCED` for that module.

## Host tools

A module asks for a host tool by the fleet's **tool definition id** and says which versions it accepts; the node finds
the installations, and the agent grants one per tool. The module never names a path, and the release carries no path.

```toml
[sandbox]
tools = [
  { id = "jdk", version = ">=17, <22", arch = "native", trust = "code-exec" },
  { id = "python", version = "~> 3.12" },
  { id = "samtools", version = ">=1.19" },            # a tool the fleet's admin defined (tools.define)
]
```

| Key | Default | Meaning |
|---|---|---|
| `id` | required | The fleet's tool definition: `jdk` and `python` are built into Oarbank; an admin defines others (a generic executable with its version command). |
| `version` | any | Comma-separated clauses, all of which hold: `=` (or `==`), `!=`, `>`, `>=`, `<`, `<=`, and `~>`, which lets the last given segment grow (`~> 17.0.2` is `>=17.0.2, <17.1`; `~> 17` is `>=17, <18`). Versions are dot-separated numbers with an optional pre-release (`22-ea`, which sorts below `22`); a node reports a JDK 8 (`1.8.0_392` in its `release` file) as `8.0.392`. Reference: `oarbank_sdk.toolversion`, vectors in [vectors/tool-versions.json](vectors/tool-versions.json). |
| `arch` | `any` | `any` (the node's own architecture preferred), `native` (only the node's own: no x86_64 JDK under Rosetta on Apple silicon), `arm64` or `amd64`. |
| `trust` | `read` | `code-exec` flags a tool that runs arbitrary code. |

A `version`, or an `arch` other than `any`, needs `requires.core >= 2.9`: older cores ignore both
([manifest.md](manifest.md#cross-field-rules), rule 12).

**On the node.** The agent detects each defined tool at startup, when its release changes, when asked (Re-detect)
and hourly: a JDK by reading its installation's `release` file (`JAVA_VERSION`, `OS_ARCH`, `IMPLEMENTOR`) without
running it; another tool by running its version command inside the sandbox (read and execute on that file only, no
network). It reports every installation with its canonical path, version, architecture and status, and the
coordinator places a module's jobs only where each tool it asks for resolves. For each module the agent picks one
installation per tool: a path the operator set for this module on this node, else one set for the node, else one set
for its platform group or the fleet, else the highest detected version that satisfies `version` (the node's own
architecture preferred). A path the operator adds that the node did not find itself arrives in the node's signed
statement and is checked like a folder (no roots, homes, data or system directories) and by the detector before it is
granted.

**What the runner gets.** `OARBANK_TOOLS_FILE` maps each resolved tool to `[{"path", "version", "arch"}]`: a JDK's
home directory, an executable's file (an interpreter's prefix is granted with it). `oarbank_sdk.tools.path("jdk")`
and `tools.version("jdk")` read it. A tool with no satisfying installation on a node keeps the module's jobs off that
node (`TOOL_NOT_FOUND`, `TOOL_VERSION_UNMET` or `TOOL_REFUSED`), except jobs of stages that need no certification,
which get no tools anyway.

**Migrating from tool registry ids.** Before core 2.9 a module named an operator-defined registry id (`java17`) that
the coordinator mapped to paths per OS. That registry is gone: ask for `jdk` with a constraint
(`{ id = "jdk", version = ">=17", trust = "code-exec" }`), read `tools.path("jdk")` (each entry is now an object,
not a path string), and publish a new module version (its grant digest changes, so the owner approves it once). A
module still asking for an id the fleet does not define never runs; its readiness checklist says so.

## Folders

A runner that works on the user's own files on a node, or leaves results there, asks for folders by id. Nothing about
where they are is in the module: the operator maps each id to a path per node, and the node checks it.

- **Approval.** Folders are part of the requests an operator approves per version. The approval names each folder and
  its access; an outbox's approval warns that files the module creates may replace files of the same name there (give
  it an empty, dedicated directory).
- **Mapping.** The operator's folder registry maps an id to an absolute path on each node, with an access that must
  equal the module's. In signing mode a node accepts its mapping only in a statement signed by the owner's release
  key, so a compromised coordinator cannot point an approved folder at another directory.
- **On the node.** The agent grants the folder's canonical path (symlinks resolved) and refuses a mapping that is a
  filesystem root, a home directory itself, inside the agent's or the coordinator's data, a system directory, or that
  overlaps another grant or another folder. It reports each folder `ok` or why not; a job of a module that needs a
  folder the node does not provide waits with `FOLDER_UNAVAILABLE`.
- **Links.** Every backend checks a link's target, so a symlink inside an input folder that points elsewhere leads
  nowhere, and a runner cannot create a symlink or a hard link in an outbox.
- **Execution.** Nothing in a folder may be executed, except on Windows, where any readable file can be (as for tools).
- **Enforcement.** Nodes report `folders.read` and `folders.write` in `sandbox.enforcement`; a module that requests
  folders runs only where both of its kinds are enforced.

## Inbound listeners

Some workloads must accept connections from the internet: a peer of a network that publishes its address, a public
endpoint, a relay. Module code still never listens, binds or holds an internet socket. The module declares listeners;
the agent owns them, maps them on the node's router when it can, proves them reachable from outside, and relays every
connection's bytes to the service.

```toml
[requires]
core = ">=2.10,<3"

[[sandbox.net.inbound]]
name = "peer"
port_hint = 9000                 # the external port wanted; the owner decides the real one per node
port_policy = "stable"           # published somewhere costly to change: a port someone else holds is refused
max_conns = 256
max_conns_per_ip = 16
new_conns_per_ip_per_s = 4
idle_timeout_s = 120

[[services]]
name = "node"
exec = ["python", "-I", "{bundle}/node_service.py"]
lifecycle = "always"
endpoint = true
listeners = ["peer"]
```

Every key is in [manifest-reference.md](manifest-reference.md); the rules are [manifest.md](manifest.md#cross-field-rules)
rule 22.

- **A grant approved by digest.** `inbound` is part of the version's requests, shown at approval as "accepts
  connections from the internet on nodes the owner assigns: listener peer (TCP, port 9000 wanted, stable; at most 256
  connections, 16 per address, 4 new a second per address, idle 120 s)" (`InboundListener.approval_text()`). A new
  version needs its own approval, as for every grant.
- **Three gates on the node.** A listener exists on a node only when the approved version requests it, the owner's
  signed node statement assigns `<module>/<listener>` to that node (with its external port policy, lower limits and an
  allowlist), and the module's service that lists it is running there. A kill switch and the machine's managed policy
  can close every listener; a compromised coordinator cannot open one.
- **Limits.** The manifest's limits are ceilings: the owner may lower them per node, never raise them. The agent
  enforces them while it relays: connections at once, per address (IPv6: per /64), new connections a second per
  address, the idle timeout and the byte rate.
- **Hand-over.** `handover = "connections"` (the default, every OS): each accepted connection arrives on the service's
  endpoint channel with the listener's name and the client's address ([service-protocol.md](service-protocol.md#listeners)).
  `handover = "listen_fd"` (macOS and Linux): the agent creates a unix socket in a directory only its own account can
  enter, listens on it itself, and the service's `start` inherits the listening descriptor in
  `OARBANK_LISTEN_FD_<NAME>`; the service only calls `accept` on it, which its sandbox allows, while `listen` and
  `bind` stay refused. This serves third-party servers that take an inherited socket. Windows nodes refuse such a
  listener (`LISTENER_HANDOVER_UNSUPPORTED`) and `oarbank-sdk check` warns about it.
- **The client's address.** With `proxy_protocol` (the default with `listen_fd`), the first bytes of each connection are
  a PROXY protocol v2 header the agent writes itself (nothing from the network is passed through as one).
- **Narrowing.** The service may narrow who connects to the networks it names (`listener_allow`); the agent intersects
  them with the owner's allowlist, so a module can only ever narrow.
- **Network mode.** `inbound` needs none: answering an accepted connection is not egress. `egress-any` is needed only
  when the workload also dials out to arbitrary peers.

## Bootstrap jobs

A job of a bootstrap stage ([manifest.md](manifest.md#pinned-datasets), `stages[].bootstrap`) may run on a node
before the module's goldens pass there, so it gets less than any other job of its module:

| Area | A bootstrap job |
|---|---|
| its bundle and runtime | read, execute |
| work directory (and the private temporary directory inside it) | read, write |
| data directory | none: `OARBANK_MODULE_DATA` is not set, and nothing it fetched stays on the node |
| network | the module's `egress-allowlist`, through the agent's proxy; none when the module's mode is `none` (a module with a bootstrap stage never requests `egress-any`) |
| host tools, folders, GPU, the container broker, executing written files | none (`OARBANK_TOOLS_FILE` and `OARBANK_FOLDERS_FILE` list none) |
| module settings | an empty object in `OARBANK_SETTINGS_FILE` |
| secrets | none (a bootstrap stage lists none; no `OARBANK_SECRETS_FILE`) |

`SandboxSection.for_bootstrap()` returns these grants. The agent takes the bootstrap flag from the module's entry in
the signed release, never from the grant. A node whose agent applies them reports `grants.bootstrap` as `enforced`;
bootstrap jobs run only there (`CAPABILITY_NOT_ENFORCED` elsewhere).

## Cleanup runs

A module's node-side processes write only to its data directory, their work directories, the agent's dataset cache
(through staging) and the agent's container runtime (through the broker). So when the module leaves a node, the
agent can delete everything it put there without its help: the data directory, the cached datasets no other module on
the node uses, and the container images it pulled that no other module uses. Before that it runs the module's cleanup
stage, if it declares one ([manifest.md](manifest.md#cleanup-stage)), with these grants:

| Area | A cleanup run |
|---|---|
| its bundle and runtime | read, execute |
| work directory (and the private temporary directory inside it) | read, write |
| data directory | read, write (`OARBANK_MODULE_DATA`): what the module kept there, until the agent deletes it |
| network | the module's approved mode, through the agent's proxy for `egress-allowlist` |
| host tools, folders, GPU, the container broker, module services | none (`OARBANK_TOOLS_FILE` and `OARBANK_FOLDERS_FILE` list none) |
| executing files it wrote | as approved (`exec_writable`) |
| module settings | its node settings, as the agent last had them (`{}` when it has none) |
| secrets | none (a cleanup stage lists none; no `OARBANK_SECRETS_FILE`) |

The agent takes the cleanup flag from the module's entry in the signed release, never from anything else.

## Containers: the agent's broker

A runner never talks to Docker or Podman itself. The agent owns a container runtime that mounts only its own work and
module-data directories:

| Platform | Runtime |
|---|---|
| macOS | Colima, or Apple `container` |
| Linux | rootless Podman, or Docker Engine |
| Windows | an agent-owned WSL containers (WSLc) session: a VM of its own, WSL 2.9.3 or later |

Each job whose module may run containers gets an endpoint, `OARBANK_BROKER` (`unix:/path` or `npipe://./pipe/<name>`),
the only IPC its confinement allows. Requests are one JSON object per line, one request per connection. Use
`oarbank_sdk.broker`.

| Request | Fields | Answer |
|---|---|---|
| `container.run` | `image` (an approved reference), `platform`, `args[]`, `entrypoint?`, `mounts[] {src, dst, ro}`, `env{}`, `workdir?`, `network` (only with the `net.open` grant for `containers`), `timeout_s`, `cpus?`, `mem_gb?`, `gpus?` (`"none"` or `"all"`; core 2.5) | `{ok, exit_code, stdout_tail, stderr_tail, stdout_path, stderr_path, duration_s}`; the full output is written into the work directory |
| `container.pull` | `image`, `platform` | `{ok}` once the image is present |
| `status` | | `{ok, running, images[], gpus}`; `gpus` is `"all"` when this job may give its containers the GPU (it reserved the `gpu` pool and the node passes GPUs through), else `"none"` |
| any refusal | | `{ok: false, error, detail}`: `image_not_approved`, `bad_mount`, `network_not_granted` (no `net.open` grant for `containers`), `network_disabled` (the owner turned open networking off on this node; also the answer of a run stopped by it), `gpu_not_granted`, `gpu_unavailable`, `registry_unavailable` (retryable), `runtime_unavailable`, `platform_unavailable` |

**Mounts**
- Mount sources are PortablePaths inside the work directory, or `data:<path>` inside the data directory.
- Destinations are POSIX absolute paths, for `linux/*` images.

**Platforms.** A runtime runs the platforms it reports (`containers.platforms` on Windows); others are
`platform_unavailable`. Linux adds a foreign platform where binfmt has a handler for it, macOS runs `linux/amd64` under
Rosetta, Windows runs its own architecture only (WSLc has no emulation).

**The agent's container run**
- Always: `run --rm`, the platform, the CPU and memory limits within the job's reservation, the validated mounts and
  the job's ownership labels.
- Never: privileged mode, host networking, or another socket.

**Ownership and filesystem behaviour**
- Files a container writes belong to the job's identity: rootless mode, or a user namespace, on Linux.
- Exec bits and case sensitivity follow the host filesystem.
- Containers die with their job.

## Host sessions

Some tools cannot run in any sandbox: on macOS, Xcode's `xcodebuild`, `xcrun simctl` and the Simulator, and VM tools
built on the Virtualization framework need a user's launchd domain, its Mach and XPC services and a writable home of
their own. A module whose version requests a host session, and whose node the owner assigned it to, runs them in one:

```toml
[sandbox]
net = { mode = "egress-allowlist", allow = ["github.com"] }
host_session = { pool = "macos-ci", network = "allowlist" }

[[stages]]
name = "macos"
requires.pools = { host_session = 1 }
```

- **What it is.** A host session is a dedicated, hidden, non-admin local account from a pool the owner provisions on
  the node (declared from the coordinator with `oarbank host-session pool set <node> macos-ci --slots 2` since core 2.13, or made on the Mac with `oarbank-node host-session-pool create macos-ci --slots 2`), one account per slot. A job of a stage that
  reserves `host_session` holds one slot for its whole attempt; while it waits for a free slot, explain says
  `HOST_SESSION_BUSY`.
- **Who runs what.** The runner stays in its sandbox and asks its broker (`OARBANK_BROKER`). The agent's root helper
  starts each command as the slot's account, in that account's launchd user domain (headless: no GUI login), with a
  fresh home.
- **What the session reaches.** The job's work directory, read and write (except the work directory's `.grants/`,
  where the module's secrets are), the `data:<path>` directories the runner `share`s (caches kept across jobs), and
  what any local account may read. Never the runner's environment, its secrets file, other accounts' homes or the
  agent's state.
- **Network,** enforced per account by the node's packet filter: `none` (default); `allowlist`, the module's
  `sandbox.net.allow` hosts through the agent's proxy (needs `net.mode = "egress-allowlist"`); `open`, any address
  but loopback and link-local: the open network grant ([Open network](#open-network)), approved, shown and switched
  off with the containers' (the owner's kill switch and the `open_network` setting stop a running open session: its
  command answers `network_disabled`). A node that cannot enforce the mode runs no such job
  (`HOST_SESSION_NETWORK_UNENFORCED`). ICMP and a virtual machine's own NAT traffic are not filtered.
- **Ends.** When the attempt ends (exit, timeout, stop, release, agent restart or crash), every process of the account
  is killed, its home and temporary directories are wiped, the shares are revoked and the slot returns to the pool.
  What one command leaves running (a booted simulator) lives until then, so commands of one attempt build on each
  other.
- **Protection.** The session's processes are the job's: paused, resumed and lowered with it, their memory counted. A
  run-to-completion stage's session is never paused or lowered: protection releases the job instead, and the session
  ends with it.
- **GUI.** Tests hosted by a Mac app and UI tests need a graphical login, which a host session does not have: they run
  in a [macOS guest](#macos-guests).

| Request | Fields | Answer |
|---|---|---|
| `host_session.run` | `argv[]`, `cwd` (a PortablePath in the work directory, default `.`), `env{}`, `timeout_s` (default 3600), `stdin?` (a string), `share?` (`data:<path>` entries), `stream?` | `{ok, exit_code, signal, timed_out, pid, account, duration_s, stdout_path, stderr_path, stdout_tail, stderr_tail, shared{}}`; with `stream: true`, `{"event": "started", "pid", "account"}` and `{"event": "output", "stream", "text"}` lines come first |
| `status` | | adds `host_session: {available, pool, accounts, free, network, account?, reason?}` |
| any refusal | | `host_session_not_granted`, `host_session_unsupported` (not macOS, or not a system install), `host_session_unavailable`, `network_disabled` (an open session the owner switched off), `bad_request`, `bad_cwd`, `bad_share`, `cancelled`; with guests also those [below](#macos-guests) |

A command that runs out of time is `ok` with `timed_out: true` and `exit_code: null`: the session's processes were
killed, and the slot stays the job's. Runs of one job are serialized. The environment is what `env` names plus the
session's `HOME`, `USER`, `LOGNAME`, `TMPDIR`, `PATH` and `LANG`. Use `oarbank_sdk.broker.host_session_run`.

### macOS guests

From core 2.14 a command of a host session may run in a fresh macOS virtual machine on the same Mac, in its graphical
session, instead of on the slot's account. The module names the images it may use, and each command picks one:

```toml
[sandbox]
host_session = { pool = "macos-ci", network = "allowlist", guests = ["xcode"], guest_only = false }

[[stages]]
name = "macos"
run_to_completion = true
requires.pools = { host_session = 1, macos_guest = 1 }
```

- **Images** are built by the owner on the Mac that uses them (`sudo oarbank-node macos-guest build <name>`), from
  Apple's restore image and that Mac's Xcode. A module names them and never brings one. A job of a stage that reserves
  `macos_guest` is placed only on a node that has every image the module's version names; otherwise explain says
  `MACOS_GUEST_IMAGE_MISSING`.
- **Limits.** A node with an image offers two `macos_guest` tokens, as macOS runs at most two macOS guests at once. The
  stage's `mem_gb` holds the guest's memory and 2 GB for what runs it, and its `cpu` is the guest's. A guest cannot be
  paused, so its stage is [run-to-completion](manifest.md#run-to-completion-stages). Apple silicon and macOS 27 or later.
- **Lifetime.** The first command with `guest` clones the image and starts it; the guest stays for the attempt, so
  commands build on each other, and it is deleted with the slot's home when the attempt ends. Nothing of it is kept. An
  attempt has one guest, of one image: a command that names another image than the first one is refused
  (`guest_unavailable`), and a guest that ended is not started again. A command in the guest that runs out of time is
  ended and the guest stays. A command on the account that runs out of time ends every process of the session, the guest
  included, so a later command with `guest` is refused (`guest_unavailable`).
- **`guest_only`** gives up commands on the account: the agent refuses a run without `guest`, and the approval says
  "in fresh macOS virtual machines only".
- **Files.** `$OARBANK_WORK` is a copy of the work directory on the guest's own disk, made the same as the host's before
  each command: contents, permission bits, modification times, links as links, code signatures. A command may write in
  it; nothing comes back from there, and the next command finds the host's state again. Never copied: `.grants/`,
  `broker/`, `guest-out/` and `.guest-*` at its top, sockets, pipes and devices, and what the session's account cannot
  read, which is named on the command's standard error. The copy counts against the pool's `home_max_gb`; the time it
  takes does not count against `timeout_s`.
  A command starts in `$OARBANK_SCRATCH`, a directory that lasts for the attempt, or, when the request has `cwd`, in
  that directory of `$OARBANK_WORK` (`.` is its top). What a command leaves in `$OARBANK_OUT`, empty for each command,
  is copied to `guest-out/` in the work directory after it ends. Absolute paths, `..`, links and special files are not
  copied: `out_refused` names them.
- **Network** is the guest's hardware. `none`: no network device. `allowlist`: a device that leads nowhere, with the
  system proxy and the proxy variables set to the attempt's egress proxy, so only `sandbox.net.allow` is reachable.
  `open`: any address, under the open network grant. Commands, output and files never use the network.

`host_session.run` takes `guest`, an image name of `guests`; `argv[0]` is then looked up in the guest's `PATH`, `env`,
`timeout_s`, `stdin` and `stream` work as above, and `share` is refused. Its answer adds:

| Field | Meaning |
|---|---|
| `guest` | `{image, build, macos, xcode}`: the image the command ran on, with its build id and versions |
| `out` | the files copied, as paths relative to the work directory (`guest-out/…`) |
| `out_refused` | what was not copied, as paths relative to `$OARBANK_OUT` |

`status.host_session` adds `guests` (`[{image, build, macos, xcode}]`, the images a command of this job may name) and
`guest_only`. More refusals:

| `error` | When |
|---|---|
| `guest_not_granted` | the image is not in the module's `guests`, or the job's stage reserves no `macos_guest` |
| `guest_required` | the module is `guest_only` and the request names no `guest` |
| `guest_image_missing` | the node does not have the image, or not all of its files |
| `guest_unavailable` | the guest did not start, or ended (also with a command on the account that ran out of time), or the attempt's guest runs another image |
| `bad_request` | the stage's `mem_gb` is below 6: too little for a guest |
| `bad_share` | the request has both `guest` and `share` |

## Open network

A container's network is not the module's `net.mode`: `mode` governs the module's own processes (the egress allowlist
is enforced by the agent's proxy, which containers do not pass). A container gets network only with the separately
approved grant `net.open = ["containers"]` (core 2.12):

```toml
[sandbox.net]
mode  = "egress-allowlist"      # the runner, services and probes: these hosts only
allow = ["api.example.com"]
open  = ["containers"]          # full trust: containers may reach any address
```

- Without it, `container.run` with `network = true` is refused with `network_not_granted`, whatever `mode` is,
  `egress-any` included: a bridge network reaches more than any mode (the node's local network, and on macOS the
  Mac's loopback services through the container VM).
- With it, `network = true` runs the container on the runtime's bridge network. The approval screen shows the grant as
  full trust, by module version digest, like every other grant.
- The owner can turn open networking off for a node or the whole fleet (`network.disable_open`, reversed by
  `network.resume_open`) and per machine with the `open_network` setting, which managed policy may force off. Then
  `network = true` is refused with `network_disabled`, and a container already running with open networking is stopped
  (its run answers `network_disabled`).
- Bootstrap jobs and cleanup runs never get containers, so never the grant.
- A container network that enforces the module's own allowlist through the agent's proxy is planned; until then, fetch
  what a container needs in the runner (through the allowlist) and mount it.

## Image sets

Suites with one image per task (agent attempts, test suites, benchmark tasks) cannot list every digest. A
`[[sandbox.container_sets]]` entry approves images by **who signed them** instead:

| Key | Meaning |
|---|---|
| `name` | The set's name, unique; shown at approval and in the audit. |
| `registry` | The registry, `host[:port]`, lowercase (`docker.io` for Docker Hub). |
| `repository` | A repository path. Ending with `/` it is a prefix: every repository below it; otherwise exactly that repository. |
| `platform` | The images' OCI platform. |
| `key` | Bundle path of the cosign public key: one ECDSA P-256 key, PEM `PUBLIC KEY` (`cosign generate-key-pair` writes `cosign.pub`). |
| `index` | Optional: a tagged reference of a signed image index; only the digests it lists are members. |

**Membership.** A reference `<registry>/<repository>[:tag]@sha256:<hex>` (normalized as Docker does: `docker.io`,
`library/`) belongs to a set when its registry and platform equal the set's and its repository is under the prefix, and:
- **without `index`:** its digest carries a cosign signature by the key, in either format cosign writes: a Sigstore bundle
  attached as an OCI referrer (cosign 3, and 2.4+ with `--new-bundle-format`: a DSSE envelope over an in-toto statement
  with predicate `https://sigstore.dev/cosign/sign/v1` naming the digest), or the simple-signing manifest at tag
  `sha256-<hex>.sig` (cosign 2). The key alone verifies it: no transparency log is consulted;
- **with `index`:** the set's index lists the digest. The index is an OCI artifact at the `index` reference (artifact
  type `application/vnd.oarbank.image-set.v1+json`, one layer of that type holding `{"type": "oarbank.image-set/v1",
  "registry", "repository", "seq", "images": ["sha256:…"]}`) whose own digest carries a signature by the key. A node
  refuses an index whose `seq` is lower than one it already accepted for the set. `oarbank_sdk.images.index_document()`
  writes the layer; `oras push` and `cosign sign --key` publish it.

**Digest pinning stays mandatory.** `container.run`, `container.pull` and `jobs.enqueue` name images by digest. A job
runs a set's images only if it lists them (`jobs.enqueue` items' `images`, core 2.5); the coordinator refuses an image
outside every approved list and set with 422 `image_not_approved`, and the broker refuses a set image the job did not
list. The agent verifies membership **before pulling** (the runtime then pulls by digest), audits each digest's first
run, and refuses anything else with `image_not_approved` and the reason in `detail`.

**Approval** shows the prefix and the key's SHA-256 fingerprint, never a list of digests: new images in an approved set
need no new module version. A new key, prefix or index needs one.

`oarbank_sdk.images` is the reference policy (stdlib only, ECDSA included); the agent's Rust implementation agrees with
it on `spec/vectors/image-signatures.json`. `oarbank_sdk.imagetest` builds signed test images in an OCI image layout,
without cosign or a registry.

## GPU passthrough

`container.run` `gpus = "all"` gives the container every GPU of the node; a count comes in a later minor (an integer is
`bad_request` today). A stage that runs GPU containers reserves the agent's **`gpu` pool** besides `containers`
(`pools = {containers = 1, gpu = 1}`), and the runner declares `gpu.in_container = true` with `gpu.use` `shared` or
`exclusive`, so the job holds a container token and the GPU for its lifetime, and the host's GPU admission (the owner's
`gpu_jobs` policy, protected processes using the GPU) applies to it. The broker refuses `gpus = "all"` with
`gpu_not_granted` for a job that did not reserve the `gpu` pool. The runner's `gpu.apis_any` then names the APIs its
containers need, checked against the APIs the node reports **in containers** ([runner-protocol.md](runner-protocol.md#gpu-use)).

| Platform | Mechanism | The node |
|---|---|---|
| Linux | CDI: a CDI spec (`/etc/cdi`, `/var/run/cdi`) with an `all` device, such as `nvidia-ctk cdi generate` writes; the run gets `--device <kind>=all` (Podman 4.1+, Docker 25+ with CDI) | offers the `gpu` pool; facts `containers.gpu = "cdi:<kind>"`; container APIs from the spec: `cuda` (it mounts `libcuda.so`), `vulkan` (the NVIDIA Vulkan ICD, or a DRM render node for other kinds), `opencl` (`libnvidia-opencl`), `rocm` (`/dev/kfd`) |
| Windows | GPU-PV in the agent's WSLc session: its guest writes a CDI spec (`microsoft.com/wslc=gpu`: `/dev/dxg` and the host driver's libraries under `/usr/lib/wsl`, the same edits `nvidia-ctk cdi generate --mode=wsl` makes, for every vendor); the run gets `--gpus all` | offers the `gpu` pool when the session's VM has a GPU; facts `containers.gpu = "cdi:microsoft.com/wslc"`; container APIs `directml` (WSL's D3D12 and DXCore, with any hardware GPU; the image brings `libdirectml.so`) and `cuda` (where the host's NVIDIA driver provides its WSL library). GPU containers need a glibc image: the guest's hook runs the image's `ldconfig` |
| macOS (Apple silicon, macOS 14+) | a second agent-owned VM on krunkit (libkrun) whose virtio-gpu device carries Vulkan to the host's GPU: Mesa's Venus driver in the container, MoltenVK on the host; the run gets `--device /dev/dri`. Only jobs that reserved the `gpu` pool run there; other containers keep the Virtualization.framework VM with Rosetta. Metal itself never reaches a Linux container | with krunkit installed: offers the `gpu` pool; facts `containers.gpu = "virtio-gpu:venus"`; container APIs `vulkan` |

On every platform the image brings the API's user space where the mechanism does not: Mesa and the Vulkan loader. On
macOS that Mesa is the libkrun build of the Venus driver (Fedora: `dnf copr enable slp/mesa-libkrun-vulkan`, then
`mesa-vulkan-drivers`, pinned; stock Mesa fails `vkCreateInstance` under krunkit); on Linux, Mesa's AMD and Intel drivers. The broker's `status` answers `gpus:
"all"` to a job that reserved the `gpu` pool on a node that passes GPUs through.

## Testing your module

`oarbank-sdk conform` runs the runner suite under this host's backend with the grants the manifest declares (a bootstrap
stage's runner specs with the bootstrap grants), plus a portability lint for every declared platform. A module that writes outside its directories, reads homes, or expects a
tool it didn't request fails there first.
