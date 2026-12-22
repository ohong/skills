---
name: fast-wifi
description: Diagnose a slow macOS network with the bundled measurement script. Use when the user asks to troubleshoot current Wi-Fi or internet performance.
---

# Fast Wi-Fi

Find what is limiting the active connection, fix what can be fixed from this Mac, and prove the change with before and after measurements. When nothing local will help, say so and name the next best move.

## Measure first

Run `scripts/wifi_snapshot.sh` before changing anything. It is read-only, needs no sudo, and prints the Wi-Fi device, link state, route, DNS, proxy state, pings and a short `networkQuality` sample. Add your own checks where the evidence points.

- Trust the measured state over what the user expects. If they name a network, confirm the Mac is on it.
- `networksetup -getairportnetwork` can wrongly report "not associated" on recent macOS, and SSIDs may be redacted. Use `system_profiler SPAirPortDataType`, the DHCP lease and the route as evidence, and prove a join or roam by a changed lease, gateway, channel or BSSID.
- Pings and DNS queries follow the system route, which may be a VPN or another interface.
- Treat throughput differences under about 10% as noise unless repeated. Between near-equal networks, prefer lower loss and lower first-hop latency.

## Find the bottleneck

Decide which layer the evidence points to before acting: signal, channel contention, public-network shaping, VPN or proxy, Private Relay or per-network privacy settings, background traffic on this Mac, DNS, or the uplink beyond the first hop. A clean first hop with poor external results means the problem is outside this Mac.

## Fix only what the evidence supports

Without asking, you may rejoin the intended network, toggle Wi-Fi, renew DHCP when the lease looks wrong, or try another official network.

Ask first before any of these:

- quitting or pausing apps that are using the link;
- changing DNS, and only when DNS is the measured bottleneck;
- reordering preferred networks or forgetting a network;
- changing Private Wi-Fi Address, "Limit IP address tracking" or Low Data Mode for a network, stating the privacy trade-off;
- anything needing sudo, such as taking `awdl0` or `llw0` down to stop latency spikes, which also breaks AirDrop and AirPlay until restored.

On a captive network, open the portal before touching settings. Click through visible prompts with computer use if needed and say what you are clicking. Enter credentials, payment details or legal acceptance only when the user has asked you to.

Leave routers, security features and unrelated apps alone. When the cause is the router or a public network, give the user the matching action instead: a channel or band change, a move closer to an access point, Ethernet, tethering, or waiting.

## Re-measure and report

Repeat the same checks after each change. Report the network evidence, link rate and channel, first-hop latency and speed before and after, what you changed, and the next best action. If no local fix remains, say that plainly and stop tuning.
