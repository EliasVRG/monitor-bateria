#!/usr/bin/env python3
"""Monitor de Bateria: janela GTK4/libadwaita com o mouse e o fone."""
import sys

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GLib, Gtk  # noqa: E402

from dispositivos import DADOS, Fone, Mouse  # noqa: E402

APP_ID = "io.github.monitorbateria"
INTERVALO = 30          # segundos entre leituras
ALERTA = 20             # % para avisar bateria fraca

DICAS = {
    "experimental": "Valor lido do receptor/dongle, ainda não confirmado como bateria. "
                    "Ele será confirmado se acompanhar o gasto da bateria com o tempo.",
    "última leitura": "No modo 2.4G o fone não informa a bateria. Este é o último valor "
                      "lido pelo Bluetooth; troque para o Bluetooth para atualizar.",
}

CSS = b"""
.cartao { padding: 18px; }
.pct { font-size: 30px; font-weight: 800; font-feature-settings: "tnum"; }
.pct.baixa { color: @error_color; }
.selo { font-size: 11px; font-weight: 700; padding: 2px 8px; border-radius: 99px;
        background: alpha(@warning_color, 0.18); color: @warning_color; }
"""


class Cartao(Gtk.Box):
    def __init__(self, icone, nome):
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL, spacing=16)
        self.add_css_class("card")
        self.add_css_class("cartao")

        img = Gtk.Image.new_from_icon_name(icone)
        img.set_pixel_size(40)
        img.set_valign(Gtk.Align.CENTER)
        self.append(img)

        col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, hexpand=True)
        topo = Gtk.Box(spacing=8)
        titulo = Gtk.Label(label=nome, xalign=0, hexpand=True)
        titulo.add_css_class("heading")
        self.selo = Gtk.Label(visible=False, valign=Gtk.Align.CENTER)
        self.selo.add_css_class("selo")
        topo.append(titulo)
        topo.append(self.selo)
        col.append(topo)

        linha = Gtk.Box(spacing=12)
        self.pct = Gtk.Label(label="--", xalign=0, width_chars=4)
        self.pct.add_css_class("pct")
        self.barra = Gtk.LevelBar(min_value=0, max_value=100, hexpand=True,
                                  valign=Gtk.Align.CENTER)
        self.barra.add_offset_value("low", ALERTA)
        self.barra.add_offset_value("high", 50)
        self.barra.add_offset_value("full", 100)
        linha.append(self.pct)
        linha.append(self.barra)
        col.append(linha)

        self.status = Gtk.Label(xalign=0, wrap=True)
        self.status.add_css_class("dim-label")
        self.status.add_css_class("caption")
        col.append(self.status)
        self.append(col)

    def mostrar(self, leitura):
        p = leitura.porcentagem
        self.pct.set_label("--" if p is None else f"{p}%")
        if p is not None and p <= ALERTA:
            self.pct.add_css_class("baixa")
        else:
            self.pct.remove_css_class("baixa")
        self.barra.set_value(p or 0)
        self.barra.set_sensitive(p is not None)
        self.selo.set_visible(bool(leitura.selo) and p is not None)
        self.selo.set_label(leitura.selo or "")
        self.selo.set_tooltip_text(DICAS.get(leitura.selo))
        self.status.set_label(leitura.erro or leitura.detalhe)
        self.set_opacity(1.0 if leitura.conectado else 0.6)


class Janela(Adw.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="Bateria", default_width=420)
        self.app = app
        self.mouse, self.fone = Mouse(), Fone()
        self.avisado = set()

        cab = Adw.HeaderBar()
        atualizar = Gtk.Button(icon_name="view-refresh-symbolic", tooltip_text="Atualizar")
        atualizar.connect("clicked", lambda *_: self.atualizar())
        cab.pack_start(atualizar)
        logs = Gtk.Button(icon_name="folder-open-symbolic", tooltip_text="Abrir pasta de registros")
        logs.connect("clicked", self.abrir_logs)
        cab.pack_end(logs)

        corpo = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12,
                        margin_top=12, margin_bottom=16, margin_start=16, margin_end=16)
        self.c_mouse = Cartao("input-mouse-symbolic", "Mouse")
        self.c_fone = Cartao("audio-headset-symbolic", "Fone Havit H2015 Pro")
        corpo.append(self.c_mouse)
        corpo.append(self.c_fone)
        self.rodape = Gtk.Label(xalign=0)
        self.rodape.add_css_class("dim-label")
        self.rodape.add_css_class("caption")
        corpo.append(self.rodape)

        vista = Adw.ToolbarView()
        vista.add_top_bar(cab)
        vista.set_content(corpo)
        self.set_content(vista)

        self.atualizar()
        GLib.timeout_add_seconds(INTERVALO, self.atualizar)
        # o movimento do mouse chega em outra thread; atualiza o texto com mais frequência
        GLib.timeout_add_seconds(5, self._status_mouse)

    def _status_mouse(self):
        self.c_mouse.mostrar(self.mouse.ler())
        return True

    def atualizar(self):
        for nome, disp, cartao in (("Mouse", self.mouse, self.c_mouse),
                                   ("Fone", self.fone, self.c_fone)):
            leitura = disp.ler()
            cartao.mostrar(leitura)
            self.alertar(nome, leitura)
        self.rodape.set_label(f"Atualizado às {GLib.DateTime.new_now_local().format('%H:%M:%S')}"
                              f" · a cada {INTERVALO} s")
        return True

    def alertar(self, nome, leitura):
        p = leitura.porcentagem
        if p is None:
            return
        if p <= ALERTA and nome not in self.avisado:
            self.avisado.add(nome)
            n = Gio.Notification.new(f"Bateria fraca: {nome}")
            n.set_body(f"{nome} com {p}% de bateria.")
            self.app.send_notification(f"bateria-{nome}", n)
        elif p > ALERTA + 5:
            self.avisado.discard(nome)

    def abrir_logs(self, *_):
        DADOS.mkdir(parents=True, exist_ok=True)
        Gtk.FileLauncher.new(Gio.File.new_for_path(str(DADOS))).launch(self, None, None, None)


class App(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.DEFAULT_FLAGS)

    def do_startup(self):
        Adw.Application.do_startup(self)
        Gtk.Window.set_default_icon_name(APP_ID)
        prov = Gtk.CssProvider()
        prov.load_from_data(CSS)
        from gi.repository import Gdk
        Gtk.StyleContext.add_provider_for_display(
            Gdk.Display.get_default(), prov, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

    def do_activate(self):
        janela = self.props.active_window or Janela(self)
        janela.present()


if __name__ == "__main__":
    sys.exit(App().run(sys.argv))
