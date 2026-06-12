# /opt/vault-tta/ui/menu.py
import urwid


class MenuItem(urwid.WidgetWrap):
    def __init__(self, hotkey, label, desc, on_activate):
        self.on_activate = on_activate
        self.indicator = urwid.Text("  ")

        cols = urwid.Columns(
            [
                (2, urwid.AttrMap(self.indicator, "indicator")),
                # allarga un po' la colonna per "F10"
                (4, urwid.Text([("menu_key", f"{hotkey:>3}")], align="left")),
                (16, urwid.Text([("menu_text", f"  {label:<12}")], align="left")),
                (3, urwid.Text([("dim", " - ")], align="left")),
                urwid.Text([("menu_desc", desc)], align="left"),
            ],
            dividechars=1,
        )
        super().__init__(urwid.AttrMap(cols, "bg"))

    def selectable(self):
        return True

    def keypress(self, size, key):
        if key == "enter":
            self.on_activate()
            return None
        return key

    def mouse_event(self, size, event, button, col, row, focus):
        if event == "mouse press" and button == 1:
            self.on_activate()
            return True
        return False

    def render(self, size, focus=False):
        self.indicator.set_text("> " if focus else "  ")
        return super().render(size, focus=focus)


class MainMenuScreen(urwid.WidgetWrap):
    def __init__(self, on_help, on_search, on_companion, on_setup, on_logout, on_quit):
        self.on_help = on_help
        self.on_search = on_search
        self.on_companion = on_companion
        self.on_setup = on_setup
        self.on_logout = on_logout
        self.on_quit = on_quit

        title_bar = urwid.AttrMap(
            urwid.Text("TTA TERMINAL — MAIN MENU", align="center"),
            "title",
        )

        items = [
            MenuItem("F1", "HELP", "Get help using TTA Terminal", on_help),
            MenuItem("F3", "SEARCH", "Search TTA (prefix + filters, later AI)", on_search),
            MenuItem("F5", "COMPANION", "Chat with TTA Companion (TTAResponse)", on_companion),
            MenuItem("F4", "SETUP", "Configure Terminal Options", on_setup),
            MenuItem("F9", "LOGOUT", "Log out and return to Login", on_logout),
            MenuItem("F10", "QUIT", "Leave the program", on_quit),
        ]

        self.listbox = urwid.ListBox(urwid.SimpleFocusListWalker(items))

        status_line = urwid.AttrMap(
            urwid.Text("Use ↑/↓ then Enter.  F1 Help | F3 Search | F4 Setup | F5 Companion | F10 Quit", align="center"),
            "status",
        )

        # centra la lista e limita la larghezza (così sta "in mezzo" come un pannello)
        centered_list = urwid.Padding(self.listbox, align="center", width=78)

        pile = urwid.Pile([
            ("pack", title_bar),
            ("pack", urwid.Divider(" ")),

            # spacer sopra: abbassa un po' le voci del menu
            ("weight", 2, urwid.SolidFill(" ")),

            # lista menu (centrata)
            ("weight", 10, centered_list),

            ("pack", urwid.Divider(" ")),
            ("pack", status_line),

            # spacer sotto: stacca la status line dal footer dei tasti funzione
            ("weight", 2, urwid.SolidFill(" ")),
        ])

        super().__init__(urwid.AttrMap(pile, "bg"))

    def keypress(self, size, key):
        # Function keys directly activate actions (no letters)
        if key == "f1":
            self.on_help()
            return None
        if key == "f3":
            self.on_search()
            return None
        if key == "f4":
            self.on_setup()
            return None
        if key == "f5":
            self.on_companion()
            return None
        if key == "f9":
            self.on_logout()
            return None
        if key == "f10":
            self.on_quit()
            return None

        return super().keypress(size, key)
