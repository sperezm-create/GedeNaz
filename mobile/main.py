"""Cliente móvil con el mismo inventario local y TiDB que el escritorio."""
from datetime import date, datetime, timedelta
from decimal import Decimal
import calendar
import math
from pathlib import Path
from threading import Thread

from kivy.app import App
from kivy.animation import Animation
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.graphics import Color, Ellipse, Line, RoundedRectangle
from kivy.metrics import dp
from kivy.properties import ListProperty, StringProperty
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.gridlayout import GridLayout
from kivy.uix.anchorlayout import AnchorLayout
from kivy.uix.label import Label
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.image import Image
from kivy.uix.popup import Popup
from kivy.uix.screenmanager import NoTransition, Screen, ScreenManager, SlideTransition
from kivy.uix.scrollview import ScrollView
from kivy.uix.textinput import TextInput
from kivy.uix.widget import Widget

from database_client import MobileDatabaseClient

BG = (0.976, 0.961, 0.945, 1)
CARD = (1, 1, 1, 1)
FIELD_BG = (0.98, 0.965, 0.933, 1)
TEXT = (0.18, 0.16, 0.15, 1)
MUTED = (0.43, 0.39, 0.34, 1)
BUTTON_PRIMARY = (0.55, 0.35, 0.21, 1)
BUTTON_SECONDARY = (0.37, 0.46, 0.40, 1)
ERROR = (0.65, 0.24, 0.18, 1)
TITLE = (0.49, 0.25, 0.13, 1)
ICON_BG = (0.96, 0.89, 0.78, 1)
SELECTED_FIELD_BG = (0.91, 0.84, 0.74, 1)
DATA_PANEL = (0.93, 0.94, 0.92, 1)
Window.clearcolor = BG
CATEGORIES = ("Anillo", "Pulsera", "Collar", "Aros", "Otros")
TABLES = {
    "Productos": "producto", "Ventas": "venta", "Detalle de ventas": "detalle_venta",
    "Planes de pago": "plan_pago", "Cuotas": "cuota", "Abonos": "abono",
}
MONTHS = ("Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio",
          "Julio", "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre")


def make_field(hint, text="", input_filter=None, password=False):
    return TextInput(
        hint_text=hint, text=str(text), password=password, multiline=False,
        size_hint_y=None, height=dp(48),
        background_normal="", background_active="", background_color=FIELD_BG,
        foreground_color=TEXT, cursor_color=TEXT, padding=(dp(12), dp(12)),
        input_filter=input_filter,
    )


class RaisedButton(Button):
    def __init__(self, surface_color, font_size="14sp", **kwargs):
        super().__init__(
            background_normal="", background_down="", background_color=(0, 0, 0, 0),
            color=(1, 1, 1, 1), bold=True, font_size=font_size, **kwargs,
        )
        self.surface_color = surface_color
        with self.canvas.before:
            self.shadow_tint = Color(.16, .12, .08, .2)
            self.shadow = RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(9)])
            self.surface_tint = Color(*self.surface_color)
            self.surface = RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(9)])
        # Kivy 3's Button no longer exposes the legacy `state` event here.
        self.bind(pos=self._update_surface, size=self._update_surface,
                  disabled=self._update_surface)
        self._update_surface()

    def _update_surface(self, *_):
        x, y = self.pos
        self.shadow.pos = (x, y - dp(3))
        self.shadow.size = self.size
        pressed = False
        self.surface.pos = (x, y - dp(2) if pressed else y)
        self.surface.size = self.size
        self.shadow_tint.a = .1 if pressed else .22
        self.surface_tint.rgba = (0.68, 0.68, 0.68, 1) if self.disabled else self.surface_color


class ArrowBackButton(ButtonBehavior, FloatLayout):
    def __init__(self, callback, **kwargs):
        super().__init__(size_hint=(None, None), size=(dp(48), dp(40)), **kwargs)
        self.bind(on_release=callback, pos=self._update_surface, size=self._update_surface)
        with self.canvas.before:
            self._shadow_color = Color(.16, .12, .08, .22)
            self._shadow = RoundedRectangle(radius=[dp(9)])
            self._surface_color = Color(*BUTTON_SECONDARY)
            self._surface = RoundedRectangle(radius=[dp(9)])
        self.icon = Image(
            source=str(Path(__file__).parent / "assets" / "back_arrow.png"),
            size_hint=(None, None), size=(dp(25), dp(25)),
            pos_hint={"center_x": .5, "center_y": .5},
            allow_stretch=True, keep_ratio=True,
        )
        self.add_widget(self.icon)
        self._update_surface()

    def _update_surface(self, *_):
        self._shadow.pos = (self.x, self.y-dp(3))
        self._shadow.size = self.size
        self._surface.pos = (self.x, self.y-dp(2))
        self._surface.size = self.size


def make_button(text, callback, secondary=False, height=48, width=None, centered=False, font_size="14sp"):
    # Numeric font sizes are pixels in Kivy; convert them to dp-scaled sp so
    # compact navigation buttons remain readable on high-density phones.
    if isinstance(font_size, (int, float)):
        font_size = f"{font_size}sp"
    item = RaisedButton(
        BUTTON_SECONDARY if secondary else BUTTON_PRIMARY,
        text=text, size_hint_y=None, height=dp(height), font_size=font_size,
    )
    if width is not None:
        item.size_hint_x = None
        item.width = dp(width)
    if centered:
        item.pos_hint = {"center_x": .5}
    item.bind(on_release=callback)
    return item


def styled_popup(title, content, size_hint=(.9, None), height=dp(250), auto_dismiss=True):
    card = BoxLayout(orientation="vertical", padding=(dp(16), dp(20)), spacing=dp(10))
    with card.canvas.before:
        Color(*CARD)
        card._surface = RoundedRectangle(pos=card.pos, size=card.size, radius=[dp(16)])
    card.bind(pos=lambda widget, *_: setattr(widget._surface, "pos", widget.pos),
              size=lambda widget, *_: setattr(widget._surface, "size", widget.size))
    if title:
        title_label = Label(
            text=title, color=TITLE, bold=True, font_size="18sp",
            size_hint_y=None, height=dp(34), halign="left", valign="middle",
        )
        title_label.bind(
            size=lambda widget, _size: setattr(
                widget, "text_size", (max(widget.width, dp(1)), widget.height),
            ),
        )
        card.add_widget(title_label)
    card.add_widget(content)
    return Popup(
        title="", content=card, size_hint=size_hint, height=height,
        auto_dismiss=auto_dismiss, background="", background_color=(0, 0, 0, 0),
        separator_height=0, pos_hint={"center_x": .5, "center_y": .5},
    )


class ToastBanner(BoxLayout):
    """Compact status message that animates in below the top edge."""

    def __init__(self, message, error=False, **kwargs):
        super().__init__(
            orientation="vertical", size_hint=(None, None),
            width=min(Window.width * .88, dp(420)), height=dp(56),
            padding=(dp(14), dp(9)), **kwargs,
        )
        self._color = (0.58, 0.22, 0.17, .98) if error else (0.25, 0.39, 0.31, .98)
        with self.canvas.before:
            Color(.12, .10, .08, .18)
            self._shadow = RoundedRectangle(radius=[dp(12)])
            self._tint = Color(*self._color)
            self._surface = RoundedRectangle(radius=[dp(12)])
        self.message_label = Label(
            text=message, color=(1, 1, 1, 1), bold=True, font_size="13sp",
            halign="center", valign="middle", size_hint_y=None,
            text_size=(self.width-dp(28), None),
        )
        self.message_label.bind(texture_size=self._fit_message)
        self.add_widget(self.message_label)
        self.bind(pos=self._sync_surface, size=self._sync_surface, width=self._sync_text_size)
        self._sync_surface()

    def _fit_message(self, _label, size):
        self.message_label.height = size[1]
        self.height = max(dp(52), size[1] + dp(18))

    def _sync_text_size(self, *_):
        self.message_label.text_size = (self.width-dp(28), None)

    def _sync_surface(self, *_):
        self._shadow.pos = (self.x, self.y-dp(3))
        self._shadow.size = self.size
        self._surface.pos = self.pos
        self._surface.size = self.size


class SelectChevron(BoxLayout):
    def __init__(self, **kwargs):
        super().__init__(size_hint=(None, 1), width=dp(34), **kwargs)
        with self.canvas:
            Color(*TITLE)
            self._lines = Line(points=(0, 0, 0, 0, 0, 0), width=dp(1.5))
        self.bind(pos=self._center_icon, size=self._center_icon)
        self._center_icon()

    def _center_icon(self, *_):
        cx, cy = self.center
        self._lines.points = (cx-dp(4), cy+dp(2), cx, cy-dp(2), cx+dp(4), cy+dp(2))


class SelectHeader(ButtonBehavior, BoxLayout):
    text = StringProperty("")

    def __init__(self, surface_color=FIELD_BG, label_color=TEXT, **kwargs):
        super().__init__(orientation="horizontal", spacing=0, **kwargs)
        with self.canvas.before:
            Color(*surface_color)
            self._surface = RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(9)])
        self.bind(pos=self._sync_surface, size=self._sync_surface, text=self._sync_text)
        self.label = Label(
            text=self.text, color=label_color, bold=True, font_size="14sp",
            halign="left", valign="middle", padding=(dp(12), 0),
        )
        self.add_widget(self.label)
        self.add_widget(SelectChevron())
        self._sync_surface()

    def _sync_surface(self, *_):
        self._surface.pos = self.pos
        self._surface.size = self.size
        self.label.text_size = (max(self.width-dp(38), dp(20)), self.height)

    def _sync_text(self, *_):
        self.label.text = self.text


class SelectOption(Button):
    def __init__(self, value, callback, **kwargs):
        super().__init__(
            text=str(value), size_hint_y=None, height=dp(36),
            background_normal="", background_down="", background_color=(0, 0, 0, 0),
            color=TEXT, font_size="13sp", halign="left", valign="middle",
            padding=(dp(12), 0), **kwargs,
        )
        with self.canvas.before:
            self._tint = Color(*CARD)
            self._surface = RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(6)])
        self.bind(pos=self._sync_surface, size=self._sync_surface)
        self.bind(on_release=lambda *_: callback(value))
        self._sync_surface()

    def _sync_surface(self, *_):
        self._surface.pos = self.pos
        self._surface.size = self.size

class CompactSelect(BoxLayout):
    """Inline animated selection field; options expand in flow without covering content."""

    text = StringProperty("")
    values = ListProperty([])

    def __init__(self, text="", values=(), emphasized=True, **kwargs):
        kwargs.pop("size_hint_y", None)
        kwargs.pop("height", None)
        super().__init__(orientation="vertical", size_hint_y=None, height=dp(46), spacing=0, **kwargs)
        self.text = str(text)
        self.values = list(values)
        self._expanded = False
        self.header = SelectHeader(
            text=self.text or "Seleccionar",
            surface_color=SELECTED_FIELD_BG if emphasized else FIELD_BG,
            label_color=TITLE if emphasized else TEXT,
            size_hint_y=None, height=dp(46),
        )
        self.add_widget(self.header)
        self.panel = BoxLayout(
            orientation="vertical", size_hint_y=None, height=0, opacity=0,
            disabled=True, padding=(dp(3), dp(4)),
        )
        with self.panel.canvas.before:
            Color(*CARD)
            self._panel_background = RoundedRectangle(
                pos=self.panel.pos, size=self.panel.size, radius=[dp(9)],
            )
        self.panel.bind(pos=self._sync_panel, size=self._sync_panel, height=self._sync_height)
        self.option_scroll = ScrollView(size_hint_y=None, height=0, opacity=0, do_scroll_x=False)
        self.option_list = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(2))
        self.option_list.bind(minimum_height=self.option_list.setter("height"))
        self.option_scroll.add_widget(self.option_list)
        self.panel.add_widget(self.option_scroll)
        self.add_widget(self.panel)
        self.header.bind(on_release=self.toggle)
        self.bind(text=self._sync_text, values=self._rebuild_options)
        self._sync_text()
        self._rebuild_options()

    def _sync_text(self, *_):
        if hasattr(self, "header"):
            self.header.text = self.text or "Seleccionar"

    def _sync_panel(self, *_):
        self._panel_background.pos = self.panel.pos
        self._panel_background.size = self.panel.size

    def _sync_height(self, *_):
        self.height = self.header.height + self.panel.height

    def _rebuild_options(self, *_):
        if not hasattr(self, "option_list"):
            return
        self.option_list.clear_widgets()
        choices = list(self.values) or ["Sin opciones disponibles"]
        for value in choices:
            self.option_list.add_widget(SelectOption(
                value, self._choose, disabled=not self.values,
            ))
        if self._expanded:
            self._animate_open()

    def _choose(self, value):
        if value not in self.values:
            return
        self.text = str(value)
        self.close()

    def toggle(self, *_):
        self.open() if not self._expanded else self.close()

    def open(self):
        if not self.values or self._expanded:
            return
        self._expanded = True
        self.panel.disabled = False
        self._animate_open()

    def _animate_open(self):
        max_height = dp(222)
        target = min(len(self.values) * dp(38) + dp(8), max_height)
        Animation.cancel_all(self.option_scroll, "height", "opacity")
        Animation(height=target-dp(8), opacity=1, duration=.18, t="out_cubic").start(self.option_scroll)
        Animation.cancel_all(self.panel, "height", "opacity")
        Animation(height=target, opacity=1, duration=.18, t="out_cubic").start(self.panel)

    def close(self):
        if not self._expanded:
            return
        self._expanded = False
        Animation.cancel_all(self.panel, "height", "opacity")
        animation = Animation(height=0, opacity=0, duration=.14, t="in_cubic")
        animation.bind(on_complete=lambda *_: setattr(self.panel, "disabled", True))
        animation.start(self.panel)
        Animation(height=0, opacity=0, duration=.14, t="in_cubic").start(self.option_scroll)


class CloudIcon(BoxLayout):
    """Small vector icon that does not depend on a device font or emoji glyphs."""

    def __init__(self, kind, **kwargs):
        super().__init__(size_hint=(None, None), size=(dp(46), dp(46)), **kwargs)
        self.kind = kind
        self.bind(pos=self._draw, size=self._draw)
        self._draw()

    def _draw(self, *_):
        self.canvas.clear()
        cx, cy = self.center
        radius = min(self.width, self.height) * .47
        with self.canvas:
            Color(*ICON_BG)
            Ellipse(pos=(cx-radius, cy-radius), size=(radius*2, radius*2))
            Color(*TITLE)
            if self.kind == "list":
                for offset in (-.28, 0, .28):
                    dot = radius*.12
                    Ellipse(pos=(cx-radius*.55, cy+radius*offset-dot/2), size=(dot, dot))
                    Line(points=(cx-radius*.30, cy+radius*offset,
                                 cx+radius*.53, cy+radius*offset), width=dp(2.2))
            else:
                # Caja abierta y flecha con trazo geométrico para distinguir enviar/descargar.
                Line(points=(cx-radius*.48, cy-radius*.22,
                             cx-radius*.48, cy-radius*.43,
                             cx+radius*.48, cy-radius*.43,
                             cx+radius*.48, cy-radius*.22), width=dp(2.3), cap="square")
                if self.kind == "upload":
                    Line(points=(cx, cy-radius*.20, cx, cy+radius*.34), width=dp(2.6))
                    Line(points=(cx-radius*.22, cy+radius*.13, cx, cy+radius*.36,
                                 cx+radius*.22, cy+radius*.13), width=dp(2.6))
                else:
                    Line(points=(cx, cy+radius*.36, cx, cy-radius*.20), width=dp(2.6))
                    Line(points=(cx-radius*.22, cy+radius*.01, cx, cy-radius*.22,
                                 cx+radius*.22, cy+radius*.01), width=dp(2.6))


class CloudActionCard(BoxLayout):
    def __init__(self, kind, title, description, action_text, callback, **kwargs):
        super().__init__(
            orientation="vertical", padding=dp(14), spacing=dp(8),
            size_hint_y=None, height=dp(190), **kwargs,
        )
        with self.canvas.before:
            Color(*CARD)
            self._background = RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(14)])
        self.bind(pos=self._sync_background, size=self._sync_background)
        heading = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(10))
        icon_anchor = AnchorLayout(
            size_hint=(None, 1), width=dp(52), anchor_x="center", anchor_y="center",
        )
        icon_anchor.add_widget(CloudIcon(kind))
        heading.add_widget(icon_anchor)
        heading.add_widget(Label(
            text=title, color=TITLE, bold=True, font_size="16sp",
            halign="left", valign="middle", text_size=(Window.width-dp(125), dp(48)),
        ))
        self.add_widget(heading)
        self.add_widget(Label(
            text=description, color=MUTED, font_size="13sp", halign="left", valign="top",
            text_size=(Window.width-dp(76), dp(48)),
        ))
        self.add_widget(make_button(action_text, callback, height=42, width=160, centered=True))

    def _sync_background(self, *_):
        self._background.pos = self.pos
        self._background.size = self.size


def add_wrapped_label(parent, text, font_size=14, color=TEXT, bold=False, padding=6):
    label = Label(
        text=text, color=color, bold=bold, font_size=f"{font_size}sp",
        halign="left", valign="middle", size_hint_y=None,
        text_size=(Window.width - dp(44), None), padding=(dp(padding), dp(4)),
    )
    label.bind(texture_size=lambda widget, size: setattr(widget, "height", max(size[1], dp(30))))
    parent.add_widget(label)
    return label


def parse_datetime(value):
    if isinstance(value, datetime):
        return value
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).replace(tzinfo=None)
    except ValueError:
        return None


def money(value):
    try:
        amount = Decimal(str(value))
        return f"${amount:,.0f}".replace(",", ".")
    except Exception:
        return f"${value}"


class MainMenuScreen(Screen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        anchor = AnchorLayout(anchor_x="center", anchor_y="center", padding=dp(22))
        box = BoxLayout(orientation="vertical", size_hint=(1, None), height=dp(176), spacing=dp(12))
        self.menu_box = box
        box.add_widget(Label(
            text="Gedenaz", color=TITLE, font_size="32sp", bold=True,
            halign="center", valign="middle", size_hint_y=None, height=dp(48),
            text_size=(Window.width-dp(44), dp(48)),
        ))
        box.add_widget(Label(
            text="Gestor de Inventario", color=MUTED, font_size="15sp",
            halign="center", valign="middle", size_hint_y=None, height=dp(24),
            text_size=(Window.width-dp(44), dp(24)),
        ))
        choices = GridLayout(cols=2, size_hint_y=None, height=dp(68), spacing=dp(12))
        self.local_button = make_button("Inventario local", self.open_local, height=58)
        self.cloud_button = make_button("Datos en la nube", self.open_cloud, height=58)
        choices.add_widget(self.local_button)
        choices.add_widget(self.cloud_button)
        box.add_widget(choices)
        self.loading_row = BoxLayout(
            size_hint_y=None, height=0, opacity=0, disabled=True, spacing=dp(8),
            size_hint_x=None, width=dp(230), pos_hint={"center_x": .5},
        )
        self.loading_indicator = LoadingIndicator()
        self.loading_row.add_widget(self.loading_indicator)
        self.loading_row.add_widget(Label(
            text="Cargando información", color=MUTED, font_size="13sp", halign="left",
        ))
        box.add_widget(self.loading_row)
        anchor.add_widget(box)
        self.add_widget(anchor)

    def ensure_connected(self):
        app = App.get_running_app()
        return app.database_client

    def open_local(self, *_):
        client = self.ensure_connected()
        if client is None:
            return
        app = App.get_running_app()
        client.select_database("local")
        app.current_database = "local"
        self._open_with_slide(app.screen_manager, "inventory", "left")

    def open_cloud(self, *_):
        client = self.ensure_connected()
        if client is None:
            return
        app = App.get_running_app()
        client.select_database("cloud")
        if getattr(app, "cloud_connection_checked", False):
            app.current_database = "cloud"
            self._open_with_slide(app.screen_manager, "cloud_menu", "right")
            return
        self.local_button.disabled = True
        self.cloud_button.disabled = True
        self.loading_row.height = dp(34)
        self.menu_box.height = dp(210)
        self.loading_row.opacity = 1
        self.loading_row.disabled = False
        self.loading_indicator.start()
        Thread(target=self._check_cloud, args=(client,), daemon=True).start()

    def _check_cloud(self, client):
        try:
            client.health()
        except RuntimeError as error:
            print(f"[TiDB] Falló la conexión desde el móvil: {error}")
            Clock.schedule_once(lambda _dt, detail=str(error): self._cloud_unavailable(detail), 0)
        else:
            Clock.schedule_once(lambda _dt: self._cloud_ready(), 0)

    def _stop_cloud_loading(self):
        self.loading_indicator.stop()
        self.loading_row.height = 0
        self.menu_box.height = dp(176)
        self.loading_row.opacity = 0
        self.loading_row.disabled = True
        self.local_button.disabled = False
        self.cloud_button.disabled = False

    def _cloud_unavailable(self, detail=""):
        self._stop_cloud_loading()
        message = "No se pudo conectar a TiDB."
        if detail:
            message += f"\n{detail}"
        App.get_running_app().notify(message, True)

    def _cloud_ready(self):
        self._stop_cloud_loading()
        app = App.get_running_app()
        app.cloud_connection_checked = True
        app.current_database = "cloud"
        self._open_with_slide(app.screen_manager, "cloud_menu", "right")

    @staticmethod
    def _open_with_slide(manager, screen, direction):
        transition = SlideTransition(direction=direction, duration=.24)
        transition.bind(on_complete=lambda *_: setattr(manager, "transition", NoTransition()))
        manager.transition = transition
        manager.current = screen

    @staticmethod
    def show_message(title, message):
        content = BoxLayout(orientation="vertical", padding=dp(14), spacing=dp(10))
        add_wrapped_label(content, message, 13, TEXT)
        popup = styled_popup(title, content, size_hint=(.9, None), height=dp(230))
        content.add_widget(make_button("Aceptar", lambda *_: popup.dismiss(), width=140, centered=True))
        popup.open()

class CloudMenuScreen(Screen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.sync_in_progress = False
        scroll = ScrollView(do_scroll_x=False)
        box = BoxLayout(orientation="vertical", padding=dp(18), spacing=dp(10), size_hint_y=None)
        box.bind(minimum_height=box.setter("height"))
        box.add_widget(make_button("Menú", self.back, secondary=True, width=150))
        box.add_widget(Label(text="Base de datos en la Nube", color=TITLE, font_size="27sp", bold=True,
                             size_hint_y=None, height=dp(48), halign="left"))
        add_wrapped_label(box, "Consulta o actualiza la información de tu equipo.", 13, MUTED)
        self._card(box, "list", "Consultar información", "Revisa productos, ventas y pagos guardados.",
                   "Ver información", self.consult)
        self._card(box, "upload", "Enviar datos a la nube", "Reemplaza la nube; elimina productos borrados sin ventas y conserva los ligados al historial.",
                   "Enviar copia", lambda *_: self.confirm_sync("local_to_cloud"))
        self._card(box, "download", "Descargar información", "La información de la nube reemplazará la de este dispositivo.",
                   "Descargar", lambda *_: self.confirm_sync("cloud_to_local"))
        scroll.add_widget(box)
        self.add_widget(scroll)

    @staticmethod
    def _card(parent, kind, title, description, action_text, callback):
        parent.add_widget(CloudActionCard(kind, title, description, action_text, callback))

    def back(self, *_):
        App.get_running_app().screen_manager.current = "menu"

    def consult(self, *_):
        app = App.get_running_app()
        app.screen_manager.current = "cloud_data"

    def confirm_sync(self, direction):
        title, warning, action, progress = (
            ("Enviar una copia", "La información compartida se reemplazará con los datos de este dispositivo. Los productos eliminados sin ventas se borrarán; los asociados a ventas se conservarán inactivos para mantener el historial. ¿Deseas continuar?",
             App.get_running_app().database_client.copy_local_to_cloud, "Enviando información…")
            if direction == "local_to_cloud"
            else ("Descargar información", "Los datos de este dispositivo se reemplazarán con la información compartida. ¿Deseas continuar?",
                  App.get_running_app().database_client.copy_cloud_to_local, "Descargando información…")
        )
        content = BoxLayout(orientation="vertical", spacing=dp(12))
        content.add_widget(Label(text=warning, color=TEXT, font_size="14sp", halign="left",
                                 valign="middle", text_size=(Window.width*0.78, dp(82))))
        buttons = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(10))
        popup = styled_popup(title, content, size_hint=(.88, None), height=dp(220), auto_dismiss=False)
        buttons.add_widget(make_button("Cancelar", lambda *_: popup.dismiss(), secondary=True, height=42))
        buttons.add_widget(make_button("Continuar", lambda *_: self.run_sync(action, popup, progress), height=42))
        content.add_widget(buttons)
        popup.open()

    def run_sync(self, action, popup, progress):
        popup.dismiss()
        if self.sync_in_progress:
            return
        self.sync_in_progress = True
        app = App.get_running_app()
        app.notify(progress)

        def worker():
            try:
                counts = action()
                count = sum(counts.values())
            except Exception:
                Clock.schedule_once(self._sync_failed, 0)
                return

            target_mode = "cloud" if progress.startswith("Enviando") else "local"
            Clock.schedule_once(lambda _dt: self._sync_succeeded(count, target_mode), 0)

        Thread(target=worker, daemon=True).start()

    def _sync_failed(self, *_):
        self.sync_in_progress = False
        App.get_running_app().notify("No se pudo completar. Revisa tu conexión e inténtalo nuevamente.", True)

    def _sync_succeeded(self, count, target_mode):
        self.sync_in_progress = False
        app = App.get_running_app()
        app.database_client.select_database(target_mode)
        app.current_database = target_mode
        for screen_name in ("inventory", "sales", "calendar", "stats", "cloud_data"):
            screen = app.screen_manager.get_screen(screen_name)
            screen._loaded_modes.discard(target_mode)
            screen._auto_requested_modes.discard(target_mode)
        if target_mode == "local":
            app.screen_manager.current = "inventory"
        app.notify(f"Información actualizada. Registros procesados: {count}.")


class BaseFeatureScreen(Screen):
    def setup(self, title, show_feature_navigation=True, arrow_back=False):
        self.root_box = BoxLayout(orientation="vertical", padding=dp(10), spacing=dp(6))
        top = FloatLayout(size_hint_y=None, height=dp(42))
        if arrow_back:
            back_button = ArrowBackButton(self.back_to_cloud_menu)
        else:
            back_button = make_button("Menú", self.back_to_menu, secondary=True, height=40, width=92)
        back_button.pos_hint = {"x": 0, "center_y": .5}
        top.add_widget(back_button)
        mode = App.get_running_app().current_database
        self.mode_label = Label(
            text=f"({'En este dispositivo' if mode == 'local' else 'En la nube'})",
            color=MUTED, font_size="14sp", halign="center", valign="middle",
            size_hint=(1, 1), pos_hint={"center_x": .5, "center_y": .5},
        )
        top.add_widget(self.mode_label)
        self.root_box.add_widget(top)
        self.root_box.add_widget(Label(text=title, color=TITLE, font_size="24sp", bold=True,
                                       size_hint_y=None, height=dp(40)))
        if show_feature_navigation:
            nav = GridLayout(cols=4, size_hint_y=None, height=dp(44), spacing=dp(5))
            for label, screen_name in (("Inventario", "inventory"), ("Ventas", "sales"),
                                       ("Calendario", "calendar"), ("Estadísticas", "stats")):
                nav.add_widget(make_button(
                    label, lambda _btn, *args, name=screen_name: self.go(name),
                    height=40, font_size=12,
                ))
            self.root_box.add_widget(nav)
        self.status = Label(text="", color=MUTED, font_size="12sp", size_hint_y=None, height=0,
                            halign="left", valign="middle", text_size=(Window.width-dp(24), 0))
        self.root_box.add_widget(self.status)
        self.loading_row = BoxLayout(
            size_hint_y=None, height=0, opacity=0, disabled=True,
            spacing=dp(8), padding=(dp(4), 0),
        )
        self.loading_indicator = LoadingIndicator()
        self.loading_row.add_widget(self.loading_indicator)
        self.loading_row.add_widget(Label(
            text="Cargando información", color=MUTED, font_size="13sp", halign="left",
        ))
        self.root_box.add_widget(self.loading_row)
        scroll = ScrollView(do_scroll_x=False)
        self.body = BoxLayout(orientation="vertical", padding=(dp(2), dp(4)), spacing=dp(8), size_hint_y=None)
        self.body.bind(minimum_height=self.body.setter("height"))
        scroll.add_widget(self.body)
        self.root_box.add_widget(scroll)
        self.add_widget(self.root_box)
        self._async_loading = False
        self._loaded_modes = set()
        self._auto_requested_modes = set()

    def on_pre_enter(self, *_):
        mode = App.get_running_app().current_database
        self.mode_label.text = f"({'En este dispositivo' if mode == 'local' else 'En la nube'})"
        self._silent_refresh = False
        refresh = getattr(self, "refresh", None)
        if refresh and mode not in self._auto_requested_modes:
            self._auto_requested_modes.add(mode)
            self._silent_refresh = True
            refresh()

    @property
    def db_client(self):
        return App.get_running_app().database_client

    def go(self, screen):
        App.get_running_app().screen_manager.current = screen

    def back_to_menu(self, *_):
        App.get_running_app().screen_manager.current = "menu"

    def clear_body(self):
        self.body.clear_widgets()

    def status_text(self, text, error=False):
        self.status.text = ""
        self.status.color = ERROR if error else MUTED
        if text:
            if getattr(self, "_silent_refresh", False):
                self._silent_refresh = False
                return
            App.get_running_app().notify(text, error)

    def load_async(self, operation, on_success, success_message="", error_message="No se pudo cargar la información."):
        if self._async_loading:
            return
        self._async_loading = True
        request_mode = App.get_running_app().current_database
        self._auto_requested_modes.add(request_mode)
        self.status_text("")
        self.loading_row.height = dp(34)
        self.loading_row.opacity = 1
        self.loading_row.disabled = False
        self.loading_indicator.start()

        def worker():
            try:
                result = operation()
            except Exception:
                Clock.schedule_once(lambda _dt: self._async_error(error_message), 0)
            else:
                Clock.schedule_once(
                    lambda _dt: self._async_success(result, on_success, success_message, request_mode), 0,
                )

        Thread(target=worker, daemon=True).start()

    def _finish_loading(self):
        self._async_loading = False
        self.loading_indicator.stop()
        self.loading_row.height = 0
        self.loading_row.opacity = 0
        self.loading_row.disabled = True

    def _async_success(self, result, on_success, message, request_mode):
        self._finish_loading()
        if request_mode != App.get_running_app().current_database:
            return
        on_success(result)
        self._loaded_modes.add(request_mode)
        if message:
            self.status_text(message)

    def mark_loaded(self, mode=None):
        mode = mode or App.get_running_app().current_database
        self._loaded_modes.add(mode)
        self._auto_requested_modes.add(mode)

    def _async_error(self, message):
        self._finish_loading()
        self.status_text(message, True)


class InventoryScreen(BaseFeatureScreen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.setup("Inventario")
        self.search = make_field("Buscar por nombre")
        self.category_filter = CompactSelect(text="Todas las categorías", values=("Todas las categorías", *CATEGORIES),
                                       size_hint_y=None, height=dp(48))
        self.body.add_widget(self.search)
        self.body.add_widget(self.category_filter)
        actions = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(6))
        actions.add_widget(make_button("Buscar", self.refresh, height=42))
        actions.add_widget(make_button("Nuevo producto", self.new_product, height=42))
        self.body.add_widget(actions)
        self.selection = CompactSelect(text="Selecciona un producto", values=(), emphasized=True,
                                       size_hint_y=None, height=dp(48))
        self.body.add_widget(self.selection)
        row = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(6))
        row.add_widget(make_button("Editar", self.edit_selected, secondary=True, height=42))
        row.add_widget(make_button("Eliminar", self.delete_selected, secondary=True, height=42))
        self.body.add_widget(row)
        self.products_container = BoxLayout(orientation="vertical", spacing=dp(6), size_hint_y=None)
        self.products_container.bind(minimum_height=self.products_container.setter("height"))
        self.body.add_widget(self.products_container)
        self.products = []

    def on_pre_enter(self, *_):
        if (App.get_running_app().current_database == "cloud"
                and "cloud" not in self._auto_requested_modes):
            self.category_filter.text = "Todas las categorías"
        super().on_pre_enter()

    def refresh(self, *_):
        if App.get_running_app().current_database == "cloud":
            self.load_async(
                lambda: self.db_client.list_products(self.search.text.strip(), ""),
                self._render_products,
                success_message="Inventario actualizado.",
                error_message="No se pudo cargar el inventario. Revisa tu conexión e inténtalo nuevamente.",
            )
            return
        try:
            category = self.category_filter.text
            self.products = self.db_client.list_products(self.search.text.strip(), "" if category == "Todas las categorías" else category)
            self._render_products(self.products)
            self.mark_loaded()
            self.status_text(f"{len(self.products)} productos")
        except RuntimeError as error:
            self.status_text(str(error), True)

    def _render_products(self, products):
        self.products = products
        labels = [f"{p['id']} - {p['nombre']}" for p in self.products]
        self._selected_by_label = dict(zip(labels, self.products))
        current = self.selection.text
        self.selection.values = labels
        self.selection.text = current if current in labels else (labels[0] if labels else "Sin productos")
        self.products_container.clear_widgets()
        for product in self.products:
            text = (f"{product['nombre']} - {product['categoria']}\n"
                    f"{product.get('material','Sin especificar')} - Talla {product.get('talla','Única')}\n"
                    f"Precio {money(product['precio'])} - Stock {product['stock']}")
            self.products_container.add_widget(self._product_card(text, product))

    @staticmethod
    def _product_card(text, product):
        card = Button(text=text, size_hint_y=None, height=dp(86), background_normal="",
                      background_color=CARD, color=TEXT, halign="left", valign="middle",
                      padding=(dp(14), dp(8)), font_size="13sp")
        card.text_size = (Window.width-dp(60), None)
        return card

    def selected_product(self):
        return getattr(self, "_selected_by_label", {}).get(self.selection.text)

    def new_product(self, *_):
        screen = App.get_running_app().screen_manager.get_screen("product")
        screen.load(None)
        self.go("product")

    def edit_selected(self, *_):
        product = self.selected_product()
        if not product:
            self.status_text("Selecciona un producto para editar.", True)
            return
        screen = App.get_running_app().screen_manager.get_screen("product")
        screen.load(product)
        self.go("product")

    def delete_selected(self, *_):
        product = self.selected_product()
        if not product:
            self.status_text("Selecciona un producto para eliminar.", True)
            return
        self.confirm_delete(product)

    def confirm_delete(self, product):
        content = BoxLayout(orientation="vertical", padding=dp(14), spacing=dp(10))
        message = Label(
            text=f"¿Eliminar {product['nombre']} del inventario?", color=TEXT,
            font_size="14sp", halign="center", valign="middle",
            size_hint_y=None, text_size=(Window.width*.72, None),
        )
        message.bind(
            width=lambda widget, width: setattr(
                widget, "text_size", (max(width, dp(1)), None),
            ),
            texture_size=lambda widget, size: setattr(
                widget, "height", max(size[1] + dp(8), dp(38)),
            ),
        )
        content.add_widget(message)
        actions = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(8))
        content.size_hint_y = None
        content.bind(minimum_height=content.setter("height"))
        popup = styled_popup("Confirmar eliminación", content, size_hint=(.84, None),
                             height=dp(190), auto_dismiss=False)
        actions.add_widget(make_button("Cancelar", lambda *_: popup.dismiss(), secondary=True))
        actions.add_widget(make_button("Eliminar", lambda *_: self._delete(product, popup)))
        content.add_widget(actions)
        content.bind(
            height=lambda _widget, height: setattr(
                popup, "height", min(Window.height * .7, max(dp(190), height + dp(100))),
            ),
        )
        popup.open()

    def _delete(self, product, popup):
        popup.dismiss()
        try:
            self.db_client.delete_product(product["id"])
            self.status_text("Producto eliminado.")
            self.refresh()
        except RuntimeError as error:
            self.status_text(str(error), True)


class ProductScreen(BaseFeatureScreen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.setup("Producto")
        self.fields = {}
        for key, hint, value in (("nombre", "Nombre", ""), ("categoria", "Categoría", "Anillo"),
                                 ("material", "Material", "Sin especificar"), ("talla", "Talla", "Única"),
                                 ("precio", "Precio", ""), ("stock", "Stock", "")):
            control = CompactSelect(text=value, values=CATEGORIES, size_hint_y=None, height=dp(48)) if key == "categoria" else make_field(hint, value, "int" if key == "stock" else None)
            self.fields[key] = control
            self.body.add_widget(control)
        self.body.add_widget(make_button("Guardar producto", self.save, width=190, centered=True))
        self.product_id = None

    def load(self, product=None):
        self.product_id = product.get("id") if product else None
        for key, control in self.fields.items():
            control.text = str(product.get(key, "") if product else ("Anillo" if key == "categoria" else ""))
        self.status_text("Edita los campos y guarda los cambios." if product else "Completa los datos del nuevo producto.")

    def save(self, *_):
        try:
            payload = {key: control.text.strip() for key, control in self.fields.items()}
            payload["precio"] = str(Decimal(payload["precio"]))
            payload["stock"] = int(payload["stock"])
            if self.product_id:
                self.db_client.update_product(self.product_id, payload)
            else:
                self.db_client.create_product(payload)
            inventory = App.get_running_app().screen_manager.get_screen("inventory")
            inventory.search.text = ""
            inventory.category_filter.text = "Todas las categorías"
            self.go("inventory")
            inventory.refresh()
            inventory.status_text("Producto guardado. Inventario actualizado.")
        except (ValueError, RuntimeError) as error:
            self.status_text(str(error), True)


class SalesScreen(BaseFeatureScreen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.setup("Ventas")
        self.mode_row = GridLayout(cols=2, size_hint_y=None, height=dp(46), spacing=dp(8))
        self.register_mode_button = make_button("Registrar venta", self.show_register_mode,
                                                height=42, font_size="12sp")
        self.history_mode_button = make_button("Historial y pagos", self.show_history_mode,
                                               secondary=True, height=42, font_size="12sp")
        self.mode_row.add_widget(self.register_mode_button)
        self.mode_row.add_widget(self.history_mode_button)
        self.body.add_widget(self.mode_row)
        self.mode_content = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(6))
        self.mode_content.bind(minimum_height=self.mode_content.setter("height"))
        self.body.add_widget(self.mode_content)

        self.register_view = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(6))
        self.register_view.bind(minimum_height=self.register_view.setter("height"))
        self.product_select = CompactSelect(text="Selecciona un producto", values=(), emphasized=True,
                                            size_hint_y=None, height=dp(48))
        self.register_view.add_widget(self.product_select)
        self.quantity = make_field("Cantidad", "1", "int")
        self.recipient = CompactSelect(text="Mujer", values=("Mujer", "Hombre"), size_hint_y=None, height=dp(48))
        item_row = GridLayout(cols=2, size_hint_y=None, height=dp(68), spacing=dp(8))
        quantity_column = BoxLayout(orientation="vertical", spacing=dp(2))
        quantity_label = Label(text="Cantidad", color=MUTED, font_size="11sp",
                               size_hint_y=None, height=dp(18), halign="left", valign="middle")
        quantity_label.bind(size=lambda widget, _size: setattr(widget, "text_size", widget.size))
        quantity_column.add_widget(quantity_label)
        quantity_column.add_widget(self.quantity)
        recipient_column = BoxLayout(orientation="vertical", spacing=dp(2))
        recipient_label = Label(text="Destinatario", color=MUTED, font_size="11sp",
                                size_hint_y=None, height=dp(18), halign="left", valign="middle")
        recipient_label.bind(size=lambda widget, _size: setattr(widget, "text_size", widget.size))
        recipient_column.add_widget(recipient_label)
        recipient_column.add_widget(self.recipient)
        item_row.add_widget(quantity_column)
        item_row.add_widget(recipient_column)
        self.register_view.add_widget(item_row)
        self.register_view.add_widget(make_button("Agregar al carrito", self.add_cart_item, height=40))
        self.cart_container = BoxLayout(
            orientation="vertical", size_hint_y=None, spacing=dp(4),
        )
        self.cart_container.bind(minimum_height=self.cart_container.setter("height"))
        self.register_view.add_widget(self.cart_container)
        self.register_view.add_widget(make_button("Actualizar productos", self.refresh, secondary=True,
                                                  height=36, width=180, centered=True, font_size="12sp"))
        self.payment_type = SelectHeader(
            text="Pago completo", surface_color=SELECTED_FIELD_BG, label_color=TITLE,
            size_hint_y=None, height=dp(48),
        )
        self.payment_type.bind(on_release=self._open_payment_type_options)
        self.payment_type.bind(text=self.toggle_installments)
        self.register_view.add_widget(self.payment_type)
        self.plan_fields = BoxLayout(orientation="vertical", size_hint_y=None, height=0,
                                     opacity=0, disabled=True, spacing=dp(5))
        self.installment_count = make_field("Número de cuotas (2 a 120)", "3", "int")
        self.frequency = CompactSelect(text="Mensual", values=("Semanal", "Quincenal", "Mensual"), size_hint_y=None, height=dp(48))
        self.due_date = make_field("Primer vencimiento (AAAA-MM-DD)", date.today().isoformat())
        payment_date_row = GridLayout(cols=2, size_hint_y=None, height=dp(48), spacing=dp(8))
        payment_date_row.add_widget(self.frequency)
        payment_date_row.add_widget(self.due_date)
        self.payment_date_row = payment_date_row
        self.frequency.bind(height=self._sync_installment_layout)
        self.plan_fields.add_widget(self.installment_count)
        self.plan_fields.add_widget(payment_date_row)
        self.register_view.add_widget(self.plan_fields)
        self.register_view.add_widget(make_button("Confirmar venta", self.complete_sale, height=42))

        self.history_view = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(6))
        self.history_view.bind(minimum_height=self.history_view.setter("height"))
        self.history_view.add_widget(make_button("Actualizar historial", self.refresh, secondary=True,
                                                 height=36, width=180, centered=True, font_size="12sp"))
        self.sale_select = CompactSelect(text="Selecciona una boleta", values=(), emphasized=True,
                                         size_hint_y=None, height=dp(48))
        self.sale_select.bind(text=self._update_sale_payment_summary)
        self.history_view.add_widget(self.sale_select)
        self.sale_payment_summary = Label(
            text="Selecciona una venta para ver su forma de pago.", color=MUTED,
            font_size="13sp", size_hint_y=None, height=dp(24), halign="left", valign="middle",
        )
        self.sale_payment_summary.bind(
            size=lambda widget, _size: setattr(widget, "text_size", widget.size),
        )
        self.history_view.add_widget(self.sale_payment_summary)
        self.sale_action_row = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(6))
        self.sale_action_row.add_widget(make_button("Ver boleta", self.show_receipt, secondary=True, height=42))
        self.sale_action_row.add_widget(make_button("Anular venta", self.cancel_sale, secondary=True, height=42))
        self.history_view.add_widget(self.sale_action_row)
        self.history_view.add_widget(make_button("Consultar plan de cuotas", self.load_payment_plan,
                                                 secondary=True, height=40))
        self.payment_summary = add_wrapped_label(self.history_view, "Selecciona una venta para ver sus pagos.",
                                                 12, MUTED)
        payment_row = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(6))
        self.payment_number = make_field("N° cuota", input_filter="int")
        self.payment_amount = make_field("Monto del abono")
        payment_row.add_widget(self.payment_number)
        payment_row.add_widget(self.payment_amount)
        self.history_view.add_widget(payment_row)
        self.history_view.add_widget(make_button("Registrar abono", self.add_payment, height=40))
        self.cart = {}
        self.cart_products = {}
        self._render_cart()
        self.products = []
        self.sales = []
        self.available = {}
        self.sale_by_label = {}
        self.show_register_mode()
        self.toggle_installments()

    def show_register_mode(self, *_):
        self.register_mode_button.surface_color = BUTTON_PRIMARY
        self.register_mode_button._update_surface()
        self.history_mode_button.surface_color = BUTTON_SECONDARY
        self.history_mode_button._update_surface()
        self.mode_content.clear_widgets()
        self.mode_content.add_widget(self.register_view)

    def show_history_mode(self, *_):
        self.register_mode_button.surface_color = BUTTON_SECONDARY
        self.register_mode_button._update_surface()
        self.history_mode_button.surface_color = BUTTON_PRIMARY
        self.history_mode_button._update_surface()
        self.mode_content.clear_widgets()
        self.mode_content.add_widget(self.history_view)

    def toggle_installments(self, *_):
        enabled = self.payment_type.text == "En cuotas"
        if enabled:
            if not self.plan_fields.children:
                self.plan_fields.add_widget(self.installment_count)
                self.plan_fields.add_widget(self.payment_date_row)
            self.plan_fields.disabled = False
            self.plan_fields.opacity = 1
            self._sync_installment_layout()
        else:
            self.plan_fields.clear_widgets()
            self.plan_fields.height = 0
            self.plan_fields.opacity = 0
            self.plan_fields.disabled = True

    def _open_payment_type_options(self, *_):
        content = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(8))
        content.bind(minimum_height=content.setter("height"))
        heading = Label(
            text="Forma de pago", color=TITLE, bold=True, font_size="18sp",
            size_hint_y=None, height=dp(34), halign="left", valign="middle",
        )
        heading.bind(
            size=lambda widget, _size: setattr(
                widget, "text_size", (max(widget.width, dp(1)), widget.height),
            ),
        )
        content.add_widget(heading)
        for option in ("Pago completo", "En cuotas"):
            content.add_widget(make_button(
                option,
                lambda *_args, value=option: self._select_payment_type(value, popup),
                height=46,
            ))
        popup = styled_popup("", content, size_hint=(.84, None), height=dp(220))
        popup.open()

    def _select_payment_type(self, value, popup):
        self.payment_type.text = value
        popup.dismiss()

    def _sync_installment_layout(self, *_):
        if not hasattr(self, "payment_date_row"):
            return
        row_height = max(dp(48), self.frequency.height, self.due_date.height)
        self.payment_date_row.height = row_height
        if self.payment_type.text == "En cuotas":
            self.plan_fields.height = (
                self.installment_count.height + row_height + self.plan_fields.spacing
            )

    def refresh(self, *_):
        if App.get_running_app().current_database == "cloud":
            self.load_async(
                self._fetch_sales_data,
                self._render_sales_data,
                success_message="Ventas actualizadas.",
                error_message="No se pudieron cargar las ventas. Revisa tu conexión e inténtalo nuevamente.",
            )
            return
        try:
            self._render_sales_data(self._fetch_sales_data())
            self.mark_loaded()
            self.status_text(f"{len(self.sales)} ventas registradas")
        except RuntimeError as error:
            self.status_text(str(error), True)

    def _fetch_sales_data(self):
        return self.db_client.list_products(), self.db_client.list_sales()

    def _render_sales_data(self, result):
        self.products, self.sales = result
        self.available = {f"{p['id']} - {p['nombre']} - stock {p['stock']}": p
                          for p in self.products if int(p.get("stock", 0)) > 0}
        self.product_select.values = tuple(self.available)
        self.product_select.text = next(iter(self.available), "Sin productos con stock")
        self.sale_by_label = {f"Boleta #{sale['id']} - {money(sale['total'])}": sale for sale in self.sales}
        labels = tuple(self.sale_by_label)
        self.sale_select.values = labels
        if self.sale_select.text not in labels:
            self.sale_select.text = labels[0] if labels else "Sin ventas registradas"
        self._update_sale_payment_summary()

    def _update_sale_payment_summary(self, *_):
        sale = self.selected_sale()
        if not sale:
            self.sale_payment_summary.text = "Selecciona una venta para ver su forma de pago."
            return
        plan = sale.get("payment_plan")
        payment_status = self._sale_payment_status(sale, plan)
        if not plan:
            self.sale_payment_summary.text = (
                f"Forma de pago: pago completo.\nEstado de la venta: {payment_status}."
            )
            return
        count = len(plan.get("cuotas", [])) or int(plan.get("cantidad_cuotas", 0))
        frequency = str(plan.get("frecuencia", "")).strip().lower()
        frequency = {
            "semanal": "semanales", "quincenal": "quincenales", "mensual": "mensuales",
        }.get(frequency, frequency)
        self.sale_payment_summary.text = (
            f"Forma de pago: {count} cuotas {frequency}.\n"
            f"Estado de la venta: {payment_status}."
        )

    @staticmethod
    def _sale_payment_status(sale, plan):
        if sale.get("anulada"):
            return "Anulada"
        if not plan:
            return "Pagada (pago completo)"
        balance = Decimal(str(plan.get("saldo_pendiente", 0)))
        return "Pagada" if balance <= 0 else "Pendiente"

    def add_cart_item(self, *_):
        product = self.available.get(self.product_select.text)
        try:
            quantity = int(self.quantity.text)
            if not product or quantity < 1:
                raise ValueError("Selecciona un producto y una cantidad válida.")
            key = (product["id"], self.recipient.text)
            already = sum(value for (pid, _recipient), value in self.cart.items() if pid == product["id"])
            if already + quantity > int(product["stock"]):
                raise ValueError(f"Stock insuficiente. Disponible: {product['stock']}.")
            self.cart[key] = self.cart.get(key, 0) + quantity
            self.cart_products[key] = product
            self._render_cart()
            self.quantity.text = "1"
            self.status_text("Producto agregado al carrito.")
        except (ValueError, StopIteration) as error:
            self.status_text(str(error), True)

    def _render_cart(self):
        self.cart_container.clear_widgets()
        if not self.cart:
            add_wrapped_label(self.cart_container, "Carrito vacío", 12, TEXT)
            return

        total = Decimal("0")
        for (product_id, recipient), quantity in self.cart.items():
            key = (product_id, recipient)
            item = next(
                (p for p in self.products if p["id"] == product_id),
                self.cart_products.get(key),
            )
            if item is None:
                continue
            price = Decimal(str(item["precio"]))
            subtotal = price * quantity
            total += subtotal
            row = BoxLayout(orientation="horizontal", size_hint_y=None, spacing=dp(5))
            description = Label(
                text=(f"{item['nombre']} - {recipient}: {quantity} × "
                      f"{money(price)} = {money(subtotal)}"),
                color=TEXT, font_size="12sp", halign="left", valign="middle",
                size_hint_y=None, padding=(dp(6), dp(4)),
            )
            description.bind(
                width=lambda widget, width: setattr(
                    widget, "text_size", (max(width - dp(8), dp(1)), None),
                ),
                texture_size=lambda widget, size: setattr(
                    widget, "height", max(size[1] + dp(8), dp(34)),
                ),
            )
            remove_button = make_button(
                "×", lambda *_args, key=(product_id, recipient): self.remove_cart_item(key),
                secondary=True, height=34, width=38, font_size="18sp",
            )
            row.add_widget(description)
            row.add_widget(remove_button)
            row.height = max(description.height, remove_button.height)
            description.bind(height=lambda widget, height: setattr(
                row, "height", max(height, remove_button.height),
            ))
            self.cart_container.add_widget(row)

        add_wrapped_label(self.cart_container, f"Total: {money(total)}", 12, TEXT, bold=True)

    def remove_cart_item(self, key):
        if key not in self.cart:
            return
        del self.cart[key]
        self.cart_products.pop(key, None)
        self._render_cart()
        self.status_text("Producto quitado del carrito.")

    def complete_sale(self, *_):
        if not self.cart:
            self.status_text("Agrega productos al carrito antes de confirmar.", True)
            return
        plan = None
        try:
            if self.payment_type.text == "En cuotas":
                plan = {"cantidad_cuotas": int(self.installment_count.text),
                        "frecuencia": self.frequency.text, "primer_vencimiento": self.due_date.text}
            self.db_client.create_sale([
                {"product_id": pid, "quantity": count, "genero_destino": recipient}
                for (pid, recipient), count in self.cart.items()
            ], plan)
            self.cart.clear()
            self.cart_products.clear()
            self._render_cart()
            self.refresh()
            App.get_running_app().screen_manager.get_screen("inventory").refresh()
            self.status_text("Venta registrada y stock actualizado.")
        except (ValueError, RuntimeError) as error:
            self.status_text(str(error), True)

    def selected_sale(self):
        return getattr(self, "sale_by_label", {}).get(self.sale_select.text)

    def show_receipt(self, *_):
        sale = self.selected_sale()
        if not sale:
            self.status_text("Selecciona una boleta.", True)
            return
        lines = [f"Boleta #{sale['id']}", f"Fecha: {sale.get('fecha', 'N/D')}",
                 f"Estado: {'Anulada' if sale.get('anulada') else 'Vigente'}", ""]
        for item in sale.get("items", []):
            lines.append(f"{item.get('nombre_producto')} - {item.get('cantidad')} × "
                         f"{money(item.get('precio_unitario'))} = {money(item.get('subtotal'))}")
        lines.append(f"\nTotal: {money(sale.get('total'))}")
        self.show_message("Detalle de boleta", "\n".join(lines))

    def cancel_sale(self, *_):
        sale = self.selected_sale()
        if not sale:
            self.status_text("Selecciona una boleta para anular.", True)
            return
        if sale.get("anulada"):
            self.status_text("Esta boleta ya está anulada.", True)
            return
        try:
            self.db_client.cancel_sale(int(sale["id"]))
            self.status_text("Venta anulada y stock devuelto al inventario.")
            self.refresh()
            App.get_running_app().screen_manager.get_screen("inventory").refresh()
        except RuntimeError as error:
            self.status_text(str(error), True)

    def load_payment_plan(self, *_):
        sale = self.selected_sale()
        if not sale:
            self.status_text("Selecciona una boleta.", True)
            return
        try:
            plan = self.db_client.get_payment_plan(int(sale["id"]))
            if not plan:
                self.payment_summary.text = (
                    "Esta venta no tiene un plan de cuotas.\n"
                    f"Estado de la venta: {self._sale_payment_status(sale, plan)}."
                )
                return
            lines = [
                f"Plan {plan['frecuencia']} - Total {money(plan['monto_total'])}",
                f"Estado de la venta: {self._sale_payment_status(sale, plan)}",
            ]
            for installment in plan.get("cuotas", []):
                lines.append(f"Cuota {installment['numero']} - vence {installment['fecha_vencimiento']} - "
                             f"{installment['estado']} - saldo {money(installment['saldo'])}")
            lines.append(f"Pagado: {money(plan['total_pagado'])} - Pendiente: {money(plan['saldo_pendiente'])}")
            self.payment_summary.text = "\n".join(lines)
            self.status_text("Plan de pago cargado.")
        except RuntimeError as error:
            self.status_text(str(error), True)

    def add_payment(self, *_):
        sale = self.selected_sale()
        try:
            if not sale:
                raise ValueError("Selecciona una boleta.")
            self.db_client.add_payment(int(sale["id"]), int(self.payment_number.text), self.payment_amount.text)
            self.status_text("Abono registrado.")
            self.load_payment_plan()
            self.refresh()
        except (ValueError, RuntimeError) as error:
            self.status_text(str(error), True)

    @staticmethod
    def show_message(title, text):
        content = BoxLayout(orientation="vertical", padding=dp(14), spacing=dp(10))
        scroll = ScrollView(do_scroll_x=False, do_scroll_y=True)
        label = Label(
            text=text, color=TEXT, halign="left", valign="top",
            size_hint=(1, None), padding=(dp(4), dp(4)),
        )
        label.bind(
            size=lambda obj, _size: setattr(obj, "text_size", (max(obj.width-dp(8), 1), None)),
            texture_size=lambda obj, size: setattr(obj, "height", max(size[1]+dp(8), dp(30))),
        )
        scroll.add_widget(label)
        content.add_widget(scroll)
        popup = styled_popup(title, content, size_hint=(.94, .75))
        content.add_widget(make_button("Cerrar", lambda *_: popup.dismiss(), width=140, centered=True))
        popup.open()


class CalendarDayButton(Button):
    def __init__(self, day, value, on_select, selected=False, has_sales=False, **kwargs):
        super().__init__(
            text=str(day), size_hint_y=None, height=dp(34),
            background_normal="", background_down="", background_color=(0, 0, 0, 0),
            color=(1, 1, 1, 1) if selected else TEXT, bold=selected, font_size="13sp",
            halign="center", valign="middle", **kwargs,
        )
        self._fill = TITLE if selected else (ICON_BG if has_sales else CARD)
        with self.canvas.before:
            self._tint = Color(*self._fill)
            self._surface = RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(7)])
        if has_sales and not selected:
            with self.canvas.after:
                Color(*TITLE)
                self._marker = Ellipse(pos=self.pos, size=(dp(4), dp(4)))
        self.bind(pos=self._sync_surface, size=self._sync_surface)
        self.bind(on_release=lambda *_: on_select(value))
        self._sync_surface()

    def _sync_surface(self, *_):
        self._surface.pos = self.pos
        self._surface.size = self.size
        if hasattr(self, "_marker"):
            self._marker.pos = (self.center_x-dp(2), self.y+dp(3))


class MonthCalendar(BoxLayout):
    WEEKDAYS = ("Lu", "Ma", "Mi", "Ju", "Vi", "Sa", "Do")

    def __init__(self, selected_date, on_select, sales_dates=(), **kwargs):
        super().__init__(orientation="vertical", size_hint_y=None, spacing=dp(5), **kwargs)
        self.selected_date = selected_date
        self.month_date = selected_date.replace(day=1)
        self.on_select = on_select
        self.sales_dates = set(sales_dates)
        self.month_header = BoxLayout(size_hint_y=None, height=dp(38), spacing=dp(8))
        self.month_header.add_widget(make_button("Anterior", self.previous_month, secondary=True,
                                                  width=76, height=34, font_size="11sp"))
        self.month_title = Label(color=TITLE, bold=True, font_size="15sp", halign="center")
        self.month_header.add_widget(self.month_title)
        self.month_header.add_widget(make_button("Siguiente", self.next_month, secondary=True,
                                                  width=82, height=34, font_size="11sp"))
        self.add_widget(self.month_header)
        weekdays = GridLayout(cols=7, size_hint_y=None, height=dp(22), spacing=dp(3))
        for name in self.WEEKDAYS:
            weekdays.add_widget(Label(text=name, color=MUTED, bold=True, font_size="11sp"))
        self.add_widget(weekdays)
        self.days_grid = GridLayout(cols=7, size_hint_y=None, spacing=dp(3))
        self.days_grid.height = dp(6*34 + 5*3)
        self.add_widget(self.days_grid)
        self.bind(minimum_height=self.setter("height"))
        self._draw_month()

    def _draw_month(self):
        self.month_title.text = f"{MONTHS[self.month_date.month-1]} {self.month_date.year}"
        self.days_grid.clear_widgets()
        first_weekday, days_in_month = calendar.monthrange(self.month_date.year, self.month_date.month)
        for _ in range(first_weekday):
            self.days_grid.add_widget(Widget(size_hint_y=None, height=dp(34)))
        for number in range(1, days_in_month + 1):
            value = date(self.month_date.year, self.month_date.month, number)
            self.days_grid.add_widget(CalendarDayButton(
                number, value, self.on_select, selected=value == self.selected_date,
                has_sales=value in self.sales_dates,
            ))
        used = first_weekday + days_in_month
        for _ in range(42-used):
            self.days_grid.add_widget(Widget(size_hint_y=None, height=dp(34)))

    def set_selected(self, value, move_to_month=True):
        self.selected_date = value
        if move_to_month:
            self.month_date = value.replace(day=1)
        self._draw_month()

    def set_sales_dates(self, values):
        self.sales_dates = set(values)
        self._draw_month()

    def previous_month(self, *_):
        self.month_date = (self.month_date - timedelta(days=1)).replace(day=1)
        self._draw_month()

    def next_month(self, *_):
        year, month = self.month_date.year, self.month_date.month
        self.month_date = date(year + (month == 12), 1 if month == 12 else month + 1, 1)
        self._draw_month()


class CalendarSaleCard(BoxLayout):
    def __init__(self, sale, **kwargs):
        super().__init__(
            size_hint_y=None, height=dp(58), padding=(dp(12), dp(7)), spacing=dp(8),
            **kwargs,
        )
        with self.canvas.before:
            Color(*CARD)
            self._background = RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(9)])
        self.bind(pos=self._sync_background, size=self._sync_background)
        stamp = parse_datetime(sale.get("fecha"))
        left = BoxLayout(orientation="vertical", spacing=dp(2))
        left.add_widget(Label(
            text=f"Boleta #{sale.get('id', '')}", color=TITLE, bold=True,
            halign="left", valign="middle", font_size="13sp",
        ))
        left.add_widget(Label(
            text=stamp.strftime("%H:%M") if stamp else "",
            color=MUTED, halign="left", valign="middle", font_size="11sp",
        ))
        right = BoxLayout(orientation="vertical", spacing=dp(2), size_hint_x=None, width=dp(108))
        right.add_widget(Label(text=money(sale.get("total", 0)), color=TEXT, bold=True,
                               halign="right", valign="middle", font_size="13sp"))
        right.add_widget(Label(text="Anulada" if sale.get("anulada") else "Vigente",
                               color=ERROR if sale.get("anulada") else MUTED,
                               halign="right", valign="middle", font_size="11sp"))
        self.add_widget(left)
        self.add_widget(right)

    def _sync_background(self, *_):
        self._background.pos = self.pos
        self._background.size = self.size


class CalendarScreen(BaseFeatureScreen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.setup("Calendario de ventas")
        today = date.today()
        self.sales = []
        self.sales_loaded = False
        self.selected_date = today
        self.range_start = today.replace(day=1)
        self.range_end = today
        self.range_target = "start"

        mode_row = GridLayout(cols=2, size_hint_y=None, height=dp(48), spacing=dp(8))
        self.calendar_mode_button = make_button("Ver calendario", self.show_calendar_mode, height=42, font_size="12sp")
        self.range_mode_button = make_button("Buscar por rango de fechas", self.show_range_mode,
                                             secondary=True, height=42, font_size="11sp")
        mode_row.add_widget(self.calendar_mode_button)
        mode_row.add_widget(self.range_mode_button)
        self.body.add_widget(mode_row)

        self.loading_row = BoxLayout(size_hint_y=None, height=0, opacity=0, disabled=True,
                                     spacing=dp(8), padding=(dp(4), 0))
        self.loading_indicator = LoadingIndicator()
        self.loading_row.add_widget(self.loading_indicator)
        self.loading_row.add_widget(Label(text="Cargando información", color=MUTED, font_size="13sp"))
        self.body.add_widget(self.loading_row)

        self.mode_content = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(8))
        self.mode_content.bind(minimum_height=self.mode_content.setter("height"))
        self.body.add_widget(self.mode_content)

        self.calendar_view = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(8))
        self.calendar_view.bind(minimum_height=self.calendar_view.setter("height"))
        self.month_calendar = MonthCalendar(today, self.select_calendar_day)
        self.calendar_view.add_widget(self.month_calendar)
        self.calendar_view.add_widget(make_button(
            "Actualizar ventas", self.refresh, secondary=True, height=36, width=170,
            centered=True, font_size="12sp",
        ))
        self.day_summary = add_wrapped_label(
            self.calendar_view, "Elige un día para ver sus ventas.", 14, TITLE, True,
        )
        self.day_results = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(6))
        self.day_results.bind(minimum_height=self.day_results.setter("height"))
        self.calendar_view.add_widget(self.day_results)

        self.range_view = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(8))
        self.range_view.bind(minimum_height=self.range_view.setter("height"))
        range_fields = GridLayout(cols=2, size_hint_y=None, height=dp(70), spacing=dp(10))
        start_box = BoxLayout(orientation="vertical", spacing=dp(3))
        start_box.add_widget(Label(text="Desde", color=MUTED, bold=True, font_size="12sp",
                                   size_hint_y=None, height=dp(18), halign="left"))
        self.start_button = make_button(self._format_date(self.range_start),
                                        lambda *_: self.open_range_picker("start"),
                                        secondary=True, height=44, font_size="12sp")
        start_box.add_widget(self.start_button)
        end_box = BoxLayout(orientation="vertical", spacing=dp(3))
        end_box.add_widget(Label(text="Hasta", color=MUTED, bold=True, font_size="12sp",
                                 size_hint_y=None, height=dp(18), halign="left"))
        self.end_button = make_button(self._format_date(self.range_end),
                                      lambda *_: self.open_range_picker("end"),
                                      secondary=True, height=44, font_size="12sp")
        end_box.add_widget(self.end_button)
        range_fields.add_widget(start_box)
        range_fields.add_widget(end_box)
        self.range_view.add_widget(range_fields)
        self.range_picker_holder = BoxLayout(size_hint_y=None, height=0, opacity=0, disabled=True)
        self.range_picker_scroll = ScrollView(size_hint_y=None, height=0, do_scroll_x=False)
        self.range_picker = MonthCalendar(self.range_start, self.select_range_date)
        self.range_picker_scroll.add_widget(self.range_picker)
        self.range_picker_holder.add_widget(self.range_picker_scroll)
        self.range_view.add_widget(self.range_picker_holder)
        self.range_view.add_widget(make_button(
            "Actualizar ventas", self.refresh, secondary=True, height=36, width=170,
            centered=True, font_size="12sp",
        ))
        self.range_search_button = make_button(
            "Buscar ventas", self.search_range, width=170, centered=True,
        )
        self.range_search_button.disabled = True
        self.range_view.add_widget(self.range_search_button)
        self.range_summary = add_wrapped_label(self.range_view, "Elige las fechas para consultar las ventas.",
                                               13, MUTED)
        self.range_results = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(6))
        self.range_results.bind(minimum_height=self.range_results.setter("height"))
        self.range_view.add_widget(self.range_results)

        self.current_mode = "calendar"
        self.show_calendar_mode()

    def on_pre_enter(self, *_):
        today = date.today()
        self.selected_date = today
        self.month_calendar.set_selected(today)
        self.range_start = today.replace(day=1)
        self.range_end = today
        self.start_button.text = self._format_date(self.range_start)
        self.end_button.text = self._format_date(self.range_end)
        self.range_picker.set_selected(self.range_start)
        self.range_summary.text = "Elige las fechas para consultar las ventas."
        self.show_calendar_mode()
        self.select_calendar_day(today)
        super().on_pre_enter()

    @staticmethod
    def _format_date(value):
        return value.strftime("%d/%m/%Y")

    def show_calendar_mode(self, *_):
        self.current_mode = "calendar"
        if self.range_picker_holder.height > 0:
            self.close_range_picker()
        self.calendar_mode_button.surface_color = BUTTON_PRIMARY
        self.calendar_mode_button._update_surface()
        self.range_mode_button.surface_color = BUTTON_SECONDARY
        self.range_mode_button._update_surface()
        self.mode_content.clear_widgets()
        self.mode_content.add_widget(self.calendar_view)

    def show_range_mode(self, *_):
        self.current_mode = "range"
        self.calendar_mode_button.surface_color = BUTTON_SECONDARY
        self.calendar_mode_button._update_surface()
        self.range_mode_button.surface_color = BUTTON_PRIMARY
        self.range_mode_button._update_surface()
        self.mode_content.clear_widgets()
        self.mode_content.add_widget(self.range_view)

    def refresh(self, *_):
        self.sales_loaded = False
        self._request_mode = App.get_running_app().current_database
        self._auto_requested_modes.add(self._request_mode)
        self._set_loading(True)
        self.month_calendar.disabled = True
        Thread(target=self._load_sales, daemon=True).start()

    def _set_loading(self, active):
        self.loading_row.height = dp(34) if active else 0
        self.loading_row.opacity = 1 if active else 0
        self.loading_row.disabled = not active
        if active:
            self.loading_indicator.start()
        else:
            self.loading_indicator.stop()

    def _load_sales(self):
        try:
            sales = self.db_client.list_sales()
            Clock.schedule_once(lambda _dt: self._sales_loaded(sales), 0)
        except Exception:
            Clock.schedule_once(lambda _dt: self._sales_failed(), 0)

    def _sales_loaded(self, sales):
        if self._request_mode != App.get_running_app().current_database:
            self._set_loading(False)
            return
        self._silent_refresh = False
        self.sales = sales
        self.sales_loaded = True
        self.mark_loaded(self._request_mode)
        self._set_loading(False)
        self.month_calendar.disabled = False
        self.range_search_button.disabled = False
        sales_dates = {
            stamp.date() for sale in sales
            if (stamp := parse_datetime(sale.get("fecha"))) is not None
        }
        self.month_calendar.set_sales_dates(sales_dates)
        self.range_picker.set_sales_dates(sales_dates)
        self.select_calendar_day(self.selected_date)

    def _sales_failed(self):
        if self._request_mode != App.get_running_app().current_database:
            self._set_loading(False)
            return
        self._set_loading(False)
        self.month_calendar.disabled = False
        self.status_text("No se pudieron cargar las ventas. Revisa tu conexión e inténtalo nuevamente.", True)

    def select_calendar_day(self, value):
        self.selected_date = value
        self.month_calendar.set_selected(value)
        filtered = [
            sale for sale in self.sales
            if (stamp := parse_datetime(sale.get("fecha"))) is not None and stamp.date() == value
        ]
        self.day_summary.text = (
            f"{value.day} de {MONTHS[value.month-1]} de {value.year} - "
            f"{len(filtered)} ventas - Total vigente {money(self._active_total(filtered))}"
        )
        self._render_sales(self.day_results, filtered)

    def open_range_picker(self, target):
        self.range_target = target
        selected = self.range_start if target == "start" else self.range_end
        self.range_picker.set_selected(selected)
        self.range_picker_holder.disabled = False
        Animation.cancel_all(self.range_picker_holder, "height", "opacity")
        Animation.cancel_all(self.range_picker_scroll, "height", "opacity")
        Animation(height=dp(302), opacity=1, duration=.18, t="out_cubic").start(self.range_picker_holder)
        Animation(height=dp(302), opacity=1, duration=.18, t="out_cubic").start(self.range_picker_scroll)

    def select_range_date(self, value):
        if self.range_target == "start":
            self.range_start = value
            self.start_button.text = self._format_date(value)
        else:
            self.range_end = value
            self.end_button.text = self._format_date(value)
        self.close_range_picker()

    def close_range_picker(self):
        Animation.cancel_all(self.range_picker_holder, "height", "opacity")
        Animation.cancel_all(self.range_picker_scroll, "height", "opacity")
        Animation(height=0, opacity=0, duration=.14, t="in_cubic").start(self.range_picker_holder)
        Animation(height=0, opacity=0, duration=.14, t="in_cubic").start(self.range_picker_scroll)
        Clock.schedule_once(lambda _dt: setattr(self.range_picker_holder, "disabled", True), .15)

    def search_range(self, *_):
        if not self.sales_loaded:
            return
        if self.range_start > self.range_end:
            self.range_summary.text = "La fecha inicial debe ser anterior a la fecha final."
            self.range_summary.color = ERROR
            return
        filtered = []
        for sale in self.sales:
            stamp = parse_datetime(sale.get("fecha"))
            if stamp and self.range_start <= stamp.date() <= self.range_end:
                filtered.append(sale)
        self.range_summary.color = MUTED
        self.range_summary.text = (
            f"{self._format_date(self.range_start)} a {self._format_date(self.range_end)} - "
            f"{len(filtered)} ventas - Total vigente {money(self._active_total(filtered))}"
        )
        self._render_sales(self.range_results, filtered)

    @staticmethod
    def _active_total(sales):
        return sum((Decimal(str(sale.get("total", 0))) for sale in sales if not sale.get("anulada")),
                   Decimal("0"))

    @staticmethod
    def _render_sales(container, sales):
        container.clear_widgets()
        if not sales:
            add_wrapped_label(container, "No hay ventas en las fechas seleccionadas.", 13, MUTED)
            return
        for sale in sales:
            container.add_widget(CalendarSaleCard(sale))


class StatisticCard(BoxLayout):
    def __init__(self, title, **kwargs):
        super().__init__(
            orientation="vertical", size_hint_y=None, height=dp(70),
            padding=(dp(10), dp(8)), spacing=dp(4), **kwargs,
        )
        with self.canvas.before:
            Color(*CARD)
            self._background = RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(10)])
        self.bind(pos=self._sync_background, size=self._sync_background)
        self.title_label = Label(
            text=title, color=TITLE, bold=True, font_size="11sp", halign="left",
            valign="middle", size_hint_y=None, height=dp(21),
            text_size=(Window.width-dp(72), dp(21)),
        )
        self.add_widget(self.title_label)
        self.details = Label(
            text="Cargando...", color=MUTED, font_size="11sp", halign="left", valign="top",
            size_hint_y=None, text_size=(Window.width-dp(72), None),
        )
        self.details.bind(texture_size=self._fit_content)
        self.add_widget(self.details)
        self.bind(width=self._resize_text)

    def set_lines(self, lines):
        self.details.text = "\n".join(lines) if lines else "Sin datos disponibles."
        self._resize_text()

    def _resize_text(self, *_):
        self.title_label.text_size = (max(self.width-dp(20), dp(40)), dp(21))
        self.details.text_size = (max(self.width-dp(20), dp(40)), None)
        self._fit_content(self.details, self.details.texture_size)

    def _fit_content(self, _widget, size):
        self.details.height = max(size[1], dp(20))
        self.height = self.details.height + dp(45)

    def _sync_background(self, *_):
        self._background.pos = self.pos
        self._background.size = self.size


class StatsScreen(BaseFeatureScreen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.setup("Estadísticas")
        self.body.add_widget(make_button("Actualizar", self.refresh, width=140, centered=True, height=38))
        self.month_card = StatisticCard("Resumen del mes")
        self.body.add_widget(self.month_card)
        self.products_card = StatisticCard("Productos más vendidos")
        self.body.add_widget(self.products_card)
        self.sales_stats_grid = GridLayout(cols=2, size_hint_y=None, spacing=dp(7))
        self.sales_stats_grid.bind(minimum_height=self.sales_stats_grid.setter("height"))
        self.category_card = StatisticCard("Categorías")
        self.price_card = StatisticCard("Precios más vendidos")
        self.sales_stats_grid.add_widget(self.category_card)
        self.sales_stats_grid.add_widget(self.price_card)
        self.body.add_widget(self.sales_stats_grid)
        self.size_stats_grid = GridLayout(cols=2, size_hint_y=None, spacing=dp(7))
        self.size_stats_grid.bind(minimum_height=self.size_stats_grid.setter("height"))
        self.women_size_card = StatisticCard("Tallas - Mujer")
        self.men_size_card = StatisticCard("Tallas - Hombre")
        self.size_stats_grid.add_widget(self.women_size_card)
        self.size_stats_grid.add_widget(self.men_size_card)
        self.body.add_widget(self.size_stats_grid)
        self.history_card = StatisticCard("Ventas por mes")
        self.body.add_widget(self.history_card)
        self.year, self.month = date.today().year, date.today().month

    def _fetch_statistics(self):
        return {
            "monthly": self.db_client.stats("monthly", year=self.year, month=self.month),
            "products": self.db_client.stats("products"),
            "categories": self.db_client.stats("categories"),
            "prices": self.db_client.stats("prices"),
            "sizes": self.db_client.stats("sizes"),
            "history": self.db_client.stats("monthly/history"),
        }

    def refresh(self, *_):
        if App.get_running_app().current_database == "cloud":
            self.load_async(
                self._fetch_statistics, self._render_statistics,
                success_message="Estadísticas actualizadas.",
                error_message="No se pudieron cargar las estadísticas. Revisa tu conexión e inténtalo nuevamente.",
            )
            return
        try:
            self._render_statistics(self._fetch_statistics())
            self.mark_loaded()
            self.status_text("Estadísticas actualizadas.")
        except RuntimeError as error:
            self.status_text(str(error), True)

    def _render_statistics(self, stats):
        monthly = stats["monthly"]
        self.month_card.set_lines([
            f"{MONTHS[self.month-1]} {self.year}",
            f"{monthly['cantidad_ventas']} ventas - Ingresos {money(monthly['ingresos'])}",
        ])
        self.products_card.set_lines([
            f"{item['codigo_producto']} - {item['nombre_producto']} - "
            f"{item['unidades_vendidas']} unidades - {money(item['ingresos'])}"
            for item in stats["products"]
        ])
        self.category_card.set_lines([
            f"{item['categoria']} - {item['unidades_vendidas']} ({item['porcentaje']}%)"
            for item in stats["categories"]
        ])
        self.price_card.set_lines([
            f"{money(item['precio_unitario'])} - {item['unidades_vendidas']} unidades"
            for item in stats["prices"]
        ])
        self.women_size_card.set_lines(self._size_lines(stats["sizes"], "Mujer"))
        self.men_size_card.set_lines(self._size_lines(stats["sizes"], "Hombre"))
        self.history_card.set_lines([
            f"{MONTHS[int(item['mes'])-1]} {item['anio']} - {item['cantidad_ventas']} ventas - "
            f"{money(item['ingresos'])}"
            for item in stats["history"]
        ])

    @staticmethod
    def _size_lines(rows, recipient):
        return [
            f"{item['nombre_producto']} - {item['talla_producto']}: {item['unidades_vendidas']}"
            for item in rows if item["genero_destino"] == recipient
        ]


class LoadingIndicator(BoxLayout):
    """Rotating dotted indicator drawn with vector shapes for Android font compatibility."""

    def __init__(self, **kwargs):
        super().__init__(size_hint=(None, None), size=(dp(28), dp(28)), **kwargs)
        self._phase = 0
        self._clock_event = None
        self.bind(pos=self._draw, size=self._draw)
        self._draw()

    def start(self):
        if self._clock_event is None:
            self._clock_event = Clock.schedule_interval(self._tick, 1 / 18)

    def stop(self):
        if self._clock_event is not None:
            self._clock_event.cancel()
            self._clock_event = None

    def _tick(self, _dt):
        self._phase = (self._phase + 1) % 8
        self._draw()

    def _draw(self, *_):
        self.canvas.clear()
        cx, cy = self.center
        radius = min(self.width, self.height) * .36
        dot_radius = dp(1.8)
        with self.canvas:
            for index in range(8):
                angle = (index + self._phase) * 2 * math.pi / 8
                alpha = .2 + .8 * ((index + self._phase) % 8) / 7
                Color(TITLE[0], TITLE[1], TITLE[2], alpha)
                Ellipse(
                    pos=(cx + radius * math.cos(angle) - dot_radius,
                         cy + radius * math.sin(angle) - dot_radius),
                    size=(dot_radius * 2, dot_radius * 2),
                )


class CloudRecordCard(BoxLayout):
    def __init__(self, table, row, index, **kwargs):
        super().__init__(
            orientation="vertical", padding=(dp(12), dp(9)), spacing=dp(5),
            size_hint_y=None, height=dp(64), **kwargs,
        )
        with self.canvas.before:
            Color(*CARD)
            self._background = RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(10)])
        self.bind(pos=self._sync_background, size=self._sync_background)
        title = row.get("nombre")
        if not title:
            singular = {
                "Ventas": "Venta", "Detalle de ventas": "Detalle", "Planes de pago": "Plan",
                "Cuotas": "Cuota", "Abonos": "Abono",
            }.get(table, "Registro")
            title = f"{singular} #{row.get('id', index)}"
        self.add_widget(Label(
            text=str(title), color=TITLE, bold=True, font_size="14sp",
            halign="left", valign="middle", size_hint_y=None, height=dp(22),
            text_size=(Window.width-dp(76), dp(22)),
        ))
        details = [
            f"{str(key).replace('_', ' ').capitalize()}: {value if value is not None else 'Sin dato'}"
            for key, value in row.items() if key not in {"id", "nombre"}
        ]
        self.detail_label = Label(
            text="\n".join(details) or "Sin detalles adicionales",
            color=MUTED, font_size="12sp", halign="left", valign="top",
            size_hint_y=None, text_size=(Window.width-dp(76), None),
        )
        self.detail_label.bind(texture_size=self._fit_details)
        self.add_widget(self.detail_label)

    def _fit_details(self, _widget, size):
        self.detail_label.height = max(size[1], dp(20))
        self.height = self.detail_label.height + dp(49)

    def _sync_background(self, *_):
        self._background.pos = self.pos
        self._background.size = self.size


class DataResultsPanel(BoxLayout):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        with self.canvas.before:
            Color(*DATA_PANEL)
            self._background = RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(13)])
        self.bind(pos=self._sync_background, size=self._sync_background)

    def _sync_background(self, *_):
        self._background.pos = self.pos
        self._background.size = self.size


class CloudDataScreen(BaseFeatureScreen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.setup("Consultar información", show_feature_navigation=False, arrow_back=True)
        self.table = CompactSelect(text="Productos", values=tuple(TABLES), size_hint_y=None, height=dp(48))
        self.table.bind(text=self._on_table_change)
        self.body.add_widget(self.table)
        self.refresh_button = make_button("Actualizar", self.refresh, height=42, width=150, centered=True)
        self.body.add_widget(self.refresh_button)
        self.loading_row = BoxLayout(
            size_hint_y=None, height=0, opacity=0, disabled=True,
            spacing=dp(8), padding=(dp(4), 0),
        )
        self.loading_indicator = LoadingIndicator()
        self.loading_row.add_widget(self.loading_indicator)
        self.loading_row.add_widget(Label(
            text="Cargando información", color=MUTED, font_size="13sp", halign="left",
        ))
        self.body.add_widget(self.loading_row)
        add_wrapped_label(self.body, "Resultados", 15, TITLE, True)
        self.results_list = DataResultsPanel(
            orientation="vertical", size_hint_y=None, spacing=dp(8), padding=dp(10),
        )
        self.results_list.bind(minimum_height=self.results_list.setter("height"))
        self.body.add_widget(self.results_list)

    def back_to_cloud_menu(self, *_):
        App.get_running_app().screen_manager.current = "cloud_menu"

    def _on_table_change(self, *_):
        if hasattr(self, "refresh_button") and not self.refresh_button.disabled:
            self.refresh()

    def refresh(self, *_):
        self._request_mode = App.get_running_app().current_database
        self._auto_requested_modes.add(self._request_mode)
        self.refresh_button.disabled = True
        self.table.disabled = True
        self.loading_row.height = dp(36)
        self.loading_row.opacity = 1
        self.loading_row.disabled = False
        self.loading_indicator.start()
        self.results_list.clear_widgets()
        self.status_text("")
        table_name = TABLES[self.table.text]
        Thread(target=self._load_rows, args=(table_name,), daemon=True).start()

    def _load_rows(self, table_name):
        try:
            result = self.db_client.read_cloud_table(table_name)
            Clock.schedule_once(lambda _dt: self._show_rows(result), 0)
        except Exception:
            Clock.schedule_once(lambda _dt: self._show_error(), 0)

    def _finish_loading(self):
        self.loading_indicator.stop()
        self.loading_row.height = 0
        self.loading_row.opacity = 0
        self.loading_row.disabled = True
        self.refresh_button.disabled = False
        self.table.disabled = False

    def _show_rows(self, result):
        self._finish_loading()
        self.mark_loaded(self._request_mode)
        rows = result.get("rows", [])
        if not rows:
            add_wrapped_label(self.results_list, "No hay información para mostrar.", 13, MUTED)
        else:
            for index, row in enumerate(rows, start=1):
                self.results_list.add_widget(
                    CloudRecordCard(self.table.text, row, index)
                )
        self.status_text(f"{len(rows)} registros")

    def _show_error(self):
        self._finish_loading()
        add_wrapped_label(
            self.results_list,
            "No se pudo cargar la información. Revisa tu conexión e inténtalo nuevamente.",
            13, ERROR,
        )
        self.status_text("No se pudo actualizar la información.", True)


class GedeNazMobileApp(App):
    def build(self):
        Window.bind(
            on_keyboard=self._handle_android_back,
            on_request_close=self._handle_android_close,
        )
        self.current_database = "local"
        self.local_database_path = Path(self.user_data_dir) / "gedenaz_local.sqlite3"
        self.database_client = MobileDatabaseClient(self.local_database_path)
        self.screen_manager = ScreenManager(transition=NoTransition())
        screens = (
            MainMenuScreen(name="menu"),
            CloudMenuScreen(name="cloud_menu"), InventoryScreen(name="inventory"),
            ProductScreen(name="product"), SalesScreen(name="sales"),
            CalendarScreen(name="calendar"), StatsScreen(name="stats"),
            CloudDataScreen(name="cloud_data"),
        )
        for screen in screens:
            self.screen_manager.add_widget(screen)
        self.screen_manager.current = "menu"
        self.root_container = FloatLayout()
        self.root_container.add_widget(self.screen_manager)
        self._toast = None
        self._toast_timer = None
        return self.root_container

    def _handle_android_back(self, _window, key, *_args):
        # Android Back is reported as Escape (27) by Kivy. Keep the app open
        # on the main menu; elsewhere, mirror the in-app "Menú" button.
        if key not in (4, 27, 1001, 1073742106):
            return False
        return self._return_to_menu()

    def _handle_android_close(self, *_args):
        # Some Android SDL builds dispatch Back as a close request instead.
        return self._return_to_menu()

    def _return_to_menu(self):
        if self.screen_manager.current != "menu":
            self.screen_manager.current = "menu"
        return True

    def notify(self, message, error=False):
        if not getattr(self, "root_container", None) or not message:
            return
        if self._toast_timer is not None:
            self._toast_timer.cancel()
            self._toast_timer = None
        if self._toast is not None:
            Animation.cancel_all(self._toast)
            if self._toast.parent is self.root_container:
                self.root_container.remove_widget(self._toast)
        toast = ToastBanner(str(message), error=error)
        toast.x = (self.root_container.width-toast.width)/2
        toast.y = self.root_container.height + dp(8)
        self.root_container.add_widget(toast)
        self._toast = toast
        target_y = self.root_container.height-dp(18)-toast.height
        Animation(y=target_y, duration=.22, t="out_cubic").start(toast)
        self._toast_timer = Clock.schedule_once(self._hide_toast, 1.5)

    def _hide_toast(self, *_):
        self._toast_timer = None
        toast = self._toast
        if toast is None:
            return
        animation = Animation(y=self.root_container.height+dp(8), duration=.18, t="in_cubic")
        animation.bind(on_complete=lambda *_: self.root_container.remove_widget(toast)
                       if toast.parent is self.root_container else None)
        animation.start(toast)
        self._toast = None


if __name__ == "__main__":
    GedeNazMobileApp().run()
