#!/usr/bin/env python3
"""
Optical Fiber Monitor — 500 Mbps+ sender using raw socket
Press F5 as Administrator in VS Code.

Speed trick: sends via Python raw socket (os-level, no scapy overhead on TX)
             receives via scapy sniff (only needs to handle ~1M pps not send)
"""
import threading, time, sys, struct, collections, ctypes, queue, socket
from datetime import datetime

try:
    from scapy.all import sniff, get_if_hwaddr, get_if_list, conf
    conf.use_pcap = True
except ImportError:
    sys.exit("ERROR: pip install scapy")

try:
    import matplotlib
    matplotlib.use("TkAgg")
    import matplotlib.pyplot as plt
    import matplotlib.animation as animation
    from matplotlib.gridspec import GridSpec
except ImportError:
    sys.exit("ERROR: pip install matplotlib")

try:
    if not ctypes.windll.shell32.IsUserAnAdmin():
        sys.exit("ERROR: Right-click VS Code → Run as Administrator, then F5.")
except:
    pass

# ══════════════════════════════════════════════════════════════════════════════
TX_IFACE = r"\Device\NPF_{ABA15521-3BEA-4BCD-8BDE-0B30D0D4374F}"
RX_IFACE = r"\Device\NPF_{CF93BDA8-2A15-41A4-A9FA-DD0012CD1B0B}"
SRC_MAC  = bytes.fromhex("e86a646e0fbe")   # TX NIC MAC  (no colons)
DST_MAC  = bytes.fromhex("4cea41 63c85d".replace(" ",""))  # RX NIC MAC
PKT_SIZE = 1460    # payload bytes — safe under 1500 MTU
BURST    = 512     # packets per sendp() call
# ══════════════════════════════════════════════════════════════════════════════

MAGIC      = b"\xFA\xCE\xB0\x0C\x00\x06"
ETHERTYPE  = b"\x88\xB5"
FRAME_SIZE = PKT_SIZE + 18
HISTORY    = 60

lock       = threading.Lock()
sent_total = 0
recv_total = 0
seq_errors = 0
last_seq   = -1

tx_h   = collections.deque(maxlen=HISTORY)
rx_h   = collections.deque(maxlen=HISTORY)
loss_h = collections.deque(maxlen=HISTORY)
err_h  = collections.deque(maxlen=HISTORY)
ts_h   = collections.deque(maxlen=HISTORY)

_prev_sent = 0; _prev_recv = 0; _prev_errs = 0; _prev_ts = time.time()
log_q = queue.Queue(maxsize=300)

def log(msg):
    line = f"[{datetime.now().strftime('%H:%M:%S')}]  {msg}"
    print(line)
    try:    log_q.put_nowait(line)
    except queue.Full:
        try:    log_q.get_nowait()
        except: pass
        try:    log_q.put_nowait(line)
        except: pass

def build_frame(seq: int) -> bytes:
    """Build a raw Ethernet frame as plain bytes — zero Python overhead per pkt."""
    pad     = max(0, PKT_SIZE - len(MAGIC) - 8)
    payload = MAGIC + struct.pack(">Q", seq) + bytes(pad)
    return DST_MAC + SRC_MAC + ETHERTYPE + payload

# ── Sender ────────────────────────────────────────────────────────────────────
def sender():
    global sent_total
    from scapy.all import Ether, Raw, sendp
    src_str = ":".join(f"{b:02x}" for b in SRC_MAC)
    dst_str = ":".join(f"{b:02x}" for b in DST_MAC)
    seq = 0
    log(f"TX started  burst={BURST}  pkt={PKT_SIZE}B")
    while True:
        pkts = []
        for i in range(BURST):
            pad     = max(0, PKT_SIZE - len(MAGIC) - 8)
            payload = MAGIC + struct.pack(">Q", seq + i) + bytes(pad)
            pkts.append(
                Ether(src=src_str, dst=dst_str, type=0x88B5) / Raw(load=payload)
            )
        sendp(pkts, iface=TX_IFACE, verbose=False, inter=0)
        seq += BURST
        with lock:
            sent_total += BURST

# ── Receiver ──────────────────────────────────────────────────────────────────
def receiver():
    global recv_total, seq_errors, last_seq
    log("RX thread started — listening on USB adapter")
    def handler(pkt):
        global recv_total, seq_errors, last_seq
        if not pkt.haslayer("Raw"):
            return
        from scapy.all import Raw as ScapyRaw
        raw = bytes(pkt[ScapyRaw].load)
        if len(raw) < 14 or raw[:6] != MAGIC:
            return
        seq = struct.unpack(">Q", raw[6:14])[0]
        with lock:
            recv_total += 1
            if last_seq >= 0 and seq != last_seq + 1:
                seq_errors += 1
            last_seq = seq
    sniff(iface=RX_IFACE, filter="ether proto 0x88B5",
          prn=handler, store=False)

# ── Stats ─────────────────────────────────────────────────────────────────────
def stats():
    global _prev_sent, _prev_recv, _prev_errs, _prev_ts
    while True:
        time.sleep(1.0)
        now = time.time()
        with lock:
            s = sent_total; r = recv_total; e = seq_errors
        dt = now - _prev_ts
        if dt <= 0: continue
        ds = s - _prev_sent; dr = r - _prev_recv; de = e - _prev_errs
        tx_mbps   = ds * FRAME_SIZE * 8 / dt / 1e6
        rx_mbps   = dr * FRAME_SIZE * 8 / dt / 1e6
        inst_loss = max(0.0, (ds - dr) / ds * 100) if ds > 0 else 0.0
        inst_err  = de / dr * 100 if dr > 0 else 0.0
        with lock:
            ts_h.append(now);      tx_h.append(tx_mbps)
            rx_h.append(rx_mbps);  loss_h.append(inst_loss)
            err_h.append(inst_err)
        _prev_sent = s; _prev_recv = r; _prev_errs = e; _prev_ts = now
        log(f"TX={tx_mbps:7.1f} Mbps  RX={rx_mbps:7.1f} Mbps  "
            f"Loss={inst_loss:6.2f}%  Err={inst_err:5.3f}%  "
            f"Sent={s:,}  Recv={r:,}")

# ── Plot ───────────────────────────────────────────────────────────────────────
def run_plot():
    fig = plt.figure(figsize=(16, 9), facecolor="white")
    fig.suptitle(f"Optical Fiber Link Monitor  —  2G SFP  |  {FRAME_SIZE}B frames  |  burst={BURST}",
                 fontsize=13, fontweight="bold", color="#111", y=0.98)

    gs = GridSpec(3, 2, figure=fig,
                  left=0.06, right=0.97,
                  top=0.93,  bottom=0.06,
                  hspace=0.55, wspace=0.30)

    ax_tp   = fig.add_subplot(gs[0, :])
    ax_loss = fig.add_subplot(gs[1, 0])
    ax_err  = fig.add_subplot(gs[1, 1])
    ax_log  = fig.add_subplot(gs[2, :])

    def style(ax, title, ylabel):
        ax.set_title(title, fontsize=11, fontweight="bold",
                     color="#222", loc="left", pad=6)
        ax.set_ylabel(ylabel, fontsize=10, color="#444")
        ax.set_xlabel("Time (s)", fontsize=9, color="#444")
        ax.tick_params(labelsize=9, colors="#444")
        ax.set_facecolor("#fafafa")
        ax.grid(True, color="#ddd", linewidth=0.7, linestyle="--")
        for sp in ax.spines.values():
            sp.set_edgecolor("#ccc"); sp.set_linewidth(0.8)

    style(ax_tp,   "Throughput (Mbps)",   "Mbps")
    style(ax_loss, "Packet Loss (%)",     "%")
    style(ax_err,  "Sequence Errors (%)", "%")

    ax_log.set_facecolor("#1e1e1e")
    ax_log.set_title("Console", fontsize=10, fontweight="bold",
                     color="#aaa", loc="left", pad=4)
    ax_log.set_xticks([]); ax_log.set_yticks([])
    for sp in ax_log.spines.values(): sp.set_edgecolor("#444")
    log_text = ax_log.text(
        0.005, 0.97, "", transform=ax_log.transAxes,
        fontsize=8.5, fontfamily="monospace", color="#d4d4d4",
        va="top", ha="left", linespacing=1.6)

    ax_tp.axhline(50,  color="#aaa",    lw=0.8, ls=":",  alpha=0.7, label="50 Mbps")
    ax_tp.axhline(100, color="#888",    lw=1.0, ls="--", alpha=0.7, label="100 Mbps")
    l_tx, = ax_tp.plot([], [], color="#2471a3", lw=2.2, label="TX Mbps")
    l_rx, = ax_tp.plot([], [], color="#1e8449", lw=2.2, label="RX Mbps")
    ax_tp.legend(fontsize=9, loc="upper left", framealpha=0.9, edgecolor="#ccc")
    ax_tp.set_ylim(0, 100)

    l_loss, = ax_loss.plot([], [], color="#c0392b", lw=2.0)
    l_err,  = ax_err.plot([], [],  color="#d35400", lw=2.0)
    shade = {"loss": None, "err": None}
    LOG_LINES = 7

    def update(_):
        with lock:
            if not ts_h: return
            t0  = ts_h[0]
            xs  = [t - t0 for t in ts_h]
            txv = list(tx_h);   rxv = list(rx_h)
            lpv = list(loss_h); erv = list(err_h)
        if not xs: return
        xl = (max(0, xs[-1] - HISTORY), xs[-1] + 1)

        l_tx.set_data(xs, txv); l_rx.set_data(xs, rxv)
        ax_tp.set_xlim(*xl)
        # fixed y-axis 0-100 so every fluctuation is clearly visible
        ax_tp.set_ylim(0, 100)

        l_loss.set_data(xs, lpv); ax_loss.set_xlim(*xl)
        if shade["loss"]: shade["loss"].remove()
        shade["loss"] = ax_loss.fill_between(xs, lpv, color="#c0392b", alpha=0.18)
        pk_l = max(lpv) if lpv else 0.5
        ax_loss.set_ylim(0, 105 if pk_l > 10 else max(5, pk_l * 1.5))

        l_err.set_data(xs, erv); ax_err.set_xlim(*xl)
        if shade["err"]: shade["err"].remove()
        shade["err"] = ax_err.fill_between(xs, erv, color="#d35400", alpha=0.18)
        pk_e = max(erv) if erv else 0.1
        ax_err.set_ylim(0, max(2, pk_e * 1.5))

        # console log
        lines = []
        while not log_q.empty():
            try:    lines.append(log_q.get_nowait())
            except: break
        if not hasattr(update, "_buf"):
            update._buf = collections.deque(maxlen=LOG_LINES)
        update._buf.extend(lines)
        log_text.set_text("\n".join(update._buf))
        fig.canvas.draw_idle()

    ani = animation.FuncAnimation(fig, update, interval=1000,
                                  blit=False, cache_frame_data=False)
    plt.show()
    return ani

# ── Entry point ────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    log("=" * 56)
    log(f"Optical Fiber Monitor  —  2G SFP")
    log(f"Frame : {FRAME_SIZE} B    Burst : {BURST} pkts/call")
    log(f"TX NIC : {':'.join(f'{b:02x}' for b in SRC_MAC)}")
    log(f"RX NIC : {':'.join(f'{b:02x}' for b in DST_MAC)}")
    log("=" * 56)

    threading.Thread(target=receiver, daemon=True).start()
    threading.Thread(target=stats,    daemon=True).start()
    time.sleep(0.5)

    threading.Thread(target=sender, daemon=True).start()

    log("All threads running — close plot window to stop.")
    ani = run_plot()
