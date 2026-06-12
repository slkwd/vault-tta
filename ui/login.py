import urwid
from typing import Callable, Optional

from mw.api import MWClient
from mw.auth import clientlogin


class DottedInput(urwid.WidgetWrap):
    def __init__(self, width: int = 22, placeholder: str = ".", mask_char: Optional[str] = None):
        self.width = width
        self.placeholder = placeholder
        self.mask_char = mask_char
        self.value = ""
        self.focused = False
        self.blink_on = True

        self._text = urwid.Text("", align="left")
        self._am = urwid.AttrMap(self._text, "edit")
        super().__init__(self._am)
        self._redraw()

    def selectable(self):
        return True

    def set_focus(self, focused: bool):
        self.focused = focused
        self._redraw()

    def toggle_blink(self):
        if self.focused:
            self.blink_on = not self.blink_on
            self._redraw()

    def clear_blink(self):
        self.blink_on = True
        self._redraw()

    def _display_chars(self):
        if self.mask_char:
            vis = self.mask_char * len(self.value)
        else:
            vis = self.value
        vis = vis[: self.width]
        pad_len = max(0, self.width - len(vis))
        return vis + (self.placeholder * pad_len)

    def _redraw(self):
        disp = list(self._display_chars())
        cur = min(len(self.value), self.width - 1 if self.width > 0 else 0)
        if self.focused and self.blink_on and self.width > 0:
            disp[cur] = "█"
        self._text.set_text("".join(disp))

    def keypress(self, size, key):
        if key == "backspace":
            if self.value:
                self.value = self.value[:-1]
            self.clear_blink()
            return None

        if key == "enter":
            return "enter"

        if isinstance(key, str) and len(key) == 1:
            if len(self.value) < self.width:
                self.value += key
                self.clear_blink()
            return None

        return key


class LoginScreen(urwid.WidgetWrap):
    """
    MediaWiki login:
      USERNAME: [.................]
      PASSWORD: [.................]
    Enter on USERNAME -> moves focus to PASSWORD (cursor visibly moves)
    Enter on PASSWORD -> attempts login via clientlogin

    Global keys bubble up to main.py:
      Q -> quit confirm
      ? -> help
    """
    def __init__(self, api_url: str, on_success: Callable[[str, MWClient], None], field_width: int = 22):
        self.api_url = api_url
        self.on_success = on_success
        self.field_width = field_width

        self.user_input = DottedInput(width=field_width, placeholder=".", mask_char=None)
        self.pass_input = DottedInput(width=field_width, placeholder=".", mask_char="*")

        self.error_text = urwid.Text("", align="center")
        self.error = urwid.AttrMap(self.error_text, "status")

        self._focus = "username"
        self._apply_focus()

        # Clean, centered TTA text-art (monospace friendly)
        tta = [
            "████████╗████████╗ █████╗",
            "╚══██╔══╝╚══██╔══╝██╔══██╗",
            "   ██║      ██║   ███████║",
            "   ██║      ██║   ██╔══██║",
            "   ██║      ██║   ██║  ██║",
            "   ╚═╝      ╚═╝   ╚═╝  ╚═╝",
        ]
        logo = urwid.AttrMap(urwid.Text("\n".join(tta), align="center"), "bg")

        form = urwid.Pile([
            urwid.Text([("menu_text", "The Traditional Tune Archive")], align="center"),
            urwid.Divider(" "),
            urwid.Divider(" "),
            urwid.Padding(self._line("USERNAME:", self.user_input), left=0, right=0),
            urwid.Divider(" "),
            urwid.Padding(self._line("PASSWORD:", self.pass_input), left=0, right=0),
            urwid.Divider(" "),
            self.error,
        ])

        hint = urwid.AttrMap(
            urwid.Text("Enter → next field / login   |   F1 help   |   F10 quit", align="center"),
            "status",
        )

        # Center everything nicely
        content = urwid.Pile([
            ("pack", urwid.Divider(" ")),
            ("pack", logo),
            ("pack", urwid.Divider(" ")),
            ("pack", urwid.Divider(" ")),
            ("pack", urwid.Padding(form, left=6, right=6)),
            ("pack", urwid.Divider(" ")),
            ("pack", hint),
        ])

        # Filler centers vertically; keep it slightly upper by using 'top' with padding
        body = urwid.Filler(urwid.Padding(content, left=2, right=2), valign="middle")
        super().__init__(urwid.AttrMap(body, "bg"))

        self.client: Optional[MWClient] = None

    def _line(self, label: str, input_widget: DottedInput):
        return urwid.Columns(
            [
                ("pack", urwid.Text([("menu_text", f"{label} ")])),
                ("pack", urwid.Text([("brackets", "[")])),
                (self.field_width, input_widget),
                ("pack", urwid.Text([("brackets", "]")])),
            ],
            dividechars=1,
        )

    def selectable(self):
        return True
        
    def reset(self):
        # clear fields
        try:
            self.user_input.value = ""
            self.pass_input.value = ""
            self.user_input._redraw()
            self.pass_input._redraw()
        except Exception:
            pass

        # clear error + focus back to username
        try:
            self.error_text.set_text("")
        except Exception:
            pass

        self._focus = "username"
        self._apply_focus()
    
    def _apply_focus(self):
        self.user_input.set_focus(self._focus == "username")
        self.pass_input.set_focus(self._focus == "password")

    def toggle_blink(self):
        if self._focus == "username":
            self.user_input.toggle_blink()
        else:
            self.pass_input.toggle_blink()

    def keypress(self, size, key):
        # bubble up global keys (handled by main.py)
        if key in ("f1", "f10", "esc", "?", "q", "Q"):
            return key

        # clear error on most actions
        if key not in ("up", "down"):
            self.error_text.set_text("")

        if key == "up":
            self._focus = "username"
            self._apply_focus()
            return None
        if key == "down":
            self._focus = "password"
            self._apply_focus()
            return None

        if self._focus == "username":
            res = self.user_input.keypress((self.field_width,), key)
            if res == "enter":
                self._focus = "password"
                self._apply_focus()
            return None

        # password focus
        res = self.pass_input.keypress((self.field_width,), key)
        if res == "enter":
            u = self.user_input.value.strip()
            p = self.pass_input.value
            if not u or not p:
                self.error_text.set_text("Please enter username and password.")
                return None

            client = MWClient(self.api_url)
            return_url = self.api_url.replace("/w/api.php", "/")
            ok, msg = clientlogin(client, u, p, return_url)
            if ok:
                self.client = client
                self.on_success(u, client)
            else:
                self.error_text.set_text(f"Login failed: {msg}")
            return None

        return None
