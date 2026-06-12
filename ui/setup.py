import os
import urwid
import config


class SetupScreen(urwid.WidgetWrap):
    """
    SYSTEM SETUP - Read only
    """
    
    MODE_VIEW = "view"
    MODE_EDIT = "edit"
    
    def __init__(self, app):
        self.app = app
        self.mode = self.MODE_VIEW
        self.edit_widget = None
        widget = self._build()
        super().__init__(widget)

    def _build(self):
        lines = []

        lines.append("SYSTEM SETUP (READ ONLY)")
        lines.append("")
        lines.append("NETWORK")
        lines.append("--------------------------------")
        lines.append(f" Response URL        : {config.TTA_RESPONSE_URL}")
        lines.append(f" Auto Connect        : {'YES' if config.TTA_AUTO_CONNECT else 'NO'}")
        lines.append(f" Reconnect on Drop   : {'YES' if config.TTA_RECONNECT else 'NO'}")

        lines.append("")
        lines.append("SEARCH")
        lines.append("--------------------------------")
        lines.append(f" Max Results         : {config.TTA_SEARCH_MAX_RESULTS}")
        lines.append(f" Sort Order          : {config.TTA_SEARCH_SORT}")

        lines.append("")
        lines.append("--------------------------------")
        lines.append(" F2  RETURN TO MAIN MENU")

        text_widgets = [urwid.Text(line) for line in lines]

        lb = urwid.ListBox(urwid.SimpleFocusListWalker(text_widgets))
        padded = urwid.Padding(lb, left=2, right=2)
        boxed = urwid.LineBox(
            padded,
            title=" SETUP ",
            title_attr="help_title"
        )

        return urwid.AttrMap(boxed, "bg")

    # 🔑 ORA QUESTO VIENE DAVVERO CHIAMATO
    def keypress(self, size, key):

        if self.mode == self.MODE_EDIT:
            if key == "enter":
                self.save_max_results()
                return None

            if key == "esc":
                self.cancel_edit()
                return None

            return self._w.keypress(size, key)
            
        if self.mode == self.MODE_VIEW:
            if key == "enter":
                self.start_edit_max_results()
                return None

            if key == "f2":
                self.app.goto_menu()
                return None

            if key in ("esc", "f10"):
                return None

            return None
            
    def start_edit_max_results(self):
        self.mode = self.MODE_EDIT

        caption = "New value: "
        self.edit_widget = urwid.Edit(
            caption,
            edit_text=str(config.TTA_SEARCH_MAX_RESULTS)
        )

        pile = urwid.Pile([
            urwid.Text("EDIT VALUE"),
            urwid.Divider("-"),
            urwid.Text("Max Results"),
            urwid.Divider(),
            self.edit_widget,
            urwid.Divider(),
            urwid.Text("[ENTER] SAVE   [ESC] CANCEL"),
        ])

        boxed = urwid.LineBox(pile, title=" SETUP ")

        self._w = urwid.Filler(boxed, valign="middle")

    def save_max_results(self):
        value = self.edit_widget.edit_text.strip()

        if not value.isdigit():
            self.cancel_edit()
            return

        self._write_env("TTA_SEARCH_MAX_RESULTS", value)
        config.reload()
        self.mode = self.MODE_VIEW
        self._w = self._build()
        
    def cancel_edit(self):
        self.mode = self.MODE_VIEW
        self._w = self._build()
    
    def _write_env(self, key, value):
        path = config.ENV_PATH

        lines = []
        found = False

        if os.path.exists(path):
            with open(path, "r") as f:
                for line in f:
                    if line.startswith(f"{key}="):
                        lines.append(f"{key}={value}\n")
                        found = True
                    else:
                        lines.append(line)

        if not found:
            lines.append(f"{key}={value}\n")

        tmp = path + ".tmp"
        with open(tmp, "w") as f:
            f.writelines(lines)

        os.replace(tmp, path)
