# Give your containers network

A module's network mode (`none`, an egress allowlist, `egress-any`) governs the module's own processes: its runner,
services and probes. The agent enforces an allowlist with a proxy those processes go through. Containers do not go
through it, so from core 2.12 a container gets network only with a grant of its own, **open network for containers**,
which the owner approves separately. The contract is [sandbox.md, "Open network"](../spec/sandbox.md#open-network).

## Ask for it

```toml
[requires]
core = ">=2.12,<3"

[sandbox]
containers = [{ image = "docker.io/org/task:1.2@sha256:<64 hex>", platform = "linux/amd64" }]   # or container_sets
net = { mode = "egress-allowlist", allow = ["api.provider.example"], open = ["containers"] }
```

- `open = ["containers"]` lets `container.run` ask for `network = true`. The container then runs on the runtime's
  bridge network and can reach **any address**: the internet, the node's local network, and on a Mac the Mac's own
  loopback services through the container VM. The owner's approval reads **OPEN NETWORK** and marks the version full
  trust, so ask only when a container really needs the network.
- It is independent of `mode`. `egress-any` does not imply it, and `mode = "none"` with `open = ["containers"]` gives
  the containers network while the runner has none.
- It needs `requires.core >= 2.12`, and containers or container sets to apply to: the SDK refuses it otherwise.

Run the container with the network from the runner:

```python
from oarbank_sdk import broker

r = broker.run(image, ["/task/run"], platform="linux/amd64", network=True, mounts=[broker.Mount("task", "/task")])
```

[`examples/taskbench`](../examples/taskbench) does this: its task containers call a model provider.

## When the network is refused

`broker.run` raises `broker.BrokerError` with a `code`:

| Code | Why | What to do |
|---|---|---|
| `network_not_granted` | The module version has no `open = ["containers"]`, or the owner has not approved it | Add the grant and ship a new version; the owner approves it |
| `network_disabled` | The owner turned open network off for the node or the fleet, or the machine's `open_network` setting (managed policy may force it) is off. A container already running with the network is stopped and its run answers the same | Fail the job as transient (exit 75) so it runs elsewhere, or tell the owner why your module needs it |

A module that used networked containers under core 2.11 and has no grant still runs, but those containers get
`network_not_granted` on 2.12 nodes.

## Without the grant

Often a container needs a few files, not the network. Fetch them in the runner, which goes through your allowlist,
and mount them into a container that runs with `network = false`. That needs no full-trust grant. An allowlist that
covers containers through the agent's proxy is planned, not built.

## Check it

`oarbank-sdk check` warns when a module runs containers with a network mode other than `none` and no
`open = ["containers"]` (its containers would have no network), and when it has the grant (so you see what the owner
will be asked). The conformance kit has no container broker: it skips runner specs of a stage that reserves the
`containers` pool, so try a networked container on a node of your own before you ship it.
