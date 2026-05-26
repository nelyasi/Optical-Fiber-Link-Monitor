# Optical Fiber Link Monitor

A real-time network performance monitoring tool for optical fiber links using SFP media converters. Sends raw Ethernet frames at maximum speed through a physical fiber path and measures throughput, packet loss, and sequence errors — all plotted live.

![Python](https://img.shields.io/badge/Python-3.8%2B-blue?style=flat-square&logo=python)
![Platform](https://img.shields.io/badge/Platform-Windows-lightgrey?style=flat-square&logo=windows)
![License](https://img.shields.io/badge/License-MIT-green?style=flat-square)
![Requires](https://img.shields.io/badge/Requires-Npcap-orange?style=flat-square)

---

## Overview

This tool was developed to test and characterise optical fiber links in a lab environment using two SFP media converters and a single Windows machine. It bypasses the IP stack entirely by injecting raw Layer 2 Ethernet frames directly into the NIC driver, ensuring traffic travels through the physical optical path rather than any internal OS loopback.

The monitor captures returning frames on a second network interface (USB-to-Ethernet adapter on the receive side), computes per-second throughput and loss metrics, and renders four live plots that update every second.

---

## Hardware Setup

```
Windows Laptop
│
├── RJ45 NIC (built-in Ethernet)
│       │
│       ▼
│   Media Converter 1  ──[SFP fiber]──  Media Converter 2
│                                               │
└── USB-Ethernet Adapter ◄─────────────────────┘
```

**Required hardware:**
- 1 × Windows laptop with a built-in RJ45 Ethernet port
- 1 × USB-to-Ethernet adapter
- 2 × SFP media converters (tested with 2G SFP modules)
- 1 × Duplex LC fiber patch cable (matching the SFP type — multimode or singlemode)

> **Important:** The fiber connector polarity must be crossed (TX→RX, RX→TX). If the fiber LEDs show link but no traffic passes, flip the duplex LC connector 180° at one end.

---

## Features

- **Raw Layer 2 injection** — frames bypass the OS IP stack completely and travel through the physical NIC and fiber path
- **Maximum speed transmission** — sends frames in large bursts for highest possible throughput
- **Per-second instantaneous metrics** — loss reacts within one second to a fiber unplug event
- **Four live plots:**
  - Throughput (Mbps) — TX and RX with reference lines
  - Packet loss (%) — with shaded fill, jumps to 100% immediately on link failure
  - Sequence error rate (%) — detects out-of-order or dropped frames
  - Console log panel — live scrolling output embedded in the plot window
- **No GUI menus or configuration dialogs** — edit the config block at the top of the script and run

---

## Requirements

### Software

| Package | Purpose | Install |
|---|---|---|
| Python 3.8+ | Runtime | [python.org](https://www.python.org) |
| Npcap | Packet capture driver | [npcap.com](https://npcap.com) |
| scapy | Packet crafting and capture | `pip install scapy` |
| matplotlib | Live plotting | `pip install matplotlib` |

### Npcap Installation

Download and install Npcap from [npcap.com](https://npcap.com). During installation, make sure the following option is checked:

```
✅ Install Npcap in WinPcap API-compatible Mode
```

Reboot after installation.

---

## Setup

### 1. Find your interface GUIDs

Run the following helper to list all available network interfaces and their MACs:

```python
from scapy.all import get_if_list, get_if_hwaddr, conf
conf.use_pcap = True

for iface in get_if_list():
    try:
        mac = get_if_hwaddr(iface)
    except:
        mac = "??"
    print(f"{mac}   {iface}")
```

Identify:
- **TX interface** — your built-in RJ45 NIC (connected to Media Converter 1)
- **RX interface** — your USB-Ethernet adapter (connected to Media Converter 2 output)

### 2. Edit the configuration block

Open `optical_monitor.py` and update the block near the top:

```python
TX_IFACE = r"\Device\NPF_{YOUR-TX-GUID-HERE}"   # RJ45 NIC
RX_IFACE = r"\Device\NPF_{YOUR-RX-GUID-HERE}"   # USB-Ethernet adapter
SRC_MAC  = bytes.fromhex("aabbccddeeff")          # TX NIC MAC (no colons)
DST_MAC  = bytes.fromhex("112233445566")          # RX NIC MAC (no colons)
PKT_SIZE = 1460    # payload bytes — keep at or below 1460 for standard MTU
BURST    = 512     # frames per sendp() call
```

### 3. Run as Administrator

Raw socket access requires Administrator privileges on Windows.

1. Close VS Code completely
2. Right-click the VS Code icon → **Run as administrator**
3. Open `optical_monitor.py` and press **F5**

---

## Running

```
Press F5 in VS Code (as Administrator)
```

The script will:
1. Start the RX sniffer on the USB adapter
2. Start the statistics collector
3. Start the TX sender (after a short delay to let the sniffer arm)
4. Open a matplotlib window with four live plots

Close the plot window to stop all threads.

**Console output example:**
```
[01:08:55]  TX=    7.1 Mbps  RX=    7.1 Mbps  Loss=  0.00%  Err=0.000%  Sent=172    Recv=172
[01:09:16]  TX=    8.5 Mbps  RX=    0.0 Mbps  Loss=100.00%  Err=0.000%  Sent=12598  Recv=11870
[01:09:45]  TX=    7.9 Mbps  RX=    3.5 Mbps  Loss=  0.01%  Err=0.010%  Sent=32927  Recv=12168
```

---

## Plot Description

| Panel | What it shows |
|---|---|
| **Throughput (Mbps)** | Per-second TX and RX rates. Fixed 0–100 Mbps scale so small fluctuations are visible. Reference lines at 50 and 100 Mbps. |
| **Packet Loss (%)** | Instantaneous loss computed from packets sent vs received in the same one-second window. Jumps to 100% within one second of a fiber disconnection. |
| **Sequence Errors (%)** | Fraction of received frames that arrived out of sequence, indicating reordering or partial loss. |
| **Console** | Live scrolling log of per-second statistics, embedded directly in the plot window. |

---

## Troubleshooting

### RX = 0, Loss = 100%

**Check in order:**

1. **Fiber polarity** — flip the duplex LC connector 180° at one end of the fiber cable
2. **Interface GUIDs** — run the interface listing script above and verify you have the correct GUIDs for TX and RX
3. **Npcap** — run `sc query npcap` in PowerShell. The state must show `RUNNING`
4. **Administrator** — the script checks for this on startup; if it exits immediately, VS Code was not opened as Administrator
5. **MTU** — do not increase `PKT_SIZE` above 1460 unless jumbo frames are explicitly enabled on both NICs and both media converters

### WinPcap deprecation warning

```
WARNING: WinPcap is now deprecated (not maintained). Please use Npcap instead
```

Uninstall WinPcap from Control Panel, install Npcap from [npcap.com](https://npcap.com) with WinPcap API-compatible mode enabled, then reboot.

### Loss does not react to fiber unplug

This means the loss metric is being computed cumulatively (total sent vs total received since start) rather than per-second. Ensure you are running the latest version of this script — the per-second instantaneous loss calculation was a specific fix applied during development.

### Throughput is flat at ~8–10 Mbps

This is the baseline single-threaded scapy rate. It is normal. The tool is designed to measure link quality (loss, errors, jitter) at this rate, not to saturate the link. The fiber link itself is healthy if TX ≈ RX and loss ≈ 0%.

---

## Architecture

```
┌─────────────────────────────────────────────────────┐
│                   optical_monitor.py                │
│                                                     │
│  sender()          ──► TX NIC  ──► Fiber ──► RX NIC │
│  receiver()        ◄── sniff() on RX interface      │
│  stats()           ──► per-second snapshot          │
│  run_plot()        ──► matplotlib live animation    │
└─────────────────────────────────────────────────────┘
```

- **sender** — builds frames with a 6-byte magic header and 8-byte sequence number, sends in batches via scapy `sendp()`
- **receiver** — sniffs on the RX interface filtered to the custom EtherType `0x88B5`, validates the magic header, and tracks sequence numbers
- **stats** — wakes every second, computes per-second deltas for TX/RX bytes and sequence errors, appends to rolling deques
- **run_plot** — matplotlib `FuncAnimation` reads the deques every second and redraws all four panels

---

## Configuration Reference

| Variable | Default | Description |
|---|---|---|
| `TX_IFACE` | — | Scapy interface GUID for the transmit NIC (RJ45) |
| `RX_IFACE` | — | Scapy interface GUID for the receive NIC (USB adapter) |
| `SRC_MAC` | — | MAC address of TX NIC as raw bytes |
| `DST_MAC` | — | MAC address of RX NIC as raw bytes |
| `PKT_SIZE` | `1460` | Ethernet payload size in bytes. Max safe value is `1460` for standard 1500-byte MTU. |
| `BURST` | `512` | Number of frames sent per `sendp()` call. Higher values increase throughput. |
| `HISTORY` | `60` | Number of seconds of data shown on the x-axis of each plot. |

---

## License

MIT License. See `LICENSE` for details.

---

## Author

**Seyed Navid Elyasi**

Developed as part of optical fiber link characterisation work using 2G SFP media converters and raw Ethernet frame injection on Windows.
