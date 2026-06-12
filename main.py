# /opt/vault-tta/main.py
import urwid
import time
import config

from ui.companion import CompanionScreen
from ui.login import LoginScreen
from ui.menu import MainMenuScreen
from ui.search import SearchScreen
from mw.api import MWClient
from mw.search import page_preview
from mw.annotations import fetch_annotation_text
from ui.setup import SetupScreen


APP_NAME = "TTA TERMINAL"
APP_VER = "0.1"
API_URL = config.TTA_API_URL


PALETTE = [
    ("bg", "light green", "black"),
    ("dim", "dark green", "black"),
    ("title", "black", "light green", "bold"),
    ("header", "light green", "black", "bold"),
    ("footer", "light green", "black"),
    ("key", "black", "light green", "bold"),
    ("menu_key", "light green", "black", "bold"),
    ("menu_text", "light green", "black"),
    ("menu_desc", "dark green", "black"),
    ("status", "dark green", "black"),
    ("indicator", "light green", "black", "bold"),
    ("brackets", "light green", "black", "bold"),
    ("edit", "light green", "black"),
    ("edit_focus", "black", "light green", "bold"),
    ("help_box", "light green", "black"),
    ("help_title", "black", "light green", "bold"),
    ("focus_line", "black", "dark green"),
]


def now_hhmm():
    return time.strftime("%H:%M")

class SelectableText(urwid.WidgetWrap):
    def __init__(self, text: str):
        self._t = urwid.Text(text)
        w = urwid.AttrMap(self._t, "bg", focus_map="focus_line")
        super().__init__(w)

    def selectable(self):
        return True

    def keypress(self, size, key):
        return key


class App:
    def __init__(self):
        self.loop = None
        self.user = ""
        self.client: MWClient = None

        self.current_screen = "LOGIN"
        self.overlay = None
        self.overlay_kind = None  # "help" | "confirm_quit"
        self.last_status = ""

        self.view = urwid.Frame(
            body=urwid.SolidFill(" "),
            header=urwid.AttrMap(self._header(), "header"),
            footer=urwid.AttrMap(self._footer(), "footer"),
        )

        self.login = LoginScreen(API_URL, on_success=self.on_login_success, field_width=22)
        self.view.body = self.login

        self.menu = None
        self.search_screen = None
        self.preview_screen = None
        self.companion_screen = None
        self.setup_screen = None

        self.chat_history = []

        self._refresh_bars()

    # ---------- Header/Footer ----------
    def _header(self):
        left = urwid.Text(f"{APP_NAME} {APP_VER}   {self.current_screen}", align="left")
        mid = urwid.Text("Namespace: MAIN (0)", align="center")
        right = urwid.Text(f"{now_hhmm()}", align="right")
        return urwid.Columns([("weight", 3, left), ("weight", 2, mid), ("weight", 1, right)], dividechars=2)

    def _footer(self):
        # LOGIN: only Help + Quit
        if self.current_screen == "LOGIN":
            return urwid.Text([
                ("key", " F1 "),  ("footer", "Help  "),
                ("key", " F10 "), ("footer", "Quit  "),
            ])
            
        # PREVIEW (includes Annotation:* preview for now)
        if self.current_screen == "PREVIEW":
            return urwid.Text([
                ("key", " F1 "),  ("footer", "Help  "),
                ("key", " F2 "),  ("footer", "Menu  "),
                ("key", " Esc "), ("footer", "Back  "),
                ("key", " F10 "), ("footer", "Quit  "),
            ])
        if self.current_screen == "SEARCH":
            return urwid.Text([
                ("key", " F1 "),  ("footer", "Help  "),
                ("key", " F2 "),  ("footer", "Menu  "),
                ("key", " F3 "),  ("footer", "Search  "),
                ("key", " F4 "),  ("footer", "Setup  "),
                ("key", " Esc "), ("footer", "Back  "),
                ("key", " F10 "), ("footer", "Quit  "),
            ])
            
        # COMPANION: function keys (no letters)
        if self.current_screen == "COMPANION":
            return urwid.Text([
                ("key", " F1 "),  ("footer", "Help  "),
                ("key", " F2 "),  ("footer", "Menu  "),
                ("key", " F3 "),  ("footer", "Search  "),
                ("key", " F4 "),  ("footer", "Setup  "),
                ("key", " Esc "), ("footer", "Back  "),
                ("key", " F10 "), ("footer", "Quit  "),
            ])

        # Default (logged-in screens)
        return urwid.Text([
            ("key", " F1 "),  ("footer", "Help  "),
            ("key", " F2 "),  ("footer", "Menu  "),
            ("key", " F3 "),  ("footer", "Search  "),
            ("key", " F4 "),  ("footer", "Setup  "),
            ("key", " F5 "),  ("footer", "Companion  "),
            ("key", " Esc "), ("footer", "Back  "),
            ("key", " F9 "), ("footer", "Logout  "),
            ("key", " F10 "), ("footer", "Quit  "),
        ])

    def _refresh_bars(self):
        self.view.header = urwid.AttrMap(self._header(), "header")
        self.view.footer = urwid.AttrMap(self._footer(), "footer")

    def set_status(self, s: str):
        self.last_status = s

    # ---------- Routing ----------
    def on_login_success(self, username: str, client: MWClient):
        self.user = username
        self.client = client
        self.chat_history = []
        self.goto_menu()

    def goto_login(self):
        self.current_screen = "LOGIN"
        self._refresh_bars()

        # reset login fields for security
        if hasattr(self.login, "reset"):
            self.login.reset()

        self.view.body = self.login
        
    def logout(self):
        # reset stato login/sessione
        self.user = ""
        self.client = None
        self.chat_history = []

        # opzionale: pulisci anche eventuali screen cache
        self.menu = None
        self.search_screen = None
        self.preview_screen = None
        self.companion_screen = None
        self.setup_screen = None

        # torna alla login screen
        self.goto_login()
    
    def goto_menu(self):
        self.current_screen = "MAIN MENU"
        self._refresh_bars()
        self.menu = MainMenuScreen(
            on_help=self.show_help,
            on_search=self.goto_search,
            on_companion=self.goto_companion,
            on_setup=self.goto_setup,
            on_logout=self.logout, 
            on_quit=self.confirm_quit,
        )
        self.view.body = self.menu

    def goto_search(self):
        self.current_screen = "SEARCH"
        self._refresh_bars()
        self.search_screen = SearchScreen(
            client=self.client,
            on_open_title=self.open_title,
            on_status=self.set_status,
            width=34,
            namespace=0,
        )
        self.view.body = self.search_screen
        if self.loop:
            self.search_screen.set_loop(self.loop)

    def return_to_search(self):
        # torna alla search esistente senza perdere stato
        if self.search_screen is None:
            self.goto_search()
            return
        self.current_screen = "SEARCH"
        self._refresh_bars()
        self.view.body = self.search_screen
        if self.loop:
            self.search_screen.set_loop(self.loop)

    def open_title(self, title: str):
        # Annotation: usa action=parse -> HTML -> plain text (scrollabile)
        if title.startswith("Annotation:"):
            self.current_screen = "ANNOTATIONS"
            self._refresh_bars()

            ok, payload, err = fetch_annotation_text(self.client, title)
            if not ok:
                text = f"Annotation error: {err}\n\nTitle: {title}\n\nPress ESC to go back."
                lines = text.splitlines()
            else:
                lines = [
                    payload.get("title", title),
                    "",
                    "URL:",
                    payload.get("fullurl", ""),
                    "",
                    "-" * 40,
                ] + payload.get("text", "").splitlines() + [
                    "",
                    "-" * 40,
                    "Press ESC to go back.",
                ]

            walker = urwid.SimpleFocusListWalker([SelectableText(l) for l in lines])
            lb = urwid.ListBox(walker)
            box = urwid.Padding(urwid.AttrMap(lb, "bg"), left=2, right=2)
            self.preview_screen = urwid.LineBox(box, title=" ANNOTATIONS ")
            self.view.body = self.preview_screen
            return

        # Default: preview normale (page_preview)
        self.current_screen = "PREVIEW"
        self._refresh_bars()

        ok, pv, err = page_preview(self.client, title)
        if not ok:
            text = f"Preview error: {err}\n\nTitle: {title}\n\nPress ESC to go back."
        else:
            extract = (pv.get("extract") or "").strip() or "(no extract available)"
            text = (
                f"{pv.get('title','')}\n\n"
                f"URL:\n{pv.get('fullurl','')}\n\n"
                f"---\n{extract}\n\n---\n"
                f"Press ESC to go back."
            )

        w = urwid.Text(text, align="left")
        self.preview_screen = urwid.Filler(
            urwid.Padding(urwid.AttrMap(w, "bg"), left=2, right=2),
            valign="top"
        )
        self.view.body = self.preview_screen

    def goto_companion(self):
        self.current_screen = "COMPANION"
        self._refresh_bars()

        self.companion_screen = CompanionScreen(
            app=self,
            username=self.user,
            session_id=f"vault-tta-{self.user}",
            history_ref=self.chat_history,
            base_url=getattr(config, "TTA_RESPONSE_URL", "http://127.0.0.1:3003"),
        )
        self.view.body = self.companion_screen

    #def goto_setup(self):
    #    self.current_screen = "SETUP"
    #    self._refresh_bars()
    #    msg = urwid.Text(f"SETUP (placeholder)\n\nAPI: {API_URL}\n\nPress M to return.", align="center")
    #    self.setup_screen = urwid.Filler(urwid.AttrMap(msg, "bg"))
    #    self.view.body = self.setup_screen
        
    def goto_setup(self):
        self.current_screen = "SETUP"
        self._refresh_bars()
        self.setup_screen = SetupScreen(self)
        self.view.body = self.setup_screen

    # ---------- Overlays ----------
    def show_help(self):
        lines = [
            f"{APP_NAME} {APP_VER}",
            "",
            "LOGIN:",
            "  F1          Help",
            "  F10          Quit (confirm)",
            "",
            "GLOBAL (after login):",
            "  F1          Help",
            "  F2          Main menu",
            "  F3          Search",
            "  F4          Setup",
            "  F5          Companion",
            "  F10         Quit (confirm)",
            "",
            "COMPANION:",
            "  F1         Help",
            "  F2         Menu",
            "  F3         Search",
            "  F4         Setup",
            "  Esc        Back",
            "  F10        Quit (confirm)",
            "  Ctrl+L     Clear screen",
            "  Ctrl+R     Reset chat",
            "",
            "SEARCH (typical):",
            "  Type       Suggestions update",
            "  ↓          Move into suggestions",
            "  Tab        Switch focus",
            "  ↑/↓        Navigate lists",
            "  Enter      Select / run action",
            "  → / O      Open preview screen",
            "  K          Jump to 'also known as' title",
        ]
        lb = urwid.ListBox(urwid.SimpleFocusListWalker([urwid.Text(x) for x in lines]))
        box = urwid.LineBox(urwid.Padding(lb, left=2, right=2), title=" HELP ", title_attr="help_title")
        overlay = urwid.Overlay(
            urwid.AttrMap(box, "help_box"),
            self.view,
            align="center",
            width=("relative", 72),
            valign="middle",
            height=("relative", 70),
            min_width=50,
            min_height=15,
        )
        self.overlay = overlay
        self.overlay_kind = "help"
        self.loop.widget = overlay

    def confirm_quit(self):
        txt = urwid.Text("Exit TTA Terminal?  (Y/N)", align="center")
        box = urwid.LineBox(urwid.Filler(txt, valign="middle"), title=" CONFIRM ", title_attr="help_title")
        overlay = urwid.Overlay(
            urwid.AttrMap(box, "help_box"),
            self.view,
            align="center",
            width=36,
            valign="middle",
            height=7,
        )
        self.overlay = overlay
        self.overlay_kind = "confirm_quit"
        self.loop.widget = overlay

    def close_overlay(self):
        if self.overlay:
            self.loop.widget = self.view
            self.overlay = None
            self.overlay_kind = None

    # used by Companion
    def go_back(self):
        self.goto_menu()

    def open_help(self, title: str, text: str):
        # kept for compatibility; Companion now uses show_help()
        lines = text.splitlines()
        lb = urwid.ListBox(urwid.SimpleFocusListWalker([urwid.Text(x) for x in lines]))
        box = urwid.LineBox(
            urwid.Padding(lb, left=2, right=2),
            title=f" {title} ",
            title_attr="help_title"
        )
        overlay = urwid.Overlay(
            urwid.AttrMap(box, "help_box"),
            self.view,
            align="center",
            width=("relative", 72),
            valign="middle",
            height=("relative", 60),
            min_width=50,
            min_height=12,
        )
        self.overlay = overlay
        self.overlay_kind = "help"
        self.loop.widget = overlay

    # ---------- Quit ----------
    def quit(self):
        raise urwid.ExitMainLoop()

    # ---------- Blink timer ----------
    def _blink_tick(self, loop, user_data=None):
        if self.current_screen == "LOGIN" and hasattr(self.view.body, "toggle_blink"):
            try:
                self.view.body.toggle_blink()
            except Exception:
                pass

        if self.current_screen == "SEARCH" and self.search_screen:
            try:
                self.search_screen.toggle_blink()
            except Exception:
                pass

        loop.set_alarm_in(0.5, self._blink_tick)

    def unhandled_input(self, key):
        # Overlay handling
        if self.overlay:
            if self.overlay_kind == "confirm_quit":
                if key in ("y", "Y"):
                    self.quit()
                elif key in ("n", "N", "esc"):
                    self.close_overlay()
                return

            # help overlay (o altri overlay)
            if key in ("esc", "q", "Q"):
                self.close_overlay()
            return

        # Back from preview/annotations -> return to existing search without reset
        if self.current_screen in ("PREVIEW", "ANNOTATIONS") and key in ("b", "B", "esc"):
            self.return_to_search()
            return

        # LOGIN: only help + quit-confirm
        if self.current_screen == "LOGIN":
            if key == "f1":
                self.show_help()
                return
            if key == "f10":
                self.confirm_quit()
                return

            # legacy (se vuoi tenerli ancora)
            if key == "?":
                self.show_help()
                return
            if key in ("q", "Q", "esc"):
                self.confirm_quit()
                return

            return  # important: don't fall through to global keys

        # Logged-in global keys (Function keys first)
        if key == "f1":
            self.show_help()
            return
        if key == "f2":
            self.goto_menu()
            return
        if key == "f3":
            self.goto_search()
            return
        if key == "f4":
            self.goto_setup()
            return
        if key == "f5":
            self.goto_companion()
            return
        if key == "f9":
            self.logout()
            return
        if key == "f10":
            self.confirm_quit()
            return

        # default Esc behavior outside screens that override it
        if key == "esc":
            self.confirm_quit()
            return

        # fallback legacy keys (puoi toglierli più avanti)
        if key in ("q", "Q"):
            self.confirm_quit()
            return
        if key in ("m", "M"):
            self.goto_menu()
            return
        if key == "/":
            self.goto_search()
            return
        if key in ("s", "S"):
            self.goto_setup()
            return
        if key in ("c", "C"):
            self.goto_companion()
            return

    def run(self):
        self.loop = urwid.MainLoop(
            self.view,
            palette=PALETTE,
            unhandled_input=self.unhandled_input,
            handle_mouse=True,
        )
        self.loop.set_alarm_in(0.5, self._blink_tick)
        self.loop.run()


if __name__ == "__main__":
    App().run()
