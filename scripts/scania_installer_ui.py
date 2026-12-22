"""Interface graphique de l'installateur SCANIA. Aucune règle d'installation ici.

Les contrôles, la vérification du paquet et les commandes viennent de scania_installer ;
la progression affichée est celle qu'annonce le lanceur.
"""

import queue
import sys
import threading
import time
import tkinter as tk
import tkinter.font as tkfont
import webbrowser
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from scripts import scania_installer as core
from scripts.scania_deploy_bundle import COUNTS_MARK, STAGE_MARK, STAGES

NAVY, NAVY_2, INK, MUTED = "#0B1F3A", "#16355F", "#14263D", "#5B6B7F"
WHITE, PAGE, LINE = "#FFFFFF", "#F4F6FA", "#DCE3EC"
RED, GREEN, AMBER, BLUE = "#D6001C", "#1B8A5A", "#8F5B10", "#1F4E8C"

STEPS = ("Accueil", "Prérequis", "Paquet", "Installation", "Services", "Terminé")
WELCOME, PREREQUISITES, PACKAGE, INSTALL, SERVICES, DONE = range(6)
STATES = {
    "healthy": ("ok", "Opérationnel", GREEN),
    "starting": ("running", "Démarrage", BLUE),
    "unhealthy": ("error", "En erreur", RED),
    "stopped": ("off", "Arrêté", MUTED),
    "absent": ("pending", "Absent", MUTED),
}


def assets_dir() -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / "installer_assets"


def size_label(size: int) -> str:
    return f"{size / 1024:,.0f} Kio".replace(",", " ")


class Installer(tk.Tk):
    def __init__(self, root: Path, bundle: Path | None = None):
        if sys.platform == "win32":
            import ctypes

            # Rendu net sur les écrans à 125, 150 ou 200 %.
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        super().__init__()
        self.zoom = max(self.winfo_fpixels("1i") / 96, 1.0)
        self.title("SCANIA Maintenance Intelligence · Installation")
        width, height = self.px(1080), self.px(720)
        left = max((self.winfo_screenwidth() - width) // 2, 0)
        top = max((self.winfo_screenheight() - height) // 2 - self.px(20), 0)
        self.geometry(f"{width}x{height}+{left}+{top}")
        self.minsize(self.px(980), self.px(660))
        self.configure(bg=PAGE)
        self.images: dict[str, tk.PhotoImage] = {}
        self._fonts()
        self._styles()
        self.iconphoto(True, tk.PhotoImage(file=assets_dir() / "window.png"))

        self.root_path = tk.StringVar(value=str(root))
        self.bundle_path = tk.StringVar(value=str(bundle or ""))
        self.events: queue.Queue = queue.Queue()
        self.busy = False
        self.step = WELCOME
        self.visited = {WELCOME}
        self.package: dict | None = None
        self.verified_path = ""
        self.checks_ok = False
        self.progress = core.Progress()
        self.started = 0.0
        self.elapsed = 0.0
        self.failure: core.Failure | None = None
        self.operation_name = "Installation"
        self.retry = None

        self._sidebar()
        main = tk.Frame(self, bg=PAGE)
        main.pack(side="left", fill="both", expand=True)
        self.footer = tk.Frame(main, bg=WHITE, padx=self.px(32), pady=self.px(14))
        self.footer.pack(side="bottom", fill="x")
        tk.Frame(main, bg=LINE, height=1).pack(side="bottom", fill="x")
        self.body = tk.Frame(main, bg=PAGE, padx=self.px(32), pady=self.px(24))
        self.body.pack(fill="both", expand=True)
        self.pages = [
            self._welcome(),
            self._prerequisites(),
            self._package(),
            self._installation(),
            self._services(),
            self._done(),
        ]
        self._footer()
        self.bundle_path.trace_add("write", lambda *_: self._package_changed())
        self.root_path.trace_add("write", lambda *_: self._root_changed())
        self.protocol("WM_DELETE_WINDOW", self._close)
        self.show(WELCOME)
        self.after(80, self._drain)

    # Fondations ------------------------------------------------------------------

    def px(self, value: float) -> int:
        return round(value * self.zoom)

    def _fonts(self) -> None:
        families = set(tkfont.families(self))
        text = next((f for f in ("Segoe UI", "Inter", "DejaVu Sans") if f in families), "Arial")
        mono = next(
            (f for f in ("Cascadia Mono", "Consolas", "JetBrains Mono") if f in families),
            "Courier",
        )
        self.font = lambda size, weight="normal", family=text: (
            family,
            -self.px(size),
            weight,
        )
        self.mono = mono

    def image(self, name: str) -> tk.PhotoImage | str:
        if name not in self.images:
            scale = 1 if self.zoom < 1.25 else 1.5 if self.zoom < 1.75 else 2
            path = assets_dir() / f"{name}@{scale:g}x.png"
            try:
                self.images[name] = tk.PhotoImage(master=self, file=path)
            except tk.TclError:
                # Windows peut refuser une image quand la mémoire manque : l'icône est omise
                # et redemandée au prochain affichage, sans interrompre l'opération.
                return ""
        return self.images[name]

    def _styles(self) -> None:
        style = ttk.Style(self)
        style.theme_use("clam")

        def nine(element, normal, *states, border=9, padding=0):
            style.element_create(
                element,
                "image",
                self.image(normal),
                *[(state, self.image(name)) for state, name in states],
                border=self.px(border),
                padding=padding,
                sticky="nsew",
            )

        def button(name, normal, hover, off, color, off_color):
            nine(f"{name}.face", normal, ("disabled", off), ("active", hover))
            style.layout(
                f"{name}.TButton",
                [
                    (
                        f"{name}.face",
                        {
                            "sticky": "nsew",
                            "children": [
                                (
                                    "Button.focus",
                                    {
                                        "sticky": "nsew",
                                        "children": [
                                            (
                                                "Button.padding",
                                                {
                                                    "sticky": "nsew",
                                                    "children": [
                                                        ("Button.label", {"sticky": "nsew"})
                                                    ],
                                                },
                                            )
                                        ],
                                    },
                                )
                            ],
                        },
                    )
                ],
            )
            style.configure(
                f"{name}.TButton",
                font=self.font(13, "bold"),
                foreground=color,
                background=WHITE,
                focuscolor=color,
                padding=(self.px(16), self.px(8)),
                anchor="center",
                borderwidth=0,
            )
            style.map(
                f"{name}.TButton",
                foreground=[("disabled", off_color)],
                background=[],
            )

        button("Primary", "primary", "primary_hover", "primary_off", WHITE, "#7C8A9B")
        button("Navy", "navy", "navy_hover", "primary_off", WHITE, "#7C8A9B")
        button("Secondary", "secondary", "secondary_hover", "secondary_off", INK, "#97A4B4")
        for name in ("Secondary", "Navy", "Primary"):
            style.configure(f"Page{name}.TButton", background=PAGE)
            style.layout(f"Page{name}.TButton", style.layout(f"{name}.TButton"))
            for option in ("font", "foreground", "focuscolor", "padding", "anchor", "borderwidth"):
                style.configure(
                    f"Page{name}.TButton", **{option: style.lookup(f"{name}.TButton", option)}
                )
            style.map(f"Page{name}.TButton", foreground=style.map(f"{name}.TButton", "foreground"))

        for name in ("card", "card_error", "card_ok"):
            nine(f"{name}.face", name, border=10)
            style.layout(f"{name}.TFrame", [(f"{name}.face", {"sticky": "nsew"})])
            style.configure(f"{name}.TFrame", background=PAGE)
        nine("Field.face", "field", ("focus", "field_focus"), border=8)
        style.layout(
            "Field.TEntry",
            [
                (
                    "Field.face",
                    {
                        "sticky": "nsew",
                        "children": [
                            (
                                "Entry.padding",
                                {
                                    "sticky": "nsew",
                                    "children": [("Entry.textarea", {"sticky": "nsew"})],
                                },
                            )
                        ],
                    },
                )
            ],
        )
        style.configure(
            "Field.TEntry", foreground=INK, padding=(self.px(10), self.px(8)), background=WHITE
        )
        nine("Bar.trough", "trough", border=5)
        for name in ("bar", "bar_ok", "bar_error"):
            nine(f"{name}.pbar", name, border=5)
            style.layout(
                f"{name}.Horizontal.TProgressbar",
                [
                    (
                        "Bar.trough",
                        {
                            "sticky": "nsew",
                            "children": [(f"{name}.pbar", {"side": "left", "sticky": "ns"})],
                        },
                    )
                ],
            )
            style.configure(f"{name}.Horizontal.TProgressbar", background=WHITE)
        style.layout(
            "Vertical.TScrollbar",
            [
                (
                    "Vertical.Scrollbar.trough",
                    {"sticky": "ns", "children": [("Vertical.Scrollbar.thumb", {"expand": True})]},
                )
            ],
        )
        style.configure(
            "Vertical.TScrollbar", background="#C3CEDB", troughcolor=WHITE, relief="flat"
        )
        style.configure("Vertical.TScrollbar", bordercolor=WHITE, arrowcolor=MUTED)
        style.map("Vertical.TScrollbar", background=[("disabled", WHITE)])

    def text(self, parent, value="", size=13, weight="normal", color=INK, wrap=0, **options):
        return tk.Label(
            parent,
            text=value,
            bg=options.pop("bg", parent.cget("bg") if isinstance(parent, tk.Frame) else WHITE),
            fg=color,
            font=self.font(size, weight),
            wraplength=self.px(wrap),
            justify="left",
            anchor="w",
            **options,
        )

    def card(self, parent, style="card", bg=WHITE, padx=18, pady=14) -> tuple[ttk.Frame, tk.Frame]:
        outer = ttk.Frame(parent, style=f"{style}.TFrame")
        inner = tk.Frame(outer, bg=bg)
        inner.pack(fill="both", expand=True, padx=self.px(padx), pady=self.px(pady))
        return outer, inner

    def button(self, parent, label, command, kind="Secondary") -> ttk.Button:
        return ttk.Button(
            parent, text=label, command=command, style=f"{kind}.TButton", cursor="hand2"
        )

    def _page(self, title: str, subtitle: str) -> tk.Frame:
        page = tk.Frame(self.body, bg=PAGE)
        self.text(page, title, 24, "bold", NAVY).pack(anchor="w")
        self.text(page, subtitle, 13, color=MUTED, wrap=740).pack(
            anchor="w", pady=(self.px(4), self.px(18))
        )
        return page

    # Barre latérale et pied de page ----------------------------------------------

    def _sidebar(self) -> None:
        side = tk.Frame(self, bg=NAVY, width=self.px(248))
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        tk.Label(side, image=self.image("brand-shield"), bg=NAVY).pack(pady=(self.px(28), 0))
        tk.Label(side, image=self.image("brand-wordmark"), bg=NAVY).pack(pady=(self.px(12), 0))
        tk.Frame(side, bg=RED, height=self.px(3), width=self.px(44)).pack(
            pady=(self.px(16), self.px(24))
        )
        self.step_rows = []
        for index, name in enumerate(STEPS):
            row = tk.Frame(side, bg=NAVY)
            row.pack(fill="x")
            accent = tk.Frame(row, bg=NAVY, width=self.px(4))
            accent.pack(side="left", fill="y")
            badge = tk.Label(row, bg=NAVY, font=self.font(12, "bold"), width=3)
            badge.pack(side="left", padx=(self.px(16), self.px(6)), pady=self.px(9))
            label = self.text(row, name, 14, color="#A9BBD2")
            label.pack(side="left")
            for widget in (row, badge, label):
                widget.bind("<Button-1>", lambda _event, target=index: self._jump(target))
            self.step_rows.append((row, accent, badge, label))
        self.text(side, "EMSI · Équipe 21\nGMAO simulée", 11, color="#8FA5C0").pack(
            side="bottom", anchor="w", padx=self.px(24), pady=self.px(20)
        )

    def _is_done(self, step: int) -> bool:
        """Une étape n'est cochée que si son contrôle a réellement réussi."""
        return {
            WELCOME: self.step != WELCOME,
            PREREQUISITES: self.checks_ok,
            PACKAGE: self.package is not None,
            INSTALL: self.progress.ready,
            SERVICES: self.progress.ready and DONE in self.visited,
        }.get(step, False)

    def _refresh_sidebar(self) -> None:
        for index, (row, accent, badge, label) in enumerate(self.step_rows):
            current, done = index == self.step, self._is_done(index)
            bg = NAVY_2 if current else NAVY
            color = WHITE if current or done else "#A9BBD2"
            for widget in (row, badge, label):
                widget.configure(bg=bg)
            accent.configure(bg=RED if current else bg)
            badge.configure(text="✓" if done and not current else str(index + 1), fg=color)
            label.configure(fg=color, font=self.font(14, "bold" if current else "normal"))

    def _footer(self) -> None:
        self.status = self.text(self.footer, "", 12, color=MUTED)
        self.status.pack(side="left")
        self.next_button = self.button(self.footer, "Continuer", self._next, "Primary")
        self.next_button.pack(side="right")
        self.back_button = self.button(self.footer, "Retour", self._back)
        self.back_button.pack(side="right", padx=self.px(10))

    def _refresh_footer(self) -> None:
        labels = {
            WELCOME: "Commencer",
            PACKAGE: "Continuer",
            INSTALL: "Voir les services" if self.progress.ready else "Lancer l'installation",
            SERVICES: "Terminer",
            DONE: "Fermer",
        }
        allowed = {
            PREREQUISITES: self.checks_ok,
            PACKAGE: self.package is not None,
            INSTALL: self.progress.ready
            or self.failure is not None
            or (self.package is not None and self.checks_ok),
            SERVICES: self.progress.ready,
        }.get(self.step, True)
        if self.step == INSTALL and self.failure and not self.busy:
            labels[INSTALL] = "Réessayer"
        self.next_button.configure(text=labels.get(self.step, "Continuer"))
        self.next_button.state(["!disabled" if allowed and not self.busy else "disabled"])
        self.back_button.state(["disabled" if self.busy or self.step == WELCOME else "!disabled"])

    def show(self, step: int) -> None:
        self.pages[self.step].pack_forget()
        self.step = step
        self.visited.add(step)
        self.pages[step].pack(fill="both", expand=True)
        self._refresh_sidebar()
        self._refresh_footer()
        if step == WELCOME:
            self._refresh_welcome()
        elif step == PREREQUISITES and not self.checks_ok:
            self.run_checks()
        elif step == SERVICES:
            self.refresh_services()
        elif step == DONE:
            self._refresh_done()

    def _jump(self, step: int) -> None:
        if not self.busy and (step in self.visited or self._is_done(step)):
            self.show(step)

    def _back(self) -> None:
        self.show(max(self.step - 1, WELCOME))

    def _next(self) -> None:
        if self.step == INSTALL and not self.progress.ready:
            (self.retry if self.failure else self.start_install)()
        elif self.step == DONE:
            self.destroy()
        else:
            self.show(self.step + 1)

    # Accueil ---------------------------------------------------------------------

    def _welcome(self) -> tk.Frame:
        page = self._page(
            "Installer la plateforme",
            "Ce programme vérifie votre poste, contrôle le paquet privé de l'équipe, puis démarre "
            "l'application dans Docker.",
        )
        row = tk.Frame(page, bg=PAGE)
        row.pack(fill="x")
        for column, (icon, title, detail) in enumerate(
            (
                ("shield", "Contrôlé", "Chaque fichier est comparé à son empreinte avant copie."),
                ("servers", "Local", "Huit services Docker, ouverts sur ce poste uniquement."),
                ("folder", "Sans perte", "Une réinstallation conserve la base et les décisions."),
            )
        ):
            outer, inner = self.card(row)
            outer.grid(
                row=0, column=column, sticky="nsew", padx=(0 if not column else self.px(12), 0)
            )
            row.columnconfigure(column, weight=1, uniform="cards")
            tk.Label(inner, image=self.image(icon), bg=WHITE).pack(anchor="w")
            self.text(inner, title, 14, "bold").pack(anchor="w", pady=(self.px(8), self.px(2)))
            self.text(inner, detail, 12, color=MUTED, wrap=200).pack(anchor="w")

        outer, inner = self.card(page)
        outer.pack(fill="x", pady=(self.px(16), 0))
        self.text(inner, "Dossier du projet", 13, "bold").pack(anchor="w")
        self.text(
            inner, "Copie du dépôt Git qui contient docker-compose.yml et uv.lock.", 12, color=MUTED
        ).pack(anchor="w", pady=(self.px(2), self.px(8)))
        self._path_row(inner, self.root_path, self._choose_root)

        self.existing, inner = self.card(page, "card_ok", "#EEF8F3")
        self.text(inner, "Une installation existe dans ce dossier.", 13, "bold").pack(side="left")
        self.button(inner, "Gérer les services", self._manage).pack(side="right")
        self.text(
            page,
            "Prototype de recherche. Le score C1 n'est pas une probabilité et tout ordre de "
            "travail exige une approbation humaine.",
            12,
            color=MUTED,
            wrap=740,
        ).pack(side="bottom", anchor="w")
        return page

    def _path_row(self, parent, variable, choose) -> ttk.Entry:
        row = tk.Frame(parent, bg=WHITE)
        row.pack(fill="x")
        self.button(row, "Parcourir…", choose).pack(side="right", padx=(self.px(10), 0))
        entry = ttk.Entry(row, textvariable=variable, style="Field.TEntry", font=self.font(13))
        entry.pack(side="left", fill="x", expand=True)
        return entry

    def _refresh_welcome(self) -> None:
        if core.is_installed(self.root):
            self.existing.pack(fill="x", pady=(self.px(16), 0))
        else:
            self.existing.pack_forget()

    def _manage(self) -> None:
        self.show(SERVICES)

    @property
    def root(self) -> Path:
        return Path(self.root_path.get()).resolve()

    def _choose_root(self) -> None:
        selected = filedialog.askdirectory(initialdir=self.root_path.get())
        if selected:
            self.root_path.set(selected)

    def _root_changed(self) -> None:
        self.checks_ok = False
        self.package = None
        self.visited = {WELCOME, self.step}
        self._refresh_welcome()
        self._refresh_sidebar()
        self._refresh_footer()

    # Prérequis -------------------------------------------------------------------

    def _prerequisites(self) -> tk.Frame:
        page = self._page(
            "Vérifier le poste",
            "Chaque ligne correspond à un contrôle exécuté maintenant sur cet ordinateur.",
        )
        outer, inner = self.card(page, pady=6)
        outer.pack(fill="x")
        self.check_rows = {}
        for index, (key, label) in enumerate(core.CHECKS):
            if index:
                tk.Frame(inner, bg="#EDF1F6", height=1).pack(fill="x")
            row = tk.Frame(inner, bg=WHITE)
            row.pack(fill="x", pady=self.px(9))
            icon = tk.Label(row, image=self.image("pending"), bg=WHITE)
            icon.pack(side="left", padx=(0, self.px(12)))
            link = self.button(row, "Télécharger", lambda: None)
            detail = self.text(row, "En attente", 12, color=MUTED)
            detail.pack(side="right")
            texts = tk.Frame(row, bg=WHITE)
            texts.pack(side="left", fill="x", expand=True)
            self.text(texts, label, 13, "bold").pack(anchor="w")
            hint = self.text(texts, "", 12, color=RED, wrap=430)
            self.check_rows[key] = (icon, detail, hint, link)
        self.check_button = self.button(
            page, "Vérifier à nouveau", self.run_checks, "PageSecondary"
        )
        self.check_button.pack(anchor="w", pady=(self.px(16), 0))
        return page

    def run_checks(self) -> None:
        if self.busy:
            return
        self.checks_ok = False
        for icon, detail, hint, link in self.check_rows.values():
            icon.configure(image=self.image("pending"))
            detail.configure(text="En attente", fg=MUTED)
            hint.pack_forget()
            link.pack_forget()
        self.check_rows["python"][0].configure(image=self.image("running"))

        def action(root, _log):
            failed = 0
            for check in core.iter_checks(root):
                failed += not check.ok
                self.events.put(("check", check))
            return failed

        self._work("Vérification du poste", action, self._checks_done)

    def _show_check(self, check: core.Check) -> None:
        icon, detail, hint, link = self.check_rows[check.key]
        icon.configure(image=self.image("ok" if check.ok else "error"))
        detail.configure(text=check.detail, fg=MUTED if check.ok else RED)
        if not check.ok and check.hint:
            hint.configure(text=check.hint.split(" : https://")[0].rstrip(".") + ".")
            hint.pack(anchor="w", pady=(self.px(2), 0))
        if not check.ok and check.url:
            link.configure(command=lambda: webbrowser.open(check.url))
            link.pack(side="right", padx=(self.px(12), 0), before=detail)
        keys = [key for key, _ in core.CHECKS]
        following = keys.index(check.key) + 1
        if following < len(keys):
            self.check_rows[keys[following]][0].configure(image=self.image("running"))

    def _checks_done(self, failed: int) -> None:
        self.checks_ok = not failed
        self.status.configure(
            text="Le poste est prêt."
            if not failed
            else f"{failed} contrôle à corriger."
            if failed == 1
            else f"{failed} contrôles à corriger."
        )

    # Paquet ----------------------------------------------------------------------

    def _package(self) -> tk.Frame:
        page = self._page(
            "Choisir le paquet",
            "Le paquet ZIP est transmis par l'équipe, séparément du dépôt. Il contient le "
            "modèle C1, les relevés de démonstration et, selon la version, le modèle RUL.",
        )
        outer, inner = self.card(page)
        outer.pack(fill="x")
        self.text(inner, "Paquet privé (.zip)", 13, "bold").pack(anchor="w", pady=(0, self.px(8)))
        self._path_row(inner, self.bundle_path, self._choose_bundle)
        self.verify_button = self.button(
            inner, "Vérifier l'authenticité", self.verify_package, "Navy"
        )
        self.verify_button.pack(anchor="w", pady=(self.px(12), 0))
        self.package_result = tk.Frame(page, bg=PAGE)
        self.package_result.pack(fill="x", pady=(self.px(16), 0))
        return page

    def _choose_bundle(self) -> None:
        selected = filedialog.askopenfilename(filetypes=[("Paquet SCANIA", "*.zip")])
        if selected:
            self.bundle_path.set(selected)

    def _package_changed(self) -> None:
        self.package = None
        self.failure = None
        for child in self.package_result.winfo_children():
            child.destroy()
        self._refresh_footer()

    def verify_package(self) -> None:
        self._package_changed()
        bundle = Path(self.bundle_path.get())

        def action(root, log):
            info = core.describe_package(root, bundle)
            log("Intégrité vérifiée : " + info["kind"])
            return info

        self._work("Vérification des empreintes", action, self._package_ok, self._package_failed)

    def _package_ok(self, info: dict) -> None:
        self.package = info
        outer, inner = self.card(self.package_result, "card_ok", "#EEF8F3")
        outer.pack(fill="x")
        head = tk.Frame(inner, bg="#EEF8F3")
        head.pack(fill="x", pady=(0, self.px(10)))
        tk.Label(head, image=self.image("ok"), bg="#EEF8F3").pack(side="left")
        self.text(head, "Paquet authentique", 15, "bold", GREEN).pack(side="left", padx=self.px(10))
        table = tk.Frame(inner, bg="#EEF8F3")
        table.pack(fill="x")
        rows = (
            ("Contenu", info["kind"]),
            ("Véhicules", str(info["vehicles"])),
            ("Fichiers vérifiés", str(info["files"])),
            ("Taille", size_label(info["size"])),
            ("SHA-256", info["sha256"]),
        )
        for index, (name, value) in enumerate(rows):
            self.text(table, name, 12, color=MUTED).grid(
                row=index, column=0, sticky="w", pady=self.px(2), padx=(0, self.px(24))
            )
            label = self.text(table, value, 12, "bold")
            if name == "SHA-256":
                label.configure(font=self.font(11, family=self.mono))
            label.grid(row=index, column=1, sticky="w")
        self.status.configure(text="Paquet vérifié. Aucun fichier n'a encore été copié.")

    def _package_failed(self, failure: core.Failure) -> None:
        self._error_card(self.package_result, failure)
        self.status.configure(text="Paquet refusé.")

    def _error_card(self, parent, failure: core.Failure, wrap=640) -> ttk.Frame:
        bg = "#FDF1F2"
        outer, inner = self.card(parent, "card_error", bg)
        outer.pack(fill="x")
        tk.Label(inner, image=self.image("error"), bg=bg).pack(side="left", anchor="n")
        body = tk.Frame(inner, bg=bg)
        body.pack(side="left", fill="x", expand=True, padx=(self.px(12), 0))
        self.text(body, failure.title, 15, "bold", RED).pack(anchor="w")
        self.text(body, failure.message, 13, wrap=wrap).pack(anchor="w", pady=(self.px(4), 0))
        self.text(body, "À faire : " + failure.advice, 13, "bold", wrap=wrap).pack(
            anchor="w", pady=(self.px(8), 0)
        )
        return outer

    # Installation ----------------------------------------------------------------

    def _installation(self) -> tk.Frame:
        page = self._page(
            "Installer et démarrer",
            "La première installation télécharge et construit l'image : comptez plusieurs minutes.",
        )
        outer, inner = self.card(page)
        outer.pack(fill="x")
        head = tk.Frame(inner, bg=WHITE)
        head.pack(fill="x")
        self.stage_label = self.text(head, "Prêt à installer", 14, "bold")
        self.stage_label.pack(side="left")
        self.clock = self.text(head, "", 13, color=MUTED)
        self.clock.pack(side="right")
        self.bar = ttk.Progressbar(
            inner, maximum=1.0, mode="determinate", style="bar.Horizontal.TProgressbar"
        )
        self.bar.pack(fill="x", pady=(self.px(10), self.px(6)))
        self.stage_note = self.text(inner, "0 étape terminée sur 9", 12, color=MUTED)
        self.stage_note.pack(anchor="w")
        self.install_error = tk.Frame(page, bg=PAGE)
        self.install_error.pack(fill="x")

        split = tk.Frame(page, bg=PAGE)
        split.pack(fill="both", expand=True, pady=(self.px(14), 0))
        outer, inner = self.card(split, padx=16, pady=10)
        outer.pack(side="left", fill="y")
        self.stage_rows = []
        for name in STAGES:
            row = tk.Frame(inner, bg=WHITE)
            row.pack(fill="x", pady=self.px(4))
            icon = tk.Label(row, image=self.image("pending"), bg=WHITE)
            icon.pack(side="left")
            label = self.text(row, name, 13, color=MUTED)
            label.pack(side="left", padx=(self.px(10), self.px(6)))
            self.stage_rows.append((icon, label))
        outer, inner = self.card(split, padx=14, pady=12)
        outer.pack(side="left", fill="both", expand=True, padx=(self.px(14), 0))
        head = tk.Frame(inner, bg=WHITE)
        head.pack(fill="x", pady=(0, self.px(8)))
        self.text(head, "Journal", 13, "bold").pack(side="left")
        self.button(head, "Enregistrer…", self._save_log).pack(side="right")
        scroll = ttk.Scrollbar(inner, orient="vertical")
        scroll.pack(side="right", fill="y")
        self.output = tk.Text(
            inner,
            wrap="word",
            state="disabled",
            bg=WHITE,
            fg=INK,
            relief="flat",
            highlightthickness=0,
            height=4,
            width=20,
            spacing1=self.px(2),
            font=self.font(11, family=self.mono),
            yscrollcommand=scroll.set,
        )
        self.output.pack(side="left", fill="both", expand=True)
        scroll.configure(command=self.output.yview)
        self.output.tag_configure("stage", foreground=BLUE, font=self.font(12, "bold"))
        self.output.tag_configure("command", foreground=MUTED)
        self.output.tag_configure("error", foreground=RED)
        self.output.tag_configure("ok", foreground=GREEN, font=self.font(12, "bold"))
        return page

    def start_install(self) -> None:
        bundle = Path(self.bundle_path.get())
        self._launch("Installation", lambda root, log: core.install(root, bundle, log))

    def _launch(self, label, operation) -> None:
        """Lance le lanceur verrouillé ; seule sa sortie fait avancer la barre."""
        if self.busy:
            return
        self.failure = None
        self.operation_name = label
        self.retry = lambda: self._launch(label, operation)
        self.progress = core.Progress()
        self.started = time.monotonic()
        self.show(INSTALL)
        for child in self.install_error.winfo_children():
            child.destroy()
        self.install_error.configure(height=1)
        self.output.configure(state="normal")
        self.output.delete("1.0", "end")
        self.output.configure(state="disabled")
        self._show_progress()
        self._work(label + " en cours", operation, self._install_done, self._install_failed)
        self._tick()

    def _tick(self) -> None:
        if self.busy and self.step == INSTALL:
            self.elapsed = time.monotonic() - self.started
            self._show_clock()
            self.after(500, self._tick)

    def _show_clock(self) -> None:
        minutes, seconds = divmod(int(self.elapsed), 60)
        self.clock.configure(text=f"{minutes:02d} min {seconds:02d} s")

    def _show_progress(self) -> None:
        state = self.progress
        kind = "bar_error" if self.failure else "bar_ok" if state.ready else "bar"
        self.bar.configure(value=state.fraction, style=f"{kind}.Horizontal.TProgressbar")
        finished = len(STAGES) if state.ready else max(state.stage - 1, 0)
        if state.ready:
            title = f"{self.operation_name} : terminé"
        elif self.failure:
            title = f"{self.operation_name} : interrompu"
        elif state.stage:
            title = f"Étape {state.stage} sur {len(STAGES)} · {STAGES[state.stage - 1]}"
        else:
            title = "Contrôles préalables"
        self.stage_label.configure(text=title)
        plural = "s" if finished > 1 else ""
        note = f"{finished} étape{plural} terminée{plural} sur {len(STAGES)}"
        self.stage_note.configure(text=note + (f" · {state.note}" if state.note else ""))
        for index, (icon, label) in enumerate(self.stage_rows, 1):
            current = index == state.stage and not state.ready
            name = "pending"
            if state.ready or index < state.stage:
                name = "ok"
            elif current:
                name = "error" if self.failure else "running"
            icon.configure(image=self.image(name))
            label.configure(
                fg=MUTED if name == "pending" else INK,
                font=self.font(13, "bold" if current else "normal"),
            )

    def _install_done(self, _result) -> None:
        self.elapsed = time.monotonic() - self.started
        self._show_clock()
        if not self.progress.ready:
            self._install_failed(core.explain(""))
            return
        self._show_progress()
        self.status.configure(text="Les services répondent et les comptages sont complets.")

    def _install_failed(self, failure: core.Failure) -> None:
        self.failure = failure
        self._show_progress()
        outer = self._error_card(self.install_error, failure)
        outer.pack_configure(pady=(self.px(12), 0))
        self.status.configure(text="Aucune donnée existante n'a été supprimée.")
        self.update_idletasks()
        self.output.see("end")

    def _append(self, line: str) -> None:
        if line.startswith(COUNTS_MARK):
            return
        tag = ""
        if line.startswith(STAGE_MARK):
            _, number, name = line.split(" ", 2)
            line, tag = f"Étape {number} · {name}", "stage"
        elif line.startswith("$ "):
            tag = "command"
        elif line == core.READY:
            tag = "ok"
        elif "error" in line.lower() or "failed" in line.lower():
            tag = "error"
        at_end = self.output.yview()[1] > 0.98
        self.output.configure(state="normal")
        self.output.insert("end", line + "\n", tag)
        self.output.configure(state="disabled")
        if at_end:
            self.output.see("end")

    def _save_log(self) -> None:
        target = filedialog.asksaveasfilename(
            defaultextension=".txt", initialfile="journal-installation-scania.txt"
        )
        if target:
            Path(target).write_text(self.output.get("1.0", "end"), encoding="utf-8")

    # Services --------------------------------------------------------------------

    def _services(self) -> tk.Frame:
        page = self._page(
            "État des services", "État renvoyé par Docker au moment de l'actualisation."
        )
        outer, inner = self.card(page, pady=8)
        outer.pack(fill="x")
        self.service_rows = {}
        grid = tk.Frame(inner, bg=WHITE)
        grid.pack(fill="x")
        for column, (title, weight) in enumerate(
            (("", 0), ("Service", 2), ("Rôle", 3), ("État", 2), ("Port", 1))
        ):
            self.text(grid, title, 12, "bold", MUTED).grid(
                row=0, column=column, sticky="w", pady=self.px(6), padx=(0, self.px(12))
            )
            grid.columnconfigure(column, weight=weight, minsize=self.px(90 if column else 34))
        for index, (name, role) in enumerate(core.SERVICES.items(), 1):
            tk.Frame(grid, bg="#EDF1F6", height=1).grid(
                row=2 * index - 1, column=0, columnspan=5, sticky="ew"
            )
            cells = [
                tk.Label(grid, image=self.image("pending"), bg=WHITE),
                self.text(grid, name, 13, "bold"),
                self.text(grid, role, 13, color=MUTED),
                self.text(grid, "Non lu", 13, color=MUTED, width=13),
                self.text(grid, "", 13, color=MUTED),
            ]
            for column, cell in enumerate(cells):
                cell.grid(
                    row=2 * index, column=column, sticky="w", pady=self.px(7), padx=(0, self.px(12))
                )
            self.service_rows[name] = cells
        row = tk.Frame(page, bg=PAGE)
        row.pack(fill="x", pady=(self.px(16), 0))
        self.service_buttons = [
            self.button(row, "Actualiser", self.refresh_services, "PageSecondary"),
            self.button(row, "Redémarrer", self.restart_services, "PageSecondary"),
            self.button(row, "Arrêter", self.stop_services, "PageSecondary"),
        ]
        for button in self.service_buttons:
            button.pack(side="left", padx=(0, self.px(10)))
        self.text(row, "Les données sont conservées à l'arrêt.", 12, color=MUTED).pack(side="left")
        self.service_error = tk.Frame(page, bg=PAGE)
        self.service_error.pack(fill="x", pady=(self.px(14), 0))
        return page

    def refresh_services(self) -> None:
        self._service_action(
            "Lecture de l'état des services", lambda root, _log: core.service_health(root)
        )

    def stop_services(self) -> None:
        def action(root, log):
            core.stop(root, log)
            return core.service_health(root)

        self._service_action("Arrêt des services", action)

    def restart_services(self) -> None:
        self._launch("Redémarrage", core.restart)

    def _service_action(self, label, action) -> None:
        for child in self.service_error.winfo_children():
            child.destroy()
        self.service_error.configure(height=1)
        self._work(label, action, self._show_services, self._services_failed)

    def _show_services(self, services: list[core.ServiceState]) -> None:
        for service in services:
            icon, _name, _role, state, port = self.service_rows[service.name]
            image, label, color = STATES[service.state]
            icon.configure(image=self.image(image))
            state.configure(text=label, fg=color)
            running = service.state not in ("absent", "stopped")
            port.configure(text=service.port or ("interne" if running else "–"))
        healthy = sum(s.state == "healthy" for s in services)
        plural = "s" if healthy > 1 else ""
        self.status.configure(
            text=f"{healthy} service{plural} opérationnel{plural} sur {len(services)}"
        )

    def _services_failed(self, failure: core.Failure) -> None:
        self._error_card(self.service_error, failure)

    # Terminé ---------------------------------------------------------------------

    def _done(self) -> tk.Frame:
        page = tk.Frame(self.body, bg=PAGE)
        tk.Label(page, image=self.image("ok_big"), bg=PAGE).pack(pady=(self.px(16), self.px(12)))
        self.text(page, "SCANIA est prêt", 26, "bold", NAVY).pack()
        self.done_text = self.text(page, "", 13, color=MUTED)
        self.done_text.pack(pady=(self.px(4), self.px(20)))
        row = tk.Frame(page, bg=PAGE)
        row.pack(fill="x")
        self.done_values = []
        for column, name in enumerate(("Véhicules", "Relevés", "Scores")):
            outer, inner = self.card(row)
            outer.grid(
                row=0, column=column, sticky="nsew", padx=(0 if not column else self.px(12), 0)
            )
            row.columnconfigure(column, weight=1, uniform="counts")
            value = self.text(inner, "", 28, "bold", NAVY)
            value.pack(anchor="w")
            self.text(inner, name, 13, color=MUTED).pack(anchor="w")
            self.done_values.append(value)
        outer, inner = self.card(page)
        outer.pack(fill="x", pady=(self.px(16), 0))
        self.text(inner, "Ouvrir", 13, "bold").pack(anchor="w", pady=(0, self.px(10)))
        links = tk.Frame(inner, bg=WHITE)
        links.pack(fill="x")
        for name, kind in (("SCANIA", "Primary"), ("Grafana", "Navy"), ("MLflow", "Navy")):
            url = core.URLS[name]
            self.button(links, name, lambda target=url: webbrowser.open(target), kind).pack(
                side="left", padx=(0, self.px(10))
            )
        self.text(
            inner,
            "Pour approuver une proposition, utilisez le jeton personnel enregistré dans "
            "artifacts/deployment/.scania-approver-token. Ne le partagez pas et ne l'affichez pas "
            "pendant une présentation.",
            12,
            color=MUTED,
            wrap=720,
        ).pack(anchor="w", pady=(self.px(14), 0))
        return page

    def _refresh_done(self) -> None:
        for value, count in zip(self.done_values, self.progress.counts or ("–",) * 3, strict=True):
            value.configure(text=str(count))
        minutes, seconds = divmod(int(self.elapsed), 60)
        self.done_text.configure(
            text=f"Services démarrés et comptages contrôlés en {minutes} min {seconds:02d} s."
        )
        self.status.configure(text="")

    # Travail en arrière-plan -----------------------------------------------------

    def _work(self, label, operation, done, failed=None) -> None:
        if self.busy:
            return
        self.busy = True
        self.status.configure(text=label + "…")
        self._refresh_footer()
        for button in (self.check_button, self.verify_button, *self.service_buttons):
            button.state(["disabled"])
        root = self.root

        def worker():
            try:
                result = operation(root, lambda line: self.events.put(("log", line)))
                self.events.put(("done", (done, result)))
            except Exception as exc:
                tail = getattr(exc, "tail", None)
                failure = core.explain("\n".join(tail) if tail else str(exc))
                self.events.put(("done", (failed or self._show_failure, failure)))

        threading.Thread(target=worker, daemon=True).start()

    def _show_failure(self, failure: core.Failure) -> None:
        messagebox.showerror(failure.title, f"{failure.message}\n\n{failure.advice}")

    def _drain(self) -> None:
        # Une erreur d'affichage ne doit jamais arrêter la lecture des événements :
        # la fenêtre resterait bloquée sur « en cours ».
        try:
            self._handle_events()
        finally:
            self.after(80, self._drain)

    def _handle_events(self) -> None:
        # Lot borné : l'interface reste fluide pendant la construction de l'image.
        for _ in range(200):
            try:
                kind, value = self.events.get_nowait()
            except queue.Empty:
                break
            if kind == "log":
                self._append(value)
                if self.step == INSTALL:
                    self.progress.feed(value)
                    self._show_progress()
            elif kind == "check":
                self._show_check(value)
            else:
                self.busy = False
                for button in (self.check_button, self.verify_button, *self.service_buttons):
                    button.state(["!disabled"])
                callback, result = value
                callback(result)
                self._refresh_footer()
                self._refresh_sidebar()

    def _close(self) -> None:
        if self.busy and not messagebox.askyesno(
            "Opération en cours",
            "Fermer cette fenêtre n'interrompt pas les commandes Docker déjà lancées.\n\n"
            "Fermer quand même ?",
        ):
            return
        self.destroy()
