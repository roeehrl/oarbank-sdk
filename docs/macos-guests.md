# Test Mac apps in a fresh macOS guest

A [host session](host-sessions.md) builds Apple software and runs unit tests, but it has no graphical login. Two kinds
of test need one: a Mac test hosted by its app (any `xcodebuild test` on the Mac), and a UI test (XCUITest). From core
2.14 a command of a host session can run in a **macOS guest** instead: a fresh macOS virtual machine, logged in at its
own desktop, cloned for the attempt from an image the owner built on the node, and deleted with it. The contract is
[sandbox.md, "macOS guests"](../spec/sandbox.md#macos-guests).

## What to use when

| Work | Where |
|---|---|
| Build, archive, sign; package tests (`swift test`); unit tests on a booted simulator | the host session: faster, and its caches can outlive the job |
| Mac tests hosted by an app, Mac UI tests | a guest |
| iPhone and iPad tests hosted by an app, and their UI tests | a guest whose image has that simulator runtime |
| Anything you do not want on the owner's account at all | a guest, with `guest_only = true` |

A guest has no keychain of yours, no attached devices, and only the simulator runtimes its image was built with. Nodes
need Apple silicon and macOS 27 or later.

## 1. Ask for it

```toml
[requires]
core = ">=2.14,<3"
platforms = ["darwin-arm64"]

[runner]
capabilities = ["cancellable"]

[sandbox]
net = { mode = "egress-allowlist", allow = ["github.com", "*.githubusercontent.com"] }
host_session = { pool = "macos-ci", network = "allowlist", guests = ["xcode"] }

[[stages]]
name = "macos"
determinism = "none"
timeout_s = 1800
run_to_completion = true
requires = { resources = { cpu = 6, mem_gb = 10 }, pools = { host_session = 1, macos_guest = 1 } }
```

- `guests` names up to four images. Tell owners the names and what each must hold: they build an image of that name on
  the Mac ([Give a module macOS guests](host-session-pools.md#give-a-module-macos-guests)). A job of a stage that
  reserves `macos_guest` runs only on a node that has **every** image you name; elsewhere it waits with `MACOS_GUEST_IMAGE_MISSING`.
- The stage reserves `macos_guest = 1` beside `host_session = 1`, and is `run_to_completion`, since a virtual machine
  cannot be paused: [Run a stage at full speed or not at all](run-to-completion.md) says what that means for it.
- **Two at a time.** macOS runs at most two macOS guests on a Mac, so a node offers two `macos_guest` tokens, and other
  jobs wait. Keep work that needs no desktop in a stage that reserves only `host_session`.
- **Memory.** `mem_gb` is the guest's memory plus 2 GB for what runs it, all reserved from the start: 10 gives an 8 GB
  guest, a good size for UI tests. macOS needs 4 GB, so a guest is refused below 6 (`bad_request`), and
  `oarbank-sdk check` warns about it. `cpu` is the guest's cores.
- `guest_only = true` gives up commands on the owner's account: every run must name a guest. The owner reads "in fresh
  macOS virtual machines only", the lowest trust of the three. You then build in the guest too.

## 2. Build once, test in the guest

The attempt's work directory is on both sides, so build in the session and carry only the products over:

```python
from oarbank_sdk import broker

built = broker.host_session_run(
    ["xcodebuild", "build-for-testing", "-scheme", "App", "-destination", "platform=macOS",
     "-derivedDataPath", "../build"],
    cwd="src", share=["data:mirrors"], timeout_s=1200)
if built.exit_code != 0:
    ...

tested = broker.host_session_run(
    ["sh", "-c", 'cp -R "$OARBANK_WORK/build/Build/Products" . && '
                 'xcodebuild test-without-building -xctestrun Products/*.xctestrun -destination platform=macOS '
                 '-resultBundlePath result.xcresult; code=$?; '
                 'ditto -c -k --keepParent result.xcresult "$OARBANK_OUT/result.xcresult.zip"; exit $code'],
    guest="xcode", timeout_s=900)
print(tested.guest)        # {"image": "xcode", "build": "…", "macos": "27.3.1", "xcode": "27.3"}
print(tested.out)          # ["guest-out/result.xcresult.zip"]
```

For an iPad or iPhone, build with `-destination "generic/platform=iOS Simulator"` and test with
`-destination "platform=iOS Simulator,name=<a device of the image's runtime>"`.

What a command finds in the guest:

| | |
|---|---|
| `$OARBANK_WORK` | the work directory, **read-only**, as it is on the host now, without `.grants/` |
| `$OARBANK_SCRATCH` | a directory on the guest's own disk, kept for the attempt. Commands start here; with `cwd` they start in that directory of `$OARBANK_WORK` |
| `$OARBANK_OUT` | what you leave here is copied, after the command, to `guest-out/` in the work directory and listed in `r.out` |

- Tools that write beside their input need a copy in `$OARBANK_SCRATCH`, as above.
- `$OARBANK_OUT` takes regular files and directories. Links, special files and names that lead out are not copied;
  `r.out_refused` names them. An `.xcresult` or an `.app` holds links, so archive it first. Save each command's results in that command.
- `env`, `timeout_s`, `stdin` and `on_output` work as on the account. `share` does not (`bad_share`): copy what the
  guest needs into the work directory.
- The first `guest` command starts the guest and takes some seconds more. Later commands use the same guest, so an app
  or a simulator that one leaves running is there for the next. It ends with the attempt; there is no way to keep it.
  An attempt has one guest, so all its commands name the same image: test on two images in two jobs.
- `argv[0]` is looked up in the guest's `PATH`, with the image's Xcode. That may differ from the host's: record `r.guest`
  with your results.

## 3. Network

The guest's network is `sandbox.host_session.network`:

- **`none`**: the guest has no network device. Most tests want this. `URLSession` reports itself offline.
- **`allowlist`**: your `sandbox.net.allow` hosts, through the attempt's proxy. The system proxy and the proxy variables
  are set, so `git`, Swift Package Manager, `xcodebuild` and an app's own `URLSession` use it. A direct connection fails.
- **`open`**: any address, as a virtual machine behind the Mac: the open network grant, approved separately, which the
  owner can switch off at any time (`network_disabled`).

Resolve packages in the build, on the account, and most tests need no network in the guest.

## 4. Handle the refusals

| `BrokerError.code` | Meaning |
|---|---|
| `guest_not_granted` | the image is not in `guests`, or the job's stage does not reserve `macos_guest`: a bug in the module |
| `guest_required` | `guest_only` is set and the run names no guest: a bug in the module |
| `guest_image_missing` | the image is gone from the node, or not complete. Exit 75, so that the job runs elsewhere |
| `guest_unavailable` | the guest did not start, or ended (or the attempt's guest runs another image: a bug). Exit 75; the build in the work directory is still there if you prefer one more try |

`broker.status()["host_session"]` has `guests` (the images here, with their build, macOS and Xcode) and `guest_only`.

## 5. Test the module

`oarbank-sdk conform` plays guests too, on macOS, with no virtual machine: a run with `guest` gets the three
directories, a home of its own and every refusal above that a request can cause, on your own system and in your own
login session. It shows that your runner asks correctly and finds its results, not that a test passes in a real guest.
`host_session_specs` take `guest`, and `expect.out` names files that must have been copied:

```json
{"host_session_specs": [
  {"name": "results come back", "guest": "xcode", "argv": ["sh", "-c", "sw_vers > \"$OARBANK_OUT/v.txt\""],
   "expect": {"out": ["guest-out/v.txt"]}},
  {"name": "the work directory is read-only", "guest": "xcode", "argv": ["sh", "-c", "touch \"$OARBANK_WORK/x\""],
   "expect": {"exit": 1}}]}
```

In your own tests, on any machine with unix sockets, start the same broker yourself:

```python
from oarbank_sdk import broker
from oarbank_sdk.hostsession_ref import RefBroker

ref = RefBroker(work_dir, data_dir, guests=["xcode"], guest_slot=True).start()
monkeypatch.setenv(broker.ENV, ref.endpoint)
...
ref.close()
```
