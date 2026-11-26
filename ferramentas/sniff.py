#!/usr/bin/env python3
"""Escuta passivamente os canais HID do mouse e do fone e registra tudo que chega.
Tambem tenta ler o feature report 6 do mouse. Uso: python3 sniff.py [segundos]"""
import fcntl, glob, os, select, sys, time

DEVS = {"25A7:0000FA61": "mouse", "373B:000011CB": "fone"}

def hidiocgfeature(n):
    return (3 << 30) | (n << 16) | (ord("H") << 8) | 0x07

def nodes():
    out = []
    for p in sorted(glob.glob("/sys/class/hidraw/hidraw*")):
        ue = open(p + "/device/uevent").read()
        for key, name in DEVS.items():
            if key in ue:
                phys = [l for l in ue.splitlines() if l.startswith("HID_PHYS")][0]
                out.append(("/dev/" + os.path.basename(p), name, phys.split("/")[-1]))
    return out

def main():
    dur = float(sys.argv[1]) if len(sys.argv) > 1 else 30
    fds = {}
    for dev, name, iface in nodes():
        try:
            fd = os.open(dev, os.O_RDWR | os.O_NONBLOCK)
        except OSError as e:
            print(f"{dev} {name} {iface}: SEM ACESSO ({e})"); continue
        fds[fd] = f"{dev} {name} {iface}"
        print(f"aberto {fds[fd]}")
        if name == "mouse":
            for rid in (2, 4, 6):
                buf = bytearray([rid] + [0] * 16)
                try:
                    n = fcntl.ioctl(fd, hidiocgfeature(len(buf)), buf)
                    print(f"  GET_FEATURE {rid}: {bytes(buf[:n]).hex(' ')}")
                except OSError as e:
                    print(f"  GET_FEATURE {rid}: erro {e.errno}")
    t0 = time.time()
    while fds and time.time() - t0 < dur:
        r, _, _ = select.select(list(fds), [], [], 1)
        for fd in r:
            try:
                data = os.read(fd, 64)
            except OSError:
                continue
            print(f"{time.time()-t0:7.2f}s {fds[fd]}: {data.hex(' ')}", flush=True)

main()
