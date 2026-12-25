# Give a module host sessions on a Mac

A module that needs Xcode, the Simulator or Virtualization-framework VMs asks for **host sessions**: its commands run
as a dedicated local account from a pool you make on the Mac, outside the module sandbox. It is the highest trust you
can give a module. This page shows how to set it up, what it means and how to take it back. What a module may ask
for is in the [sandbox specification](../spec/sandbox.md#host-sessions).

## 1. Make a pool

A pool is made one of two ways. Declare it from the coordinator (Oarbank 2.13 or later), or make it by hand on the Mac.

### Declare a pool from the coordinator

You declare each node's pools from the machine that runs your commands, and root on the Mac makes the accounts. It
needs **signing mode** (release signing on, the default), because root on the Mac applies only a node statement signed
by your owner key. A node whose agent is older than 2.13 ignores declared pools. The system install of the node and
macOS are needed, as for any host session.

```sh
oarbank host-session pool set mac-mini-2 macos-ci --slots 2        # a node, or a group: every member
oarbank host-session pool set mac-mini-2 macos-ci --slots 2 --modules ci,other --home-max-gb 80
oarbank node sign mac-mini-2                                       # shows what it grants; asks at a terminal
oarbank host-session pool list mac-mini-2                          # declared and actual slots, and the state
```

The console does the same on the node page's **Host sessions** card (Add pool, Resize, Remove, Release quarantine and
Adopt). `--slots` is 1 to 8, `--modules` lets only those modules use the pool (any assigned module by default) and
`--home-max-gb` bounds each account's home (50 GB by default). A group target changes every member or none.

Nothing happens on the Mac until you sign. `oarbank node sign` shows the statement it signs, spells out each pool that
will be made, resized or removed, and asks `[y/N]` at a terminal. `--yes` alone does not sign a change to
host-session pools: confirm at a terminal, or run `oarbank node sign <node> --show` and pass the hash it prints
with `--expect-sha256 <hex>` in a script. `--show` signs nothing.

**Applying a pool change restarts the node's helper.** Every host session running on that node ends and its job
is requeued. A pool that shrinks or is removed also kills and deletes the accounts of the slots it loses. Sign when
that is acceptable.

Each pool shows the slots you declared and the slots that exist, and a state:

| State | Meaning |
|---|---|
| pending signature | the statement that declares it is not signed yet |
| applying | signed; the node's root job has not reported it yet |
| applied | the accounts exist at the declared size |
| failed | root could not apply it; the error is on the card and in `oarbank host-session pool list` |
| forbidden | the node keeps its pools local (see below), or the fleet does not sign |

A job that waits for a pool that is declared but not there yet explains `HOST_SESSION_POOL_APPLYING` or
`HOST_SESSION_POOL_FAILED` instead of `HOST_SESSION_POOL_MISSING`.

Limits: 8 slots per pool and 4 pools per node. Root on the Mac checks them whatever the statement says.

**A pool made by hand stays local** until you adopt it. `oarbank host-session pool adopt mac-mini-2 macos-ci` declares
it at its current size, modules and home limit, and from then on the coordinator manages it; `pool set` on its name is
refused before that, so a declaration never takes over accounts an administrator made. Removing an adopted pool
deletes those accounts too.

`oarbank host-session pool release mac-mini-2 macos-ci` asks root to clean the pool's quarantined slots now, instead
of at the helper's next retry (within 5 minutes). It is signed like any other change.

To keep a machine's pools local, set `host_session_pools = local` for it (Settings → Network, advanced; a machine's
managed policy can force it, in the same `dev.codonic.oarbank.agent` profile as `host_sessions`). Its pools are then
made only on the machine, and `pool set` for it is refused.

Root pins the node's id at the first statement it applies and refuses a statement for any other id. `oarbank-node
leave` clears the pin. After you re-join the Mac under a new node id, clear it with `sudo oarbank-node
host-session-pool repin`.

### Make a pool by hand on the Mac

The local alternative, as an administrator on the Mac, once (a system install of the node, Oarbank 2.12 or later):

```sh
sudo oarbank-node host-session-pool create macos-ci --slots 2     # the pool name the module asks for
oarbank-node host-session-pool create macos-ci --slots 2 --dry-run   # every command it would run, nothing done
sudo oarbank-node host-session-pool list
```

Options: `--home-max-gb G` bounds each account's home (50 GB by default); `--modules ci,other` lets only these modules
use the pool. A pool made this way is local: the coordinator shows it, and manages it only after `pool adopt`.

### What a pool is

Either way it is one account per slot (`obhs-macos-ci-1`, `-2`): hidden, not an administrator, no password and no
login shell, so nobody can log in as it, and no Secure Token, so it never unlocks FileVault. Each has its own home
under /Users. A small root helper (a LaunchDaemon) starts commands as those accounts for the node's agent and cleans
them afterwards.

Xcode's own first-run steps stay yours, once per Mac: `sudo xcodebuild -runFirstLaunch` and the licence.

## 2. Approve and assign

1. **Approve the version** (Modules → Review grants, or `oarbank module approve ci@1.4.0`). The approval reads
   **HIGHEST TRUST** and names the pool and the network. `network = "open"` is a separate line, OPEN NETWORK.
2. **Assign it to the node**: the node page's Host sessions card → Assign, or
   `oarbank host-session assign mac-mini-2 ci`. With release signing on, sign the node's statement
   (`oarbank node sign mac-mini-2`: it shows what it grants and asks) before the node applies it.
3. The node page shows the pool, its slots, the network modes the node proved and each assignment (applied or not).
   A job that cannot run says why: `HOST_SESSION_NOT_ASSIGNED`, `HOST_SESSION_POOL_MISSING`,
   `HOST_SESSION_NETWORK_UNENFORCED`, `HOST_SESSION_DISABLED`, `HOST_SESSION_UNSUPPORTED`, or `HOST_SESSION_BUSY` while
   every slot is in use.

### A declared pool is refused with a fleet mismatch

A declared pool that stays failed with `HOST_SESSION_POOLS_BAD_SIGNATURE` or `HOST_SESSION_POOLS_WRONG_FLEET` naming
two fleets means root's update trust on the Mac is pinned to another coordinator's owner keys, usually because the Mac
was moved between coordinators on 2.13.0 or earlier (`oarbank-node leave` did not clear that trust before 2.13.1).
Check on the Mac:

```sh
sudo /Library/Oarbank/bin/oarbank-launcher update-trust --show
```

It prints the pinned trust beside the agent's fleet and exits 1 on a mismatch; the `update` row of
`sudo oarbank-node doctor` fails on one too. Repair it once, either by pinning the new fleet's keys
(`sudo /Library/Oarbank/bin/oarbank-launcher update-trust --keys K1,K2 --fleet <fleet id> --owner-version N`, with the
keys and version `oarbank owner show` prints on the new coordinator), which keeps the node's identity, or by
`sudo oarbank-node leave` on 2.13.1 and joining again with a new code. From 2.13.1 `leave`, and `join --force` to
another coordinator, clear the trust, so a Mac moved later needs nothing
([Upgrading](/oarbank/operate/upgrading#2131)).

## 3. Take it back

- **Kill switch:** the `host_sessions` setting (Settings → Network) off for the fleet or one node ends every session.
  A machine's managed policy can force it off: `host_sessions = false` in the `dev.codonic.oarbank.agent` profile on
  macOS (the Windows ADMX has the same key).
- **Open network only:** the open network kill switch (`oarbank open-network disable --node mac-mini-2`, or `--all`)
  or the `open_network` setting ends every open session and every container with open network; sessions with
  `none` or the allow list keep running.
- **One module:** `oarbank host-session unassign mac-mini-2 ci`.
- **The pool:** for a declared pool, `oarbank host-session pool remove mac-mini-2 macos-ci` and sign; on the Mac,
  `sudo oarbank-node host-session-pool remove macos-ci` for a pool made by hand (a declared one is refused there
  unless `--force`, and made again by the next statement while it is declared). Either ends its sessions and deletes
  the accounts and their homes.

## What a session can do, and what stops it

| | |
|---|---|
| Reads and writes | the job's work directory (never its secrets), the data paths the job shares, its own home, and what any local account may read |
| Cannot | read other accounts' homes or the agent's state, act as an administrator, log in, or outlive its job |
| Network | per account in the packet filter, as approved (`none`, the module's allow list, or open); never your loopback services or link-local, except that in open mode loopback's ephemeral ports (49152–65535) pass, so a service of yours listening on one is reachable (2.13.10); the node proves the filter at start, on a free slot's account, and refuses a mode it cannot enforce. ICMP and a VM's own NAT traffic are not filtered |
| After the job | every process of the account is killed, the home and temporary directories are wiped, shared files are given back to the agent, and the slot is free again. Where the account cannot remove something its system daemons left (after git over HTTPS, an Xcode build), root removes it; macOS refuses to remove a few directories even for root, and such a directory may stay once it holds nothing. Anything else that stays quarantines the slot (shown on the node page), and a quarantined slot is retried every 5 minutes |
| Under protection | its processes are the job's: paused, lowered and counted with it |

### Let the cleanup reach guarded directories

On macOS, an Xcode build can leave something in a directory of the slot account that macOS lets no program without Full
Disk Access read, root's included, and the slot is then quarantined. From 2.13.11 a program of its own,
`/Library/Oarbank/bin/oarbank-hostsession-wipe`, empties exactly what the cleanup was refused, if you give it that access.
With an MDM, push a privacy preferences policy control (PPPC) profile: payload `com.apple.TCC.configuration-profile-policy`,
with one `SystemPolicyAllFiles` entry:

| Key | Value |
|---|---|
| `Identifier` | `/Library/Oarbank/bin/oarbank-hostsession-wipe` |
| `IdentifierType` | `path` |
| `Authorization` | `Allow` |
| `CodeRequirement` | `identifier "dev.codonic.oarbank-hostsession-wipe" and anchor apple generic and certificate 1[field.1.2.840.113635.100.6.2.6] /* exists */ and certificate leaf[field.1.2.840.113635.100.6.1.13] /* exists */ and certificate leaf[subject.OU] = J9WSQUD2PU` |

macOS accepts this payload only from an MDM. Only that program gets the access: it runs only as root and only on a slot
account's own directories, and the helper, the agent and the sessions do not hold or inherit it. Without the grant the
cleanup works as before, and a slot it cannot clean is quarantined.

A host session is a real user account on your Mac. A flaw in macOS that lets any user become an administrator would let
a module do the same, which is why it is the highest trust: give it only to modules you would let run code as a user of
that Mac.

**Tests that need a desktop** (a Mac test hosted by its app, UI tests) do not run on a pool's account, which nobody can
log in to. They run in a macOS guest, below.

## Give a module macOS guests

From Oarbank 2.14 a module may ask to run commands of its host sessions in a **macOS guest**: a fresh macOS virtual
machine with its own desktop, cloned for each job from an image you built on that Mac, and deleted when the job ends.
Three kinds of test need one, because a pool's account has no graphical login: Mac tests hosted by an app, Mac UI tests
and simulator UI tests.

A Mac needs:

- Apple silicon and macOS 27 or later;
- a system install of the node, and a host-session pool as above;
- Xcode;
- 50 GB of free disk, and 20 GB more for each simulator platform.

1. **Build the image** the module names, once, as an administrator on the Mac. Nobody needs to be at the screen:

   ```sh
   sudo oarbank-node macos-guest build xcode --runtime ios    # from Apple's restore image and this Mac's Xcode
   oarbank-node macos-guest list
   sudo oarbank-node macos-guest remove xcode                 # refused while a guest runs from it
   ```

   It downloads macOS from Apple unless you give `--ipsw`. `--xcode PATH` picks another Xcode, and `--disk-gb` sizes the
   guest's disk. The build runs as a system job for as long as its command does: Ctrl-C, or a closed terminal, ends it
   and deletes what it had made. The images are in `/Library/Oarbank/guests`. An image holds Apple's software, so it
   stays on the Mac that built it: build one on every Mac that should run the module. It keeps the macOS and Xcode it
   was built with: after an update of Xcode, build it again under the same name, and the new one takes the old one's
   place once it is complete. An update of Oarbank may ask for the same: a command then fails with "rebuild the image".
   Removing the node keeps the images; `oarbank-uninstall --purge` deletes them.
2. **Approve the version** as in step 2 above. The host-session line names the images. A module that reads "in fresh macOS
   virtual machines only" runs no command on your Mac's accounts: it is the lowest trust a host session can have.
3. **Check it**: the node page, `oarbank node show <node>` and `oarbank host-session list` show each node's images. A
   job waits with `MACOS_GUEST_IMAGE_MISSING` while no node it may use has every image the module names.

macOS runs at most two macOS guests at a time on a Mac, so at most two such jobs run there, each reserving its guest's
whole memory from the start. What a guest writes on its disk, the copy of the job's work directory included, counts
against the pool's `--home-max-gb`; the image's own unchanged size does not.

A guest has the network the approval names: with `none` it has no network device, with the module's allow list its only
way out is the job's egress proxy, and `open` is under the open network grant. The kill switches above end guests as
they end any host session. For what a module asks for and what runs where, see
[Test Mac apps in a fresh macOS guest](macos-guests.md).
