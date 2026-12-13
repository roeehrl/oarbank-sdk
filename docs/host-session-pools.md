# Give a module host sessions on a Mac

A module that needs Xcode, the Simulator or Virtualization-framework VMs asks for **host sessions**: its commands run
as a dedicated local account from a pool you make on the Mac, outside the module sandbox. It is the highest trust you
can give a module. This page shows how to set it up, what it means and how to take it back. What a module may ask
for is in the [sandbox specification](../spec/sandbox.md#host-sessions).

## 1. Make a pool on the node

On the Mac, as an administrator, once (a system install of the node, Oarbank 2.12 or later):

```sh
sudo oarbank-node host-session-pool create macos-ci --slots 2     # the pool name the module asks for
oarbank-node host-session-pool create macos-ci --slots 2 --dry-run   # every command it would run, nothing done
sudo oarbank-node host-session-pool list
```

It creates one account per slot (`obhs-macos-ci-1`, `-2`): hidden, not an administrator, no password and no login
shell, so nobody can log in as it, and no Secure Token, so it never unlocks FileVault. Each has its own home under
/Users. It also installs a small root helper (a LaunchDaemon) that starts commands as those accounts for the node's
agent and cleans them afterwards. Options: `--home-max-gb G` bounds each account's home (50 GB by default);
`--modules ci,other` lets only these modules use the pool.

Xcode's own first-run steps stay yours, once per Mac: `sudo xcodebuild -runFirstLaunch` and the licence.

## 2. Approve and assign

1. **Approve the version** (Modules → Review grants, or `oarbank module approve ci@1.4.0`). The approval reads
   **HIGHEST TRUST** and names the pool and the network. `network = "open"` is a separate line, OPEN NETWORK.
2. **Assign it to the node**: the node page's Host sessions card → Assign, or
   `oarbank host-session assign mac-mini-2 ci`. With release signing on, sign the node's statement
   (`oarbank node sign mac-mini-2`) before the node applies it.
3. The node page shows the pool, its slots, the network modes the node proved and each assignment (applied or not).
   A job that cannot run says why: `HOST_SESSION_NOT_ASSIGNED`, `HOST_SESSION_POOL_MISSING`,
   `HOST_SESSION_NETWORK_UNENFORCED`, `HOST_SESSION_DISABLED`, `HOST_SESSION_UNSUPPORTED`, or `HOST_SESSION_BUSY` while
   every slot is in use.

## 3. Take it back

- **Kill switch:** the `host_sessions` setting (Settings → Network) off for the fleet or one node ends every session.
  A machine's managed policy can force it off: `host_sessions = false` in the `dev.codonic.oarbank.agent` profile on
  macOS (the Windows ADMX has the same key).
- **Open network only:** the open network kill switch (`oarbank open-network disable --node mac-mini-2`, or `--all`)
  or the `open_network` setting ends every open session and every container with open network; sessions with
  `none` or the allow list keep running.
- **One module:** `oarbank host-session unassign mac-mini-2 ci`.
- **The pool:** `sudo oarbank-node host-session-pool remove macos-ci` ends its sessions and deletes the accounts and
  their homes.

## What a session can do, and what stops it

| | |
|---|---|
| Reads and writes | the job's work directory (never its secrets), the data paths the job shares, its own home, and what any local account may read |
| Cannot | read other accounts' homes or the agent's state, act as an administrator, log in, or outlive its job |
| Network | per account in the packet filter, as approved (`none`, the module's allow list, or open); never your loopback services or link-local; the node proves the filter at start and refuses a mode it cannot enforce. ICMP and a VM's own NAT traffic are not filtered |
| After the job | every process of the account is killed, the home and temporary directories are wiped, shared files are given back to the agent, and the slot is free again; a slot that cannot be cleaned is quarantined (shown on the node page) and retried every 5 minutes |
| Under protection | its processes are the job's: paused, lowered and counted with it |

A host session is a real user account on your Mac. A flaw in macOS that lets any user become an administrator would let
a module do the same, which is why it is the highest trust: give it only to modules you would let run code as a user of
that Mac.

**GUI work** (Simulator windows, UI tests, screen capture, some VMs) needs a logged-in session, and macOS logs in only
one account automatically. For one GUI slot, make a pool of one slot and set its account to log in automatically
(System Settings → Users & Groups); for more, use more Macs or VMs.
