#versione per VSCode + Codex
# /opt/vault-tta/ui/search.py
import os
import queue
import threading
import urwid
import config
from typing import Callable, Dict, List, Optional, Tuple

from mw.api import MWClient
from mw.smw import browse_properties
from mw.search import suggest as mw_suggest, page_preview


# -----------------------------
# Small UI widgets
# -----------------------------
class DottedInput(urwid.WidgetWrap):
    """
    Fixed-width input with dotted placeholders + blinking block cursor █ when focused.
    """
    def __init__(self, width: int = 34, placeholder: str = ".", mask_char: Optional[str] = None):
        self.width = width
        self.placeholder = placeholder
        self.mask_char = mask_char
        self.value = ""
        self.focused = True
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

    def _display_chars(self) -> str:
        if self.mask_char:
            vis = self.mask_char * len(self.value)
        else:
            vis = self.value
        vis = vis[: self.width]
        pad_len = max(0, self.width - len(vis))
        return vis + (self.placeholder * pad_len)

    def _redraw(self):
        disp = list(self._display_chars())
        if self.width <= 0:
            self._text.set_text("")
            return

        cur = min(len(self.value), self.width - 1)
        if self.focused and self.blink_on:
            disp[cur] = "█"
        self._text.set_text("".join(disp))

    def keypress(self, size, key):
        if key in ("backspace",):
            if self.value:
                self.value = self.value[:-1]
            self.clear_blink()
            return None

        if key == "enter":
            return "enter"

        # accept printable chars (including space and apostrophes)
        if isinstance(key, str) and len(key) == 1:
            if len(self.value) < self.width:
                self.value += key
                self.clear_blink()
            return None

        return key


class SelectRow(urwid.WidgetWrap):
    """
    Selectable row with a '>' marker on focused item.
    We update the marker from SearchScreen when focus changes.
    """
    def __init__(self, title: str):
        self.title = title
        self._marker = urwid.Text(" ", align="left")
        self._label = urwid.Text(title, wrap="clip")

        cols = urwid.Columns(
            [
                ("pack", self._marker),
                (1, urwid.Text(" ")),
                ("weight", 1, self._label),
            ],
            dividechars=0,
        )

        # Focus highlight for the whole row when ListBox has focus
        super().__init__(urwid.AttrMap(cols, "menu_text", focus_map="edit_focus"))

    def selectable(self):
        return True

    def set_marked(self, marked: bool):
        self._marker.set_text(">" if marked else " ")

    def keypress(self, size, key):
        return key


# -----------------------------
# SearchScreen
# -----------------------------
class SearchScreen(urwid.WidgetWrap):
    """
    UX (as per your mockup):
    - Type in SEARCH -> suggestions update
    - ↓ enters SUGGESTIONS and moves selection
    - Selection updates the properties panel (RESULTS)
    - Annotation line shows YES/NO
    - A (if YES) opens Annotation:* using on_open_title (temporary, until we build a real annotation screen)
    - N clears the search (only when NOT typing in input)
    """

    # Property order + labels (mockup)
    PROP_ORDER: List[Tuple[str, str]] = [
        ("Has_genre", "Genre:"),
        ("Has_rhythm", "Rhythm:"),
        ("Has_time_signature", "Time signature:"),
        ("Has_mode", "Mode:"),
        ("Is_in_the_key_of", "Key:"),
        ("Accidental", "Accidental:"),
        ("Has_structure", "Structure:"),
        ("Has_Score", "Score:"),
        ("Appears_in", "Appears in:"),
        ("Was_composed_by", "Composed by:"),
        ("Was_collected_by", "Collected by:"),
        ("Has_historical_geographical_allegiances", "History:"),
        ("It_comes_from", "It comes from:"),
        ("Theme_code_index", "Theme code index:"),
        ("Is_also_known_as", "Is also known as:"),
    ]

    def __init__(
        self,
        client: MWClient,
        on_open_title: Callable[[str], None],
        on_status: Optional[Callable[[str], None]] = None,
        width: int = 34,
        namespace: int = 0,
    ):
        self.client = client
        self.on_open_title = on_open_title
        self.on_status = on_status
        self.width = width
        self.namespace = namespace

        self.loop = None
        self._debounce_handle = None

        # results asincroni: la pipe sveglia il loop, il payload passa dalla
        # coda, la cache evita di rifare richieste per brani già visitati
        self._results_cache: Dict[str, Tuple[Dict[str, List[str]], bool]] = {}
        self._results_queue = queue.Queue()
        self._results_pipe = None
        self._results_alarm = None
        self._results_seq = 0
        self._last_size: Optional[Tuple[int, int]] = None

        # modalità "also known as": la lista di sinistra mostra gli alias del
        # brano a fuoco; Enter salta (nuova ricerca), Esc ripristina i suggerimenti
        self._alias_mode = False
        self._alias_saved: Optional[Tuple[str, List[str], int]] = None

        self.input = DottedInput(width=self.width, placeholder=".", mask_char=None)
        self.input.set_focus(True)

        self.msg = urwid.Text("", align="left")
        self.msg_am = urwid.AttrMap(self.msg, "status")

        self.hint = urwid.AttrMap(
            urwid.Text("↓ Select | A annotation | K also-known-as jump | PgUp/PgDn results | N new", align="center"),
            "status",
        )

        self.title_bar = urwid.AttrMap(urwid.Text("TTA TERMINAL - SEARCH", align="center"), "title")

        # suggestions list
        self.suggest_walker = urwid.SimpleFocusListWalker([])
        self.suggest_list = urwid.ListBox(self.suggest_walker)
        self.suggest_box = urwid.LineBox(urwid.Padding(self.suggest_list, left=1, right=1), title=" SUGGESTIONS ")

        # results panel is a ListBox of text lines (not focusable)
        self.results_walker = urwid.SimpleFocusListWalker([urwid.Text("")])
        self.results_list = urwid.ListBox(self.results_walker)
        self.results_box = urwid.LineBox(urwid.Padding(self.results_list, left=1, right=1), title=" RESULTS ")
        
        # Main two-panel area: Suggestions | Results
        self.main_cols = urwid.Columns(
            [
                ("weight", 2, self.suggest_box),
                ("weight", 3, self.results_box),
            ],
            dividechars=2,
        )
        self.main_cols.focus_position = 0  # focus on Suggestions column by default

        self.body_pile = urwid.Pile([
            ("pack", self.title_bar),
            ("pack", urwid.Divider(" ")),
            ("pack", self._input_line()),
            ("pack", urwid.Divider(" ")),
            ("weight", 1, self.main_cols),
            ("pack", urwid.Divider(" ")),
            ("pack", self.msg_am),
            ("pack", urwid.Divider(" ")),
            ("pack", self.hint),
        ])

        # Start focused on the input line
        self.body_pile.focus_position = 2

        super().__init__(urwid.AttrMap(self.body_pile, "bg"))

        self._set_message("Ready.")
        self._clear_results_panel()  # results must be empty at start

    # ---------- plumbing ----------
    def set_loop(self, loop):
        self.loop = loop
        if loop is not None and self._results_pipe is None:
            self._results_pipe = loop.watch_pipe(self._on_results_ready)

    def selectable(self):
        return True

    def toggle_blink(self):
        self.input.toggle_blink()

    def reset(self):
        self._exit_alias_mode(restore=False)
        self.input.value = ""
        self.input.clear_blink()
        self.input.set_focus(True)
        self.suggest_walker.clear()
        self._ensure_nonempty(self.suggest_walker)
        self._clear_results_panel()
        self._set_message("Ready.")

    def _input_line(self):
        return urwid.Columns(
            [
                ("pack", urwid.Text([("menu_text", "SEARCH: ")])),
                ("pack", urwid.Text([("brackets", "[")])),
                (self.width, self.input),
                ("pack", urwid.Text([("brackets", "]")])),
            ],
            dividechars=1,
        )

    def _set_message(self, s: str):
        self.msg.set_text(s)
        if self.on_status:
            self.on_status(s)

    def _norm(self, key: str) -> str:
        if key in ("cursor down", "down"):
            return "down"
        if key in ("cursor up", "up"):
            return "up"
        if key in ("\t", "tab"):
            return "tab"
        if key in ("ctrl m", "\r", "enter"):
            return "enter"
        return key

    def _ensure_nonempty(self, walker: urwid.SimpleFocusListWalker):
        # Urwid ListBox hates an empty walker in some focus/render paths.
        if len(walker) == 0:
            walker.append(urwid.Text(""))

    def _mark_suggestions(self, focus_pos: int):
        # Put '>' only on the focused row
        for i, w in enumerate(self.suggest_walker):
            if isinstance(w, SelectRow):
                w.set_marked(i == focus_pos)

    def _enter_suggestions_focus(self):
        self.input.set_focus(False)
        self.body_pile.focus_position = 4  # riga Columns
        try:
            self.main_cols.focus_position = 0  # forza focus sulla colonna SUGGESTIONS
        except Exception:
            pass
        try:
            if self.suggest_list.get_focus()[1] is None:
                self.suggest_list.set_focus(0)
        except Exception:
            pass

    # ---------- suggestions ----------
    def _debounced_suggest(self):
        if not self.loop:
            self._load_suggestions()
            return

        if self._debounce_handle is not None:
            try:
                self.loop.remove_alarm(self._debounce_handle)
            except Exception:
                pass
            self._debounce_handle = None

        self._debounce_handle = self.loop.set_alarm_in(0.20, lambda *_: self._load_suggestions())

    def _load_suggestions(self):
        q = self.input.value.strip()
        if not q:
            self.suggest_walker.clear()
            self._ensure_nonempty(self.suggest_walker)
            self._clear_results_panel()
            self._set_message("Ready.")
            return

        ok, titles, err = mw_suggest(self.client, q, limit=config.TTA_SEARCH_MAX_RESULTS, namespace=self.namespace)
        if not ok:
            self._set_message(f"Suggest error: {err}")
            return

        self.suggest_walker.clear()
        for t in titles:
            self.suggest_walker.append(SelectRow(t))

        self._ensure_nonempty(self.suggest_walker)

        if titles:
            try:
                self.suggest_list.set_focus(0)
                self._mark_suggestions(0)
            except Exception:
                pass
            self._set_message(f"{len(titles)} suggestion(s).")
            # Update results for the focused suggestion
            self._update_results_for_focused()
        else:
            self._clear_results_panel()
            self._set_message("No suggestions.")
            self._mark_suggestions(-1)

    # ---------- results rendering ----------
    def _clear_results_panel(self):
        # must be visually empty, not the placeholders list
        self.results_walker.clear()
        self.results_walker.append(urwid.Text(""))
        self.results_box.set_title(" RESULTS ")

    def _safe_get_prop(self, props: Dict[str, List[str]], prop_key: str) -> List[str]:
        """
        browse_properties returns keys like Has_genre, etc.
        We also try with spaces, just in case.
        """
        if prop_key in props:
            return props.get(prop_key) or []
        alt = prop_key.replace("_", " ")
        if alt in props:
            return props.get(alt) or []
        return []

    def _truncate(self, s: str, max_len: int) -> str:
        s = (s or "").strip()
        if max_len <= 0:
            return ""
        if len(s) <= max_len:
            return s
        if max_len <= 3:
            return s[:max_len]
        return s[: max_len - 3].rstrip() + "..."

    def _render_properties_panel(self, title: str, props: Dict[str, List[str]], has_annotation: bool, maxcol: Optional[int] = None, exists: bool = True):
        """
        Render aligned labels + aligned [ value ] column, with truncation to keep closing bracket on same line.
        """
        if not exists:
            self.results_walker.clear()
            self.results_walker.append(urwid.Text(title, wrap="clip"))
            self.results_walker.append(urwid.Text("", wrap="clip"))
            self.results_walker.append(urwid.Text("No tune page with this exact title.", wrap="clip"))
            self.results_walker.append(urwid.Text("Enter/K searches for the closest titles.", wrap="clip"))
            return

        # Determine label column width from labels
        label_w = max(len(lbl) for _, lbl in self.PROP_ORDER + [("Annotation", "Annotation:")])

        # panel width (if unknown, use a sane default)
        panel_w = maxcol if (maxcol and maxcol > 10) else 90
        # within LineBox+Padding there is some overhead; keep it conservative
        usable = max(20, panel_w - 6)

        # We format: "<label padded>  [ <value> ]"
        # Compute max value chars so that brackets never wrap
        value_max = max(0, usable - (label_w + 2 + len("[  ]")))  # 2 spaces before bracket

        wrap_labels = {"Appears in:", "Is also known as:"}
        lines: List[urwid.Widget] = []
        lines.append(urwid.Text(title, wrap="clip"))
        # Annotation in testa: decide se ha senso premere 'A', quindi deve
        # restare visibile anche quando i campi sotto sfondano l'altezza del pannello
        ann_lbl = "Annotation:"
        ann_val = "YES" if has_annotation else "NO"
        lines.append(urwid.Text(f"{ann_lbl:<{label_w}}  [ {ann_val} ]", wrap="clip"))
        lines.append(urwid.Text("", wrap="clip"))

        for key, lbl in self.PROP_ORDER:
            vals = self._safe_get_prop(props, key)
            value = ", ".join(v.replace("_", " ") for v in vals) if vals else ""
            if lbl in wrap_labels:
                line = urwid.Columns(
                    [
                        ("pack", urwid.Text(f"{lbl:<{label_w}}  ")),
                        ("pack", urwid.Text("[ ")),
                        ("weight", 1, urwid.Text(value, wrap="space")),
                        ("pack", urwid.Text(" ]")),
                    ],
                    dividechars=0,
                )
                lines.append(line)
            else:
                value = self._truncate(value, value_max)
                lines.append(urwid.Text(f"{lbl:<{label_w}}  [ {value} ]", wrap="clip"))

        self.results_walker.clear()
        for ln in lines:
            self.results_walker.append(ln)
        self._ensure_nonempty(self.results_walker)

    def _update_results_for_focused(self, size: Optional[Tuple[int, int]] = None):
        if size and len(size) == 2:
            self._last_size = size

        title = self._focused_suggestion()
        if not title:
            self._clear_results_panel()
            return

        cached = self._results_cache.get(title)
        if cached is not None:
            props, has_annotation, exists = cached
            self._render_properties_panel(title, props, has_annotation, maxcol=self._maxcol(), exists=exists)
            return

        # niente in cache: placeholder subito, fetch col debounce in background
        # (le frecce devono restare istantanee, le richieste HTTP non bloccano la UI)
        self._render_loading(title)

        if not self.loop or self._results_pipe is None:
            # fallback sincrono (es. loop non ancora pronto)
            self._fetch_results_sync(title)
            return

        if self._results_alarm is not None:
            try:
                self.loop.remove_alarm(self._results_alarm)
            except Exception:
                pass
            self._results_alarm = None
        self._results_alarm = self.loop.set_alarm_in(0.25, lambda *_: self._start_results_fetch(title))

    def _maxcol(self) -> Optional[int]:
        return self._last_size[0] if self._last_size else None

    def _render_loading(self, title: str):
        self.results_walker.clear()
        self.results_walker.append(urwid.Text(title, wrap="clip"))
        self.results_walker.append(urwid.Text("", wrap="clip"))
        self.results_walker.append(urwid.Text("Loading...", wrap="clip"))

    def _fetch_results(self, title: str) -> Tuple[Dict[str, List[str]], bool, bool]:
        # exists: gli alias possono non avere una pagina con quel titolo esatto
        okex, _, _ = page_preview(self.client, title)
        okp, props, _errp = browse_properties(self.client, title)
        if not okp:
            props = {}
        # Annotation existence: cheap check via preview on Annotation:Title
        okann, _, _ = page_preview(self.client, f"Annotation:{title}")
        return props, bool(okann), bool(okex)

    def _fetch_results_sync(self, title: str):
        props, has_annotation, exists = self._fetch_results(title)
        self._results_cache[title] = (props, has_annotation, exists)
        self._render_properties_panel(title, props, has_annotation, maxcol=self._maxcol(), exists=exists)

    def _start_results_fetch(self, title: str):
        self._results_alarm = None
        # il focus è cambiato durante il debounce: il nuovo focus ha già il suo alarm
        if self._focused_suggestion() != title:
            return

        self._results_seq += 1
        seq = self._results_seq

        def worker():
            props, has_annotation, exists = self._fetch_results(title)
            self._results_queue.put((seq, title, props, has_annotation, exists))
            try:
                os.write(self._results_pipe, b"1")
            except Exception:
                pass

        threading.Thread(target=worker, daemon=True).start()

    def _on_results_ready(self, _data: bytes):
        while True:
            try:
                seq, title, props, has_annotation, exists = self._results_queue.get_nowait()
            except queue.Empty:
                break
            self._results_cache[title] = (props, has_annotation, exists)
            # renderizza solo se è ancora il brano a fuoco e l'ultima richiesta partita
            if seq == self._results_seq and self._focused_suggestion() == title:
                self._render_properties_panel(title, props, has_annotation, maxcol=self._maxcol(), exists=exists)

    # ---------- also known as (alias jump) ----------
    def _aka_for_focused(self) -> List[str]:
        title = self._focused_suggestion()
        if not title:
            return []
        cached = self._results_cache.get(title)
        if cached is None:
            # K premuto prima che il fetch async sia arrivato: recupera al volo
            cached = self._fetch_results(title)
            self._results_cache[title] = cached
        vals = self._safe_get_prop(cached[0], "Is_also_known_as")
        return [v.replace("_", " ").strip() for v in vals if v and v.strip()]

    def _enter_alias_mode(self):
        aliases = self._aka_for_focused()
        if not aliases:
            self._set_message("No 'also known as' for this tune.")
            return
        if len(aliases) == 1:
            self._jump_to(aliases[0])
            return

        self._alias_saved = (
            self.input.value,
            [w.title for w in self.suggest_walker if isinstance(w, SelectRow)],
            self.suggest_list.get_focus()[1] or 0,
        )
        self._alias_mode = True
        self.suggest_walker.clear()
        for a in aliases:
            self.suggest_walker.append(SelectRow(a))
        self.suggest_box.set_title(" ALSO KNOWN AS ")
        try:
            self.suggest_list.set_focus(0)
        except Exception:
            pass
        self._mark_suggestions(0)
        # il pannello destro segue anche gli alias: si vede subito se la pagina
        # esiste, se ha annotazioni o altri AKA
        self._update_results_for_focused()
        self._set_message("Select a title: Enter jump | Esc cancel.")

    def _exit_alias_mode(self, restore: bool):
        if not self._alias_mode:
            return
        self._alias_mode = False
        self.suggest_box.set_title(" SUGGESTIONS ")
        if restore and self._alias_saved:
            value, titles, pos = self._alias_saved
            self.input.value = value
            self.suggest_walker.clear()
            for t in titles:
                self.suggest_walker.append(SelectRow(t))
            self._ensure_nonempty(self.suggest_walker)
            try:
                self.suggest_list.set_focus(pos)
                self._mark_suggestions(pos)
            except Exception:
                pass
            self._update_results_for_focused()
            self._set_message(f"{len(titles)} suggestion(s).")
        self._alias_saved = None

    def _jump_to_focused_alias(self):
        w, _pos = self.suggest_list.get_focus()
        alias = w.title if isinstance(w, SelectRow) else ""
        if alias:
            self._jump_to(alias)

    def _jump_to(self, alias_title: str):
        # il salto è una nuova ricerca: gestisce anche alias senza pagina propria
        self._exit_alias_mode(restore=False)
        self.input.value = alias_title[: self.input.width]
        self.input.clear_blink()
        self._load_suggestions()
        if len(self.suggest_walker) > 0 and isinstance(self.suggest_walker[0], SelectRow):
            self._enter_suggestions_focus()
            self._mark_suggestions(self.suggest_list.get_focus()[1] or 0)
            self._set_message(f"Jumped to: {alias_title}")
        else:
            # nessun suggerimento per l'alias: il focus deve tornare all'input,
            # altrimenti resta sulla lista vuota e la tastiera sembra morta
            self.input.set_focus(True)
            self.body_pile.focus_position = 2
            self._mark_suggestions(-1)
            self._set_message(f"Jumped to: {alias_title} (no matches, edit the search)")

    def _scroll_results(self, size, key):
        # il pannello RESULTS non è focalizzabile: scrolla la vista direttamente,
        # stimando la geometria del pannello dentro Columns/LineBox/Padding
        cols = max(20, ((size[0] - 2) * 3) // 5 - 4)
        rows = max(3, size[1] - 10)
        try:
            self.results_list.keypress((cols, rows), key)
        except Exception:
            pass

    def _focused_suggestion(self) -> str:
        w, _pos = self.suggest_list.get_focus()
        if isinstance(w, SelectRow):
            return w.title
        return ""

    # ---------- key handling ----------
    def keypress(self, size, key):
        key = self._norm(key)

        # TAB: switch focus between input and suggestions
        if key == "tab":
            if self.input.focused:
                # go to suggestions if there are real items
                if len(self.suggest_walker) > 0 and isinstance(self.suggest_walker[0], SelectRow):
                    self.input.set_focus(False)
                    try:
                        self.suggest_list.set_focus(0)
                    except Exception:
                        pass
                return None
            else:
                self.input.set_focus(True)
                return None

        # INPUT mode
        if self.input.focused:
            if key == "down":
                if len(self.suggest_walker) > 0 and isinstance(self.suggest_walker[0], SelectRow):
                    self._enter_suggestions_focus()
                    pos = self.suggest_list.get_focus()[1] or 0
                    self._mark_suggestions(pos)
                    self._update_results_for_focused(size=size)
                return None
            if key in ("page up", "page down"):
                self._scroll_results(size, key)
                return None
            res = self.input.keypress((self.width,), key)

            # se DottedInput non ha gestito il tasto (es. f1/f2/f3...), fallo bubbare
            if res is not None:
                if res == "enter":
                    return None
                return res

            # any edit triggers suggestions
            if key == "backspace" or (isinstance(key, str) and len(key) == 1):
                self._debounced_suggest()
            return None

        # SUGGESTIONS mode
        if key in ("page up", "page down"):
            self._scroll_results(size, key)
            return None

        if key in ("up", "down", "home", "end"):
            self.suggest_list.keypress(size, key)
            pos = self.suggest_list.get_focus()[1]
            if pos is None:
                pos = 0
            self._mark_suggestions(pos)
            self._update_results_for_focused(size=size)
            return None

        if key in ("esc",):
            if self._alias_mode:
                self._exit_alias_mode(restore=True)
                return None
            self.input.set_focus(True)
            self.body_pile.focus_position = 2
            self._mark_suggestions(-1)
            return None

        # K = jump to "also known as" (Enter conferma quando la lista mostra gli alias)
        if key in ("k", "K"):
            if self._alias_mode:
                self._jump_to_focused_alias()
            else:
                self._enter_alias_mode()
            return None

        if key == "enter" and self._alias_mode:
            self._jump_to_focused_alias()
            return None

        # A = open annotation (temporary implementation)
        if key in ("a", "A"):
            title = self._focused_suggestion()
            if title:
                cached = self._results_cache.get(title)
                if cached is not None:
                    has_annotation = cached[1]
                else:
                    okann, _, _ = page_preview(self.client, f"Annotation:{title}")
                    has_annotation = bool(okann)
                if has_annotation:
                    self.on_open_title(f"Annotation:{title}")
                else:
                    self._set_message("No annotation for this tune.")
            return None

        # N = new search (only when not typing)
        if key in ("n", "N"):
            self.reset()
            return None

        # Let global keys bubble up to main.py ONLY when not typing
        #if key in ("q", "Q", "m", "M", "?", "h", "H", "/", "s", "S", "c", "C"):
        #    return key

        # Let global function keys bubble up to main.py
        if key in ("f1", "f2", "f3", "f4", "f5", "f9", "f10", "esc"):
            return key

        # Anything else: let the wrapped widgets handle it (input, lists, etc.)
        return super().keypress(size, key)
