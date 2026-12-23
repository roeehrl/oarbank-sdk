// Repository files that the site publishes as pages. scripts/sync-content.mjs copies
// each one into src/content/docs/<dest> (gitignored) before every build, so the
// repo file stays the single source and GitHub readers see the same text.
//
// `src` and `dest` are repo-relative and site-content-relative, always with `/`.
// `title` overrides the file's H1; `description` and `type` are required by the
// content schema (src/content.config.ts).

export const PAGES = [
  {
    src: 'docs/tutorial.md',
    dest: 'build/tutorial.md',
    type: 'tutorial',
    title: 'Build a module in a day',
    description:
      'Build an Oarbank module in a day: primes counts primes on your nodes, from manifest, coordinator side and runner to goldens, conformance kit and bundle.',
    order: 1,
  },
  {
    src: 'docs/secrets-and-images.md',
    dest: 'build/secrets-and-images.md',
    type: 'how-to',
    description:
      'Give one stage an API key that nothing else sees, approve hundreds of container task images by their signing key, and give containers the GPU.',
    order: 2,
  },
  {
    src: 'docs/service-endpoints.md',
    dest: 'build/service-endpoints.md',
    type: 'how-to',
    title: 'Serve jobs from a warm service',
    description:
      'Serve Oarbank jobs from a warm endpoint service: load a model once per node, let each job on the node send it work, and test it with the conformance kit.',
    order: 3,
  },
  {
    src: 'docs/files-media-checkpoints.md',
    dest: 'build/files-media-checkpoints.md',
    type: 'how-to',
    description:
      'Register datasets by URL, import uploads, use folders on the node, show media artifacts on module pages and keep portable checkpoints, with the reel example.',
    order: 4,
  },
  {
    src: 'docs/gpu-placement.md',
    dest: 'build/gpu-placement.md',
    type: 'how-to',
    title: 'Place work by GPU API',
    description:
      'Place an Oarbank module’s work by GPU API: name the APIs a runner or service uses per platform, so its jobs run only on nodes that provide one.',
    platforms: ['macos', 'linux', 'windows'],
    order: 5,
  },
  {
    src: 'docs/gpu-duty.md',
    dest: 'build/gpu-duty.md',
    type: 'how-to',
    title: 'Share a GPU with a protected program',
    description:
      'Share a node’s GPU with a protected program: hold the agent’s GPU duty with the SDK’s duty governor, prove it with the conformance kit and run llmserve.',
    platforms: ['macos', 'linux', 'windows'],
    order: 11,
  },
  {
    src: 'docs/inbound-listeners.md',
    dest: 'build/inbound-listeners.md',
    type: 'how-to',
    title: 'Accept connections from the internet',
    description:
      'Accept internet connections in an Oarbank module: declare an inbound listener, serve it in an endpoint service, limit who may connect, and test it.',
    order: 7,
  },
  {
    src: 'docs/host-sessions.md',
    dest: 'build/host-sessions.md',
    type: 'how-to',
    description:
      'Run Xcode, simctl and Virtualization-framework VM tools from an Oarbank module: ask for a host session and run commands as a pooled account on macOS.',
    platforms: ['macos'],
    order: 12,
  },
  {
    src: 'docs/macos-guests.md',
    dest: 'build/macos-guests.md',
    type: 'how-to',
    description:
      'Run Mac app and UI tests from an Oarbank module in a fresh macOS virtual machine: ask for a guest image, build once, test in the guest, collect results.',
    platforms: ['macos'],
    order: 13,
  },
  {
    src: 'docs/networked-containers.md',
    dest: 'build/networked-containers.md',
    type: 'how-to',
    description:
      'Give an Oarbank module’s containers network with the open network grant, handle network_not_granted and network_disabled, or fetch through the allowlist.',
    order: 15,
  },
  {
    src: 'docs/run-to-completion.md',
    dest: 'build/run-to-completion.md',
    type: 'how-to',
    title: 'Run a stage at full speed or not at all',
    description:
      'Mark an Oarbank stage run-to-completion: its jobs start only on a node at full speed and are stopped and requeued, never slowed, by host protection.',
    order: 16,
  },
  {
    src: 'docs/host-session-pools.md',
    dest: 'operate/host-session-pools.md',
    type: 'how-to',
    title: 'Give a module host sessions',
    description:
      'Give an Oarbank module host sessions on a Mac: make a pool of dedicated accounts, approve and assign the module, and take it back; what a session can do.',
    platforms: ['macos'],
    order: 14,
  },
  {
    src: 'docs/make-a-node-reachable.md',
    dest: 'operate/make-a-node-reachable.md',
    type: 'how-to',
    description:
      'Make a node reachable from the internet: assign a module’s inbound listener, let the agent map the router port (PCP, NAT-PMP, UPnP) or forward it by hand.',
    platforms: ['macos', 'linux', 'windows'],
    order: 13,
  },
  {
    src: 'docs/workloads.md',
    dest: 'build/workloads.md',
    type: 'how-to',
    description:
      'Run a long-running workload in an Oarbank module: declare it, wrap a third-party daemon in the supervisor shim, answer status and pass the conformance kit.',
    order: 10,
  },
  {
    src: 'docs/compatibility.md',
    dest: 'operate/compatibility.md',
    type: 'reference',
    description:
      'The machines Oarbank’s GPU detection, GPU containers and Windows container runtime have run on, with each run’s result and versions, and how to add yours.',
    platforms: ['macos', 'linux', 'windows'],
    order: 2,
  },
  {
    src: 'docs/module-gui.md',
    dest: 'build/module-gui.md',
    type: 'how-to',
    description:
      'Pages and panels as data, the host queries that show what the core does for your module, buttons and typed links, and a sandboxed frame with a bridge client.',
    order: 6,
  },
  {
    src: 'docs/host-tools.md',
    dest: 'build/host-tools.md',
    type: 'how-to',
    description:
      'Ask for a JDK, Python or another host tool by id and version range in an Oarbank module, test the installation the node grants, and move off registry ids.',
    order: 7,
  },
  {
    src: 'docs/module-settings.md',
    dest: 'build/module-settings.md',
    type: 'how-to',
    description:
      'Declare a module’s settings as typed keys with a scope, read them on nodes and on the coordinator, let campaigns override them, and move a module from SDK 1.5.',
    order: 8,
  },
  {
    src: 'spec/public-surface.md',
    dest: 'spec/public-surface.md',
    type: 'spec',
    description:
      'Exactly what an Oarbank module may depend on, what stays internal to the core, and the guarantees the core gives every module.',
    order: 1,
  },
  {
    src: 'spec/versioning.md',
    dest: 'spec/versioning.md',
    type: 'spec',
    title: 'Versioning and deprecation',
    description:
      'How the public contracts are versioned and negotiated, what changes are additive, what the stability labels promise, and how deprecation and removal work.',
    order: 2,
  },
  {
    src: 'spec/platforms.md',
    dest: 'spec/platforms.md',
    type: 'spec',
    description:
      'Rules every Oarbank contract shares on macOS, Linux and Windows: platform tokens, portable paths, encodings, canonical JSON and per-platform declarations.',
    platforms: ['macos', 'linux', 'windows'],
    order: 3,
  },
  {
    src: 'spec/manifest.md',
    dest: 'spec/manifest.md',
    type: 'spec',
    description:
      'The oarbank-module.toml every bundle carries: identity, compatibility, entry points, stages, services, results, goldens, UI and the cross-field rules.',
    order: 4,
  },
  {
    src: 'spec/module-protocol.md',
    dest: 'spec/module-protocol.md',
    type: 'spec',
    description:
      'How the coordinator talks to a module’s coordinator side: newline-delimited JSON-RPC 2.0 over stdio, its lifecycle, verbs, host callbacks, effects and errors.',
    order: 5,
  },
  {
    src: 'spec/runner-protocol.md',
    dest: 'spec/runner-protocol.md',
    type: 'spec',
    description:
      'How the agent runs a module’s runner once per job attempt: argv, the fixed environment, the work directory, the control document, exit codes and doctor.',
    order: 6,
  },
  {
    src: 'spec/service-protocol.md',
    dest: 'spec/service-protocol.md',
    type: 'spec',
    description:
      'Long-lived node services and probes a module ships: the seven service operations, pools, ownership and probe fingerprints.',
    order: 7,
  },
  {
    src: 'spec/workload-protocol.md',
    dest: 'spec/workload-protocol.md',
    type: 'spec',
    description:
      'The workload protocol, how the Oarbank agent runs a long-running process that is the work itself: invocation, environment, events, health and the shim.',
    order: 8,
  },
  {
    src: 'spec/envelopes.md',
    dest: 'spec/envelopes.md',
    type: 'spec',
    description: 'The spec and result envelopes every job travels in: what the core reads and what belongs to the module.',
    order: 9,
  },
  {
    src: 'spec/bundles.md',
    dest: 'spec/bundles.md',
    type: 'spec',
    title: 'Bundles and the module lifecycle',
    description:
      'The .mfb bundle and its digest, dependencies, and the lifecycle from install and approval through canary, promote and rollback.',
    order: 10,
  },
  {
    src: 'spec/sandbox.md',
    dest: 'spec/sandbox.md',
    type: 'spec',
    title: 'Module sandbox',
    description:
      'What every module process may and may not reach on every platform, the [sandbox] grants an operator approves, and the container broker.',
    platforms: ['macos', 'linux', 'windows'],
    order: 11,
  },
  {
    src: 'spec/sandbox/backends/macos.md',
    dest: 'spec/sandbox-macos.md',
    type: 'spec',
    title: 'Sandbox on macOS',
    description: 'How macOS nodes enforce the module sandbox contract with Seatbelt: profiles, launch, verification and the mapping.',
    platforms: ['macos'],
    order: 12,
  },
  {
    src: 'spec/sandbox/backends/linux.md',
    dest: 'spec/sandbox-linux.md',
    type: 'spec',
    title: 'Sandbox on Linux',
    description:
      'How Linux nodes enforce the module sandbox contract with Landlock, seccomp and cgroup v2, and what each kernel version can enforce.',
    platforms: ['linux'],
    order: 13,
  },
  {
    src: 'spec/sandbox/backends/windows.md',
    dest: 'spec/sandbox-windows.md',
    type: 'spec',
    title: 'Sandbox on Windows',
    description:
      'How Windows nodes enforce the module sandbox contract with AppContainers in Job Objects and the elevated helper for the egress allowlist.',
    platforms: ['windows'],
    order: 14,
  },
  {
    src: 'spec/ui-contract.md',
    dest: 'spec/ui-contract.md',
    type: 'spec',
    description:
      'How a module defines console pages as data: placements, pages, data bindings, actions, forms, the sandboxed iframe and the tooling.',
    order: 15,
  },
  {
    src: 'spec/conformance.md',
    dest: 'spec/conformance.md',
    type: 'spec',
    description: 'The checks oarbank-sdk conform runs on a module before a host relies on it, and what it does not cover.',
    order: 16,
  },
  {
    src: 'spec/manifest-reference.md',
    dest: 'reference/manifest.md',
    type: 'reference',
    title: 'Manifest fields',
    description: 'Every oarbank-module.toml key with its type, default and description, generated from the SDK’s manifest models.',
    order: 1,
  },
];

/** Raw artefacts copied into public/ and served as-is: repo dir → published dir. */
export const RAW_DIRS = [
  { src: 'schemas', dest: 'schemas', match: /\.schema\.json$/ },
  { src: 'spec/vectors', dest: 'vectors', match: /\.json$/ },
];
