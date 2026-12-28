#!/usr/bin/env python3
"""Coach KCD2: overlay sopra il gioco in streaming. Legge lo schermo, non invia nessun input."""
import os, threading, time

import objc
from AppKit import (NSApplication, NSApplicationActivationPolicyAccessory, NSBackingStoreBuffered, NSColor,
                    NSFont, NSMenu, NSMenuItem, NSPanel, NSScreen, NSStatusBar, NSTextField)
from Foundation import NSMakeRect, NSObject, NSTimer
from GameController import GCController
from PyObjCTools import AppHelper

import brain, game, hotkey

BORDERLESS, NONACTIVATING = 0, 1 << 7
ALL_SPACES, STATIONARY, FULLSCREEN_AUX = 1 << 0, 1 << 4, 1 << 8
ABOVE_FULLSCREEN = 1000
BOTTOM_CORNERS = 1 | 2  # angoli in basso, coordinate non ribaltate
KIND = {"tip": "⚔️", "drop": "💰", "power": "⚡"}
WIDTH = 520
WING = 64


class Overlay:
    """Isola attorno al notch: chiusa mostra solo lo stemma, aperta mostra le schede."""

    def __init__(self):
        self.panel = NSPanel.alloc().initWithContentRect_styleMask_backing_defer_(
            NSMakeRect(0, 0, 300, 32), BORDERLESS | NONACTIVATING, NSBackingStoreBuffered, False)
        p = self.panel
        p.setLevel_(ABOVE_FULLSCREEN)
        p.setCollectionBehavior_(ALL_SPACES | STATIONARY | FULLSCREEN_AUX)
        p.setIgnoresMouseEvents_(True)
        p.setHidesOnDeactivate_(False)
        p.setOpaque_(False)
        p.setHasShadow_(False)
        p.setBackgroundColor_(NSColor.clearColor())
        view = p.contentView()
        view.setWantsLayer_(True)
        view.layer().setBackgroundColor_(NSColor.blackColor().CGColor())
        view.layer().setCornerRadius_(14)
        view.layer().setMaskedCorners_(BOTTOM_CORNERS)
        self.label = self._label(15)
        self.badge = self._label(13)
        self.text = "⚔︎ Coach attivo\n⌘H apri/chiudi · View+Y aiuto · View+X golden drop · View+B power-up"
        self.expanded, self.sticky, self.in_game, self.until = False, False, False, 0

    def _label(self, size):
        label = NSTextField.wrappingLabelWithString_("")
        label.setTextColor_(NSColor.whiteColor())
        label.setFont_(NSFont.systemFontOfSize_(size))
        self.panel.contentView().addSubview_(label)
        return label

    def _notch(self):
        """(schermo, altezza della fascia in alto, larghezza del notch)."""
        screen = NSScreen.screens()[0]
        frame, top = screen.frame(), screen.safeAreaInsets().top
        if not top:
            return frame, 26, 180  # schermo senza notch: linguetta in alto al centro
        width = frame.size.width - screen.auxiliaryTopLeftArea().size.width - screen.auxiliaryTopRightArea().size.width
        return frame, top, width

    def _place(self):
        frame, top, notch = self._notch()
        if self.expanded:
            width = max(WIDTH, notch + 2 * WING)
            self.label.setStringValue_(self.text)
            body = self.label.cell().cellSizeForBounds_(NSMakeRect(0, 0, width - 32, 2000)).height
            height = top + body + 22
        else:
            width, height, body = notch + 2 * WING, top, 0
        self.panel.setFrame_display_(NSMakeRect(frame.origin.x + (frame.size.width - width) / 2,
                                                frame.origin.y + frame.size.height - height,
                                                width, height), True)
        self.label.setHidden_(not self.expanded)
        if self.expanded:
            self.label.setFrame_(NSMakeRect(16, 12, width - 32, body))
        # Lo stemma sta nell'ala sinistra, accanto al notch.
        self.badge.setStringValue_("⚔︎ ⌘H")
        self.badge.setFrame_(NSMakeRect((width - notch) / 2 - WING + 12, height - top + (top - 18) / 2, WING - 12, 18))
        if self.expanded or self.in_game:
            self.panel.orderFrontRegardless()
        else:
            self.panel.orderOut_(None)

    def show(self, text, sticky=False):
        self.text, self.expanded, self.sticky = text, True, sticky
        self.until = time.time() + game.CONFIG["card_seconds"]
        self._place()

    def hide(self):
        self.expanded = self.sticky = False
        self._place()

    def toggle(self):
        """⌘H: aperta resta finché non lo ripremi."""
        self.hide() if self.expanded else self.show(self.text, sticky=True)

    def tick(self, in_game):
        left = self.in_game and not in_game
        changed = in_game != self.in_game
        self.in_game = in_game
        expired = self.expanded and not self.sticky and time.time() > self.until
        if expired or (left and self.sticky):
            self.hide()
        elif changed:
            self._place()


def card_text(cards, header=""):
    body = "\n\n".join(f'{KIND[c["kind"]]} {c["title"].upper()}\n{c["text"]}' for c in cards)
    return f"{header}\n\n{body}" if header else body


class Coach(NSObject):
    def init(self):
        self = objc.super(Coach, self).init()
        self.overlay = Overlay()
        self.tracker = game.DeathTracker()
        self.hotkey = hotkey.HotKey(self.overlay.toggle)
        self.learned = game.learned_lines()
        self.seen, self.index = set(), {"drop": -1, "power": -1}
        self.busy, self.thinking, self.paused = False, False, False
        self.last_ai, self.held, self.last_lines, self.pads = 0, set(), [], 0
        self.use_ai = os.environ.get("COACH_AI", "1") != "0" and brain.ai_available()
        return self

    # --- scansione schermo ---------------------------------------------------
    def scan_(self, _):
        if self.busy or self.paused:
            return
        self.busy = True
        threading.Thread(target=self._scan, daemon=True).start()

    def _scan(self):
        try:
            window = game.front_game_window(os.getpid())
            jpeg = window and game.capture(window)
            if not jpeg:
                return
            lines = game.ocr(jpeg)
            self.last_lines = lines
            dead = game.is_death_screen(lines, self.learned)
            if self.tracker.feed(jpeg, lines, dead):
                print(f"[coach] {len(self.tracker.deaths)} morti ravvicinate: consiglio")
                AppHelper.callAfter(self.help, f"{len(self.tracker.deaths)} morti in poco: prova così")
        finally:
            self.busy = False

    def watch_(self, _):
        """⌘H è nostra solo col gioco davanti; altrove resta "Nascondi" di macOS."""
        in_game = game.front_game_window(os.getpid()) is not None
        self.hotkey.set(in_game)
        self.overlay.tick(in_game)

    # --- azioni ---------------------------------------------------------------
    @objc.python_method
    def help(self, header):
        if self.thinking:
            return
        self.thinking = True
        self.overlay.show("🧠 Guardo cosa è successo…")
        use_ai = self.use_ai and time.time() - self.last_ai > game.CONFIG["ai_cooldown_seconds"]
        threading.Thread(target=self._help, args=(header, use_ai), daemon=True).start()

    @objc.python_method
    def _help(self, header, use_ai):
        try:
            frames, text = self.tracker.context()
            if not frames:
                AppHelper.callAfter(self.overlay.show, "Non vedo la finestra del gioco.\nPortala davanti e riprova.")
                return
            if use_ai and frames:
                self.last_ai = time.time()
            situation, cards, source = brain.choose(frames, text, self.seen, use_ai)
            print(f"[coach] {source}: {situation} -> {[c['id'] for c in cards]}")
            note = header if source == "ai" else f"{header} (senza AI)"
            AppHelper.callAfter(self.overlay.show, card_text(cards, note))
        finally:
            self.thinking = False

    @objc.python_method
    def next_of(self, kind):
        pool = [c for c in brain.CARDS if c["kind"] == kind]
        self.index[kind] = (self.index[kind] + 1) % len(pool)
        label = "Golden drop" if kind == "drop" else "Power-up"
        self.overlay.show(card_text([pool[self.index[kind]]], f"{label} {self.index[kind] + 1}/{len(pool)}"))

    @objc.python_method
    def mark_death(self):
        # Dal menu la finestra di gioco può non essere più davanti: si usa l'ultima lettura.
        n = game.learn_death_screen(self.last_lines)
        self.learned = game.learned_lines()
        self.overlay.show(f"☠️ Schermata di morte imparata ({n} righe)." if n
                          else "Non ho letto testo: riprova con la schermata di morte davanti.")

    def toggle_(self, _): self.overlay.toggle()
    def helpNow_(self, _): self.help("Consiglio per adesso")
    def drop_(self, _): self.next_of("drop")
    def power_(self, _): self.next_of("power")
    def mark_(self, _): self.mark_death()
    def hide_(self, _): self.overlay.hide()

    def pause_(self, item):
        self.paused = not self.paused
        item.setState_(1 if self.paused else 0)

    # --- joypad: tieni View e premi un tasto ---------------------------------
    def pad_(self, _):
        pressed = set()
        controllers = GCController.controllers()
        if len(controllers) != self.pads:
            self.pads = len(controllers)
            print(f"[pad] collegati: {[str(c.vendorName()) for c in controllers]}")
        for controller in controllers:
            pad = controller.extendedGamepad()
            if not pad or not pad.buttonOptions() or not pad.buttonOptions().isPressed():
                continue
            buttons = {"Y": pad.buttonY(), "X": pad.buttonX(), "B": pad.buttonB(),
                       "A": pad.buttonA(), "MENU": pad.buttonMenu()}
            pressed |= {name for name, b in buttons.items() if b.isPressed()}
        actions = {"Y": self.helpNow_, "X": self.drop_, "B": self.power_, "A": self.hide_, "MENU": self.mark_}
        for name in pressed - self.held:
            print(f"[pad] View+{name}")
            actions[name](None)
        self.held = pressed


def main():
    app = NSApplication.sharedApplication()
    app.setActivationPolicy_(NSApplicationActivationPolicyAccessory)
    GCController.setShouldMonitorBackgroundEvents_(True)
    coach = Coach.alloc().init()

    status = NSStatusBar.systemStatusBar().statusItemWithLength_(-1)
    status.button().setTitle_("⚔︎ Coach")
    menu = NSMenu.alloc().init()
    for title, action in (("Apri/chiudi (⌘H in gioco)", "toggle:"), ("Aiuto ora (View+Y)", "helpNow:"), ("Golden drop (View+X)", "drop:"),
                          ("Power-up (View+B)", "power:"), ("Chiudi (View+A)", "hide:"),
                          ("Questa è la schermata di morte (View+Menu)", "mark:"), ("Pausa", "pause:"),
                          ("Esci", "terminate:")):
        item = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(title, action, "")
        item.setTarget_(app if action == "terminate:" else coach)
        menu.addItem_(item)
    status.setMenu_(menu)

    every = NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_
    every(game.CONFIG["scan_seconds"], coach, "scan:", None, True)
    every(0.1, coach, "pad:", None, True)
    every(0.3, coach, "watch:", None, True)

    print(f"[coach] pronto. AI: {'claude ' + brain.MODEL if coach.use_ai else 'no (solo schede locali)'}")
    coach.overlay.show(coach.overlay.text)
    AppHelper.runEventLoop(installInterrupt=True)


if __name__ == "__main__":
    main()
