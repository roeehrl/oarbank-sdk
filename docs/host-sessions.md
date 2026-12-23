# Run Xcode and VM tools in a host session

Some tools cannot run in any sandbox. Xcode's `xcodebuild`, `xcrun simctl` and the Simulator, and VM tools built on
Apple's Virtualization framework (Lume, Tart) need a user's launchd domain, the Mach and XPC services its per-user agents
provide, and a writable home of their own. A module runs them in a **host session**: a dedicated, non-admin local
account from a pool the owner made on a macOS node. Your runner stays in its sandbox and asks the agent to run each
command there. The contract is [sandbox.md, "Host sessions"](../spec/sandbox.md#host-sessions); this is the highest
trust a module can ask for, so the owner approves it per version and assigns it per node.

## 1. Ask for a session and a stage that holds one

```toml
[requires]
core = ">=2.12,<3"
platforms = ["darwin-arm64"]

[sandbox]
net = { mode = "egress-allowlist", allow = ["github.com", "*.githubusercontent.com"] }
host_session = { pool = "macos-ci", network = "allowlist" }

[[stages]]
name = "macos"
determinism = "none"
timeout_s = 3600
requires = { resources = { cpu = 4, mem_gb = 8 }, pools = { host_session = 1 } }
```

- `pool` names the account pool you expect on nodes (`^[a-z][a-z0-9-]{0,31}$`). Tell owners the name: they create a
  pool of that name on the nodes they want to give you.
- `network` is what the session's own processes may reach: `none` (the default), `allowlist` (your `sandbox.net.allow`
  hosts through the agent's proxy, so set `net.mode = "egress-allowlist"`), or `open` (any address but link-local and
  loopback's fixed ports; loopback's ephemeral ports 49152–65535 are open, so a session's tests reach their own listeners: the open network grant, approved separately, the same one containers use). The node's packet filter
  enforces it per account, and a node offers a mode only after proving it on a free slot's account; a node that cannot
  is not given the job. In `none` and `allowlist` loopback (except the proxy port in `allowlist`) and link-local are unreachable; in `open` link-local and loopback's other ports stay blocked, and a host service listening on an ephemeral loopback port (49152–65535) is reachable from the session (2.13.10). When the owner turns open network off, an open
  session ends and its command answers `network_disabled`.
- The session's command starts in the job's work directory and reaches it, and any data directory the job shares, by
  path.
- A stage that reserves `host_session` holds one slot for its whole attempt. Its CPU time counts the processes that have
  exited as well as the live ones, so a job that keeps working keeps its lease. A job waits (`HOST_SESSION_BUSY`) while
  every slot of the pool is in use. Other stages, goldens included, need no session.

## 2. Run commands from the runner

```python
from oarbank_sdk import broker

st = broker.status()["host_session"]           # {available, pool, accounts, free, network, account}
if not st["available"]:
    raise SystemExit(75)                       # transient: run it elsewhere

r = broker.host_session_run(["xcrun", "simctl", "list", "runtimes"], timeout_s=120)
r = broker.host_session_run(["xcodebuild", "-scheme", "App", "-destination", "platform=iOS Simulator,name=iPhone 16", "test"],
                            cwd="src", env={"CI": "true"}, share=["data:derived"],
                            on_output=lambda stream, text: print(text, end=""))
if r.timed_out:
    ...                                        # every process of the session was killed, a macOS guest too; the slot is still yours
elif r.exit_code != 0:
    ...
```

- `cwd` is a path inside the work directory; the session reads and writes the whole work directory except `.grants/`,
  where your module's secrets, tools and settings stay out of its reach.
- `env` is the **whole** environment the command gets, besides the session's own `HOME`, `USER`, `LOGNAME`, `TMPDIR`,
  `PATH` (yours if you pass one) and `LANG`. Nothing of the runner's environment is passed on; pass what you choose.
- `share` lists `data:<path>` directories of your module's data directory the session may read and write for the rest of
  the attempt: caches that should outlive the job (git mirrors, DerivedData, Cargo, npm).
- The full output is in the work directory (`r.stdout_path`, `r.stderr_path`); `on_output` streams it.
- Commands of one attempt run one after another in the same account: a simulator one command boots is there for the
  next. When the attempt ends (done, failed, timed out, cancelled, released, the agent stopped), every process of the
  account is killed, its home and temporary directories are wiped and the slot goes back to the pool.

## 3. What a session can and cannot do

- **No GUI login.** Commands run in the account's launchd user domain: builds, `simctl` and unit tests against a booted
  simulator work. Mac tests hosted by an app and UI tests need a graphical login: run those commands in a fresh macOS
  virtual machine, with the same work directory: [Test Mac apps in a fresh macOS guest](macos-guests.md) (core 2.14).
- **No keychain password.** To sign code, create and unlock a temporary keychain in the session's home
  (`security create-keychain`, `security unlock-keychain`, `security set-key-partition-list`) and pass the certificate
  in through a file you place in the work directory.
- **Bounded home.** A home that grows past the pool's bound (50 GB unless the owner sets another) ends the session's
  processes; keep big caches in a `share`d data path.
- **Not filtered:** ICMP, and a virtual machine's own NAT traffic. Ask for `open` if a VM must reach the network, and
  say so where the owner reads it.

## 4. Test it

`oarbank-sdk conform` plays a host session on macOS (as your own account, outside the sandbox) for every golden and
runner spec of a stage that reserves one, plus `host_session_specs` in `conformance.json`:

```json
{"host_session_specs": [{"name": "simctl", "argv": ["xcrun", "simctl", "list"], "expect": {"contains": "== Devices =="}},
                        {"name": "outside", "argv": ["true"], "cwd": "../x", "expect": {"error": "bad_cwd"}}]}
```

Elsewhere the suite is skipped: nodes of other platforms run no host sessions.
