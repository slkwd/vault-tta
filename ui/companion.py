# /opt/vault-tta/ui/companion.py
import json
import os
import queue
import threading
import urllib.request
import urllib.error
import urwid


class CompanionScreen(urwid.WidgetWrap):
    def __init__(self, app, username: str, session_id: str, history_ref: list, base_url: str):
        self.app = app
        self.username = username
        self.session_id = session_id
        self.history = history_ref
        self.base_url = base_url.rstrip("/")

        self._pending = False
        self._dots_phase = 0
        self._spinner_alarm = None

        # pipe per notifiche da thread -> UI
        # (richiede app.loop già creato; in urwid MainLoop c'è watch_pipe)
        # la pipe trasporta solo un segnale di risveglio (1 byte): il payload
        # passa da self._results, perché urwid legge la pipe a blocchi e un
        # JSON lungo arriverebbe spezzato
        self._results = queue.Queue()
        self._pipe_fd = None
        self._pipe_write = None
        if getattr(self.app, "loop", None):
            self._pipe_fd = self.app.loop.watch_pipe(self._on_pipe_message)

        self.header_right = urwid.Text("F1 Help", align="right")
        self.header_mid = urwid.Text(f"Session: {self.session_id}", align="center")
        self.header = urwid.AttrMap(
            urwid.Columns([
                ("weight", 2, urwid.Text(" COMPANION ", align="left")),
                ("weight", 4, self.header_mid),
                ("weight", 2, self.header_right),
            ], dividechars=2),
            "header"
        )

        self._tw = urwid.SimpleFocusListWalker([])
        self.transcript_listbox = urwid.ListBox(self._tw)
        self.transcript_box = urwid.LineBox(
            urwid.Padding(self.transcript_listbox, left=1, right=1),
            title="TRANSCRIPT"
        )

        self.panels_text = urwid.Text("", wrap="any")
        self.panels_box = urwid.LineBox(
            urwid.Filler(urwid.Padding(self.panels_text, left=1, right=1), valign="top"),
            title="PANELS"
        )
        self.panels_visible = False

        self.body = urwid.Pile([(urwid.WEIGHT, 10, self.transcript_box)])

        self.input_edit = urwid.Edit(("prompt", "> "), "")
        self.footer = urwid.AttrMap(urwid.Padding(self.input_edit, left=1, right=1), "bg")

        frame = urwid.Frame(body=urwid.AttrMap(self.body, "bg"), header=self.header, footer=self.footer)
        frame.focus_position = "footer"
        super().__init__(frame)

        self._bootstrap()

    # -------- basics --------
    def _append(self, who: str, text: str):
        self._tw.append(urwid.Text(f"[{who}] {text}", wrap="any"))
        self.transcript_listbox.set_focus(len(self._tw) - 1)

    def _bootstrap(self):
        if not self.history:
            self.history.append({
                "role": "system",
                "content": "You are the Vault-TTA Companion. Be concise, terminal-friendly."
            })
        self._append("AI", "Companion online. Type and press Enter.")
        self._append("AI", f"TTAresponse: {self.base_url}/chat")

    def _input_is_empty(self) -> bool:
        return (self.input_edit.edit_text or "").strip() == ""

    # -------- panels --------
    def _show_panels_if_needed(self):
        if self.panels_visible:
            return
        self.body.contents = [
            (self.transcript_box, ("weight", 7)),
            (self.panels_box, ("weight", 3)),
        ]
        self.panels_visible = True

    def _hide_panels(self):
        if not self.panels_visible:
            return
        self.body.contents = [(self.transcript_box, ("weight", 10))]
        self.panels_visible = False

    def _render_panels(self, resp: dict):
        panels = resp.get("panels") or resp.get("results")
        if not panels:
            self.panels_text.set_text("")
            self._hide_panels()
            return
        self._show_panels_if_needed()
        if isinstance(panels, str):
            self.panels_text.set_text(panels)
            return
        try:
            self.panels_text.set_text(json.dumps(panels, ensure_ascii=False, indent=2))
        except Exception:
            self.panels_text.set_text(str(panels))

    # -------- spinner / blocking --------
    def _set_pending(self, on: bool):
        self._pending = on
        self.input_edit.set_edit_text("" if on else self.input_edit.edit_text)

        # blocca digitazione: rendi l’edit non selectable “di fatto” usando caption e ignorando keypress
        if on:
            self.header_right.set_text("Working")
            self._start_spinner()
        else:
            self.header_right.set_text("F1 Help")
            self._stop_spinner()

    def _start_spinner(self):
        if not getattr(self.app, "loop", None):
            return
        if self._spinner_alarm is not None:
            return
        self._dots_phase = 0
        self._spinner_alarm = self.app.loop.set_alarm_in(0.25, self._spinner_tick)

    def _stop_spinner(self):
        self._spinner_alarm = None
        self.header_right.set_text("F1 Help")

    def _spinner_tick(self, loop, _data=None):
        if not self._pending:
            self._spinner_alarm = None
            self.header_right.set_text("F1 Help")
            return
        dots = ["", ".", "..", "..."][self._dots_phase % 4]
        self._dots_phase += 1
        self.header_right.set_text(f"Working{dots}")
        self._spinner_alarm = loop.set_alarm_in(0.25, self._spinner_tick)

    # -------- http worker (threaded) --------
    def _post_chat(self, convo_history: list) -> dict:
        payload = {
            "history": convo_history,
            "userText": None,
            "useWeb": True,
        }
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            url=f"{self.base_url}/chat",
            data=data,
            method="POST",
            headers={
                "Content-Type": "application/json; charset=utf-8",
                "X-Session-Id": self.session_id,
            }
        )
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
                return json.loads(raw) if raw else {}
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", errors="replace")
            return {"ok": False, "error": f"HTTP_{e.code}", "detail": body}
        except Exception as e:
            return {"ok": False, "error": "REQUEST_FAILED", "detail": f"{type(e).__name__}: {e}"}

    def _on_pipe_message(self, data: bytes):
        # data è solo il segnale di risveglio: i risultati sono in coda
        while True:
            try:
                msg = self._results.get_nowait()
            except queue.Empty:
                break
            self._handle_response(msg)

    def _handle_response(self, msg: dict):
        self._set_pending(False)

        if not msg.get("ok", False):
            self._append("AI", f"Error: {msg.get('error')}")
            detail = (msg.get("detail") or "").strip()
            if detail:
                self._append("AI", detail)
            return

        # commit history SOLO ora (two-phase commit)
        user_text = msg.get("_user_text", "")
        reply = msg.get("text") or msg.get("reply") or msg.get("message") or msg.get("content") or msg.get("summary") or ""
        self.history.append({"role": "user", "content": user_text})
        self.history.append({"role": "assistant", "content": reply})

        self._append("AI", reply)
        self._render_panels(msg)

    def _send(self, user_text: str):
        if self._pending:
            return

        # transcript subito
        self._append("YOU", user_text)
        self._set_pending(True)

        # costruisci convo temporanea: history + user msg (ma NON committare ancora)
        convo_history = list(self.history) + [{"role": "user", "content": user_text}]

        def worker():
            resp = self._post_chat(convo_history)
            resp["_user_text"] = user_text

            # se non abbiamo pipe (loop non pronto), fallback sync: chiama handler diretto
            if self._pipe_fd is None:
                self._handle_response(resp)
                return

            # urwid watch_pipe: accoda il risultato e sveglia il loop con 1 byte
            self._results.put(resp)
            os.write(self._pipe_fd, b"1")

        threading.Thread(target=worker, daemon=True).start()

    # -------- shortcuts in Companion --------
    def _handle_global_shortcuts_when_empty(self, key: str) -> bool:
        # mentre l'assistant lavora, ignora tutto tranne ESC
        if self._pending:
            if key == "esc":
                self.app.go_back()
                return True
            return False

        # TASTI FUNZIONE – non interferiscono mai con la digitazione
        if key == "f1":
            self.app.show_help()
            return True

        if key == "f2":
            self.app.goto_menu()
            return True

        if key == "f3":
            self.app.goto_search()
            return True

        if key == "f4":
            self.app.goto_setup()
            return True

        if key == "f10":
            self.app.confirm_quit()
            return True

        # ESC sempre Back (per ora)
        if key == "esc":
            self.app.go_back()
            return True

        return False

    def keypress(self, size, key):
        if self._handle_global_shortcuts_when_empty(key):
            return None

        if self._pending:
            # mentre lavora: solo ESC per back (opzionale) o nulla
            if key in ("esc",):
                self.app.go_back()
            return None

        if key == "enter":
            msg = (self.input_edit.edit_text or "").strip()
            if msg:
                self.input_edit.set_edit_text("")
                self._send(msg)
            return None

        if key == "ctrl l":
            self._tw.clear()
            self._hide_panels()
            return None

        if key == "ctrl r":
            self.history[:] = []
            self._tw.clear()
            self._hide_panels()
            self._bootstrap()
            return None

        # scrolling esplicito (freccie già funzionano, qui aggiungi PgUp/PgDn/Home/End)
        if key in ("page up", "page down", "home", "end"):
            return self.transcript_listbox.keypress(size, key)

        return super().keypress(size, key)
