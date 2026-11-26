"""Acesso aos dispositivos: receptor Compx do mouse e dongle do fone Havit H2015 Pro.

Tudo aqui so LE dos dispositivos; nada e escrito neles.
"""
import fcntl
import glob
import json
import os
import select
import termios
import threading
import time
import tty
from dataclasses import dataclass, field
from pathlib import Path

MOUSE_ID = ("25A7", "FA61")   # Compx 2.4G Receiver
FONE_ID = ("373B", "11CB")    # Havit H2015 Pro (dongle 2.4G)

DADOS = Path.home() / ".local/share/monitor-bateria"


def _hidiocgfeature(n):
    return (3 << 30) | (n << 16) | (ord("H") << 8) | 0x07


def achar_hidraw(vid, pid, interface):
    """Devolve /dev/hidrawN do dispositivo vid:pid na interface USB pedida."""
    alvo = f"{vid}:0000{pid}".upper()
    for p in sorted(glob.glob("/sys/class/hidraw/hidraw*")):
        try:
            ue = Path(p, "device/uevent").read_text()
        except OSError:
            continue
        campos = dict(l.split("=", 1) for l in ue.splitlines() if "=" in l)
        if (alvo in campos.get("HID_ID", "").upper()
                and campos.get("HID_PHYS", "").endswith(f"/input{interface}")):
            return "/dev/" + os.path.basename(p)
    return None


def achar_tty(vid, pid):
    for p in sorted(glob.glob("/sys/class/tty/ttyACM*")):
        dev = Path(p, "device").resolve()
        usb = dev.parent
        try:
            if (Path(usb, "idVendor").read_text().strip().upper() == vid
                    and Path(usb, "idProduct").read_text().strip().upper() == pid):
                return "/dev/" + os.path.basename(p)
        except OSError:
            continue
    return None


def registrar(arquivo, linha):
    DADOS.mkdir(parents=True, exist_ok=True)
    with open(DADOS / arquivo, "a") as f:
        f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {linha}\n")


@dataclass
class Leitura:
    conectado: bool = False
    porcentagem: int | None = None
    detalhe: str = ""
    selo: str | None = None       # etiqueta ao lado do nome ("experimental", "última leitura")
    erro: str | None = None


class Mouse:
    """Le o feature report 6 do receptor (hipotese: bytes 0x64 = % de bateria)
    e acompanha o movimento pelo report 1 para saber se o mouse esta ligado."""

    def __init__(self):
        self.ultimo_movimento = None
        self.ultimo_bruto = None
        self._fd = None
        self._dev = None
        threading.Thread(target=self._escutar, daemon=True).start()

    def _abrir(self):
        dev = achar_hidraw(*MOUSE_ID, interface=1)
        if dev != self._dev:
            if self._fd is not None:
                os.close(self._fd)
            self._fd, self._dev = None, dev
            if dev:
                self._fd = os.open(dev, os.O_RDWR | os.O_NONBLOCK)
        return self._fd

    def _escutar(self):
        while True:
            dev = achar_hidraw(*MOUSE_ID, interface=1)
            if not dev:
                time.sleep(3)
                continue
            try:
                fd = os.open(dev, os.O_RDONLY | os.O_NONBLOCK)
            except OSError:
                time.sleep(3)
                continue
            try:
                while True:
                    r, _, _ = select.select([fd], [], [], 5)
                    if r:
                        d = os.read(fd, 64)
                        if d[:1] == b"\x01":
                            self.ultimo_movimento = time.time()
                        else:
                            registrar("mouse-pacotes.log", d.hex(" "))
            except OSError:
                pass
            finally:
                os.close(fd)

    def ler(self):
        try:
            fd = self._abrir()
        except OSError as e:
            return Leitura(erro=f"Sem permissão: {e.strerror}")
        if fd is None:
            return Leitura(detalhe="Receptor não encontrado")
        buf = bytearray([6] + [0] * 8)
        try:
            n = fcntl.ioctl(fd, _hidiocgfeature(len(buf)), buf)
        except OSError as e:
            self._dev = None
            return Leitura(erro=f"Falha ao ler o receptor ({e.strerror})")
        bruto = bytes(buf[:n])
        if bruto.hex() != self.ultimo_bruto:
            self.ultimo_bruto = bruto.hex()
            registrar("mouse-report6.log", bruto.hex(" "))
        pct = bruto[3] if len(bruto) > 3 and bruto[3] <= 100 else None

        if self.ultimo_movimento is None:
            detalhe = "Mova o mouse para confirmar que está ligado"
        else:
            seg = int(time.time() - self.ultimo_movimento)
            detalhe = "Em uso agora" if seg < 60 else f"Último movimento há {_tempo(seg)}"
        return Leitura(conectado=True, porcentagem=pct, detalhe=detalhe, selo="experimental")


class Fone:
    """No Bluetooth a bateria vem do UPower; no 2.4G vem do pacote 83 que o
    dongle manda pela porta serial quando o fone conecta. Aqui só
    escutamos (sem enviar nada) os canais HID e serial e registramos
    qualquer pacote que chegar, para descobrir o formato."""

    def __init__(self):
        self.pacotes = 0
        self.ultimo_pacote = None
        threading.Thread(target=self._escutar, daemon=True).start()

    def _escutar(self):
        while True:
            caminhos = [achar_hidraw(*FONE_ID, interface=3),
                        achar_hidraw(*FONE_ID, interface=4),
                        achar_tty(*FONE_ID)]
            fds = {}
            for c in filter(None, caminhos):
                try:
                    fd = os.open(c, os.O_RDONLY | os.O_NONBLOCK | os.O_NOCTTY)
                    if c.startswith("/dev/tty"):
                        tty.setraw(fd)   # sem eco de volta para o dongle e sem mexer nos bytes
                    fds[fd] = c
                except (OSError, termios.error):
                    pass
            if not fds:
                time.sleep(3)
                continue
            try:
                while True:
                    r, _, _ = select.select(list(fds), [], [], 5)
                    for fd in r:
                        d = os.read(fd, 256)
                        if not d:
                            raise OSError
                        self.pacotes += 1
                        self.ultimo_pacote = (fds[fd], d.hex(" "))
                        registrar("fone-pacotes.log", f"{fds[fd]} {d.hex(' ')}")
                        bat = bateria_do_pacote(d)
                        if bat == "carregando":
                            self._salvar(carregando=True)
                        elif bat is not None:   # ao tirar o cabo chega a % real
                            self._salvar(pct=bat, fonte="2.4G", quando=time.time(),
                                         carregando=False)
            except OSError:
                pass
            finally:
                for fd in fds:
                    os.close(fd)

    def ler(self):
        bt = bateria_bluetooth("H2015")
        if bt is not None:
            ultima = self._ultima()
            if not ultima or ultima["pct"] != bt:
                registrar("fone-bluetooth.log", f"{bt}%")
            self._salvar(pct=bt, fonte="Bluetooth", quando=time.time(), carregando=False)
            return Leitura(conectado=True, porcentagem=bt, detalhe="Conectado via Bluetooth")

        ultima = self._ultima() or {}
        dongle = achar_hidraw(*FONE_ID, interface=3) is not None
        modo = "Conectado via dongle 2.4G" if dongle else "Desconectado"
        # o aviso de carga só vem no 1º minuto após ligar o cabo; ao tirar o cabo
        # o dongle manda a % real, que desliga o "carregando"
        if dongle and ultima.get("carregando"):
            modo += " · ⚡ carregando"
        if ultima.get("pct") is None:
            return Leitura(conectado=dongle,
                           detalhe=f"{modo} · desligue e ligue o fone para ler a bateria")
        idade = _tempo(int(time.time() - ultima["quando"]))
        if ultima.get("fonte") == "2.4G":
            return Leitura(conectado=dongle, porcentagem=ultima["pct"],
                           detalhe=f"{modo} · informado pelo dongle há {idade}")
        return Leitura(conectado=dongle, porcentagem=ultima["pct"], selo="última leitura",
                       detalhe=f"{modo} · lido via Bluetooth há {idade}")

    ARQ_ULTIMA = DADOS / "fone-ultima.json"

    def _salvar(self, **campos):
        """Atualiza só os campos passados (pct/fonte/quando/carregando)."""
        dados = self._ultima() or {}
        dados.update(campos)
        DADOS.mkdir(parents=True, exist_ok=True)
        self.ARQ_ULTIMA.write_text(json.dumps(dados))

    def _ultima(self):
        try:
            return json.loads(self.ARQ_ULTIMA.read_text())
        except (OSError, ValueError):
            return None


def bateria_do_pacote(d):
    """Porta serial do dongle do H2015 Pro. Ao ligar o fone chegam:
    03 02 a1 (ligou), 03 02 a3 (conectou) e 04 00 83 00 XX (bateria).
    XX = % de bateria (confirmado contra o Bluetooth).
    XX = 0xe4 chega a cada ~10 s durante ~1 min após ligar o cabo e NÃO é
    a porcentagem (com 40% real ele manda 0xe4), é só o aviso de carga.
    Ao tirar o cabo chega na hora um pacote com a % real.
    Devolve a porcentagem, "carregando" ou None."""
    for i in range(1, len(d) - 2):
        if d[i - 1] == 0x00 and d[i] == 0x83 and d[i + 1] == 0x00:
            v = d[i + 2]
            if v & 0x80:
                return "carregando"
            if 0 < v <= 100:
                return v
    return None


def bateria_bluetooth(nome):
    """Porcentagem que o fone informa pelo Bluetooth (via UPower), ou None."""
    from gi.repository import Gio, GLib
    try:
        bus = Gio.bus_get_sync(Gio.BusType.SYSTEM)
        res = bus.call_sync("org.freedesktop.UPower", "/org/freedesktop/UPower",
                            "org.freedesktop.UPower", "EnumerateDevices", None,
                            GLib.VariantType("(ao)"), Gio.DBusCallFlags.NONE, 2000, None)
        for caminho in res.unpack()[0]:
            props = bus.call_sync("org.freedesktop.UPower", caminho,
                                  "org.freedesktop.DBus.Properties", "GetAll",
                                  GLib.Variant("(s)", ("org.freedesktop.UPower.Device",)),
                                  GLib.VariantType("(a{sv})"), Gio.DBusCallFlags.NONE,
                                  2000, None).unpack()[0]
            if (nome.lower() in props.get("Model", "").lower()
                    and props.get("NativePath", "").startswith("/org/bluez/")):
                return round(props["Percentage"])
    except GLib.Error:
        pass
    return None


def _tempo(seg):
    if seg < 60:
        return "menos de 1 min"
    if seg < 3600:
        return f"{seg // 60} min"
    if seg < 86400:
        return f"{seg // 3600} h"
    return f"{seg // 86400} dias"
