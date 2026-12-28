#!/usr/bin/env python3
"""Prova headless: scene sintetiche dentro il codice vero, senza finestre né cattura dello schermo.

    uv run --with-requirements requirements.txt python sim.py          (usa l'AI, consuma quota)
"""
import io, os, sys, tempfile, time
from pathlib import Path

from AppKit import NSApplication
from PIL import Image, ImageDraw, ImageFont

import brain, coach, game

FONTS = "/System/Library/Fonts/Supplemental/"
game.LEARNED = Path(tempfile.mkdtemp()) / "death.json"      # non tocca la calibrazione vera
game.CONFIG["ai_cooldown_seconds"] = 0
coach.AppHelper.callAfter = lambda f, *a: f(*a)
coach.Overlay._place = lambda self: None                    # nessuna finestra a schermo


def scene(lines, bg=(32, 44, 28), color="white", font="Georgia.ttf", size=40):
    img = Image.new("RGB", (1280, 720), bg)
    d = ImageDraw.Draw(img)
    f = ImageFont.truetype(FONTS + font, size)
    for i, line in enumerate(lines):
        d.text((640, 220 + i * size * 2), line, font=f, fill=color, anchor="mm")
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=70)
    return buf.getvalue()


def dead(text="YOU ARE DEAD"):
    return scene([text], bg=(5, 0, 0), color=(170, 20, 20), size=80)


def play(frames, c):
    """Fa leggere al coach una sequenza di schermate. Ritorna le schede mostrate."""
    shown = []
    c.overlay.show = lambda text, sticky=False: shown.append(text)
    for jpeg in frames:
        game.front_game_window = lambda *_: 1
        game.capture = lambda *_, j=jpeg: j
        c._scan()
        while c.thinking:
            time.sleep(0.2)
    return [t for t in shown if not t.startswith("🧠")]


SCENARIOS = {
    "banditi EN": (["Three bandits surround you", "Your stamina is empty"], {"combat_group", "bandit_camp"}),
    "banditi IT": (["Tre banditi ti circondano", "Stamina esaurita"], {"combat_group", "bandit_camp"}),
    "duello": (["Duel: Tomcat blocks and counters you", "Master Strike!"], {"combat_duel"}),
    "scasso": (["LOCKPICKING - Chest (Hard)", "Your lockpick broke"], {"lockpicking"}),
    "ferite": (["You are bleeding heavily", "Right arm and torso injured", "No enemies nearby"], {"health"}),
}


def main(runs):
    NSApplication.sharedApplication()
    use_ai = runs > 0 and brain.ai_available()
    rows = []

    def check(name, ok, got):
        rows.append(ok)
        print(f"{'PASS' if ok else 'FAIL'}  {name:34} {got}")

    for name, (lines, expected) in SCENARIOS.items():
        for run in range(1, max(runs, 1) + 1):
            c = coach.Coach.alloc().init()
            c.use_ai = use_ai
            picked = {}
            real = brain.choose
            def spy(*a, **k):
                t = time.time(); r = real(*a, **k)
                picked.update(situation=r[0], ids=[x["id"] for x in r[1]], source=r[2], s=time.time() - t)
                return r
            brain.choose = spy
            live = scene(lines)
            one = play([live] * 4 + [dead()] * 2, c)
            two = play([live] * 4 + [dead()] * 3, c)
            brain.choose = real
            ok = not one and len(two) == 1 and (not use_ai or (picked["source"] == "ai" and picked["situation"] in expected))
            check(f"{name} #{run}", ok, f"1a morte: {len(one)} schede, 2a: {len(two)} | "
                  f"{picked.get('source')} {picked.get('situation')} {picked.get('ids')} {picked.get('s', 0):.1f}s")

    # Negativi: niente di tutto questo è una morte.
    for name, lines in {"inventario": ["Inventory", "Saviour Schnapps x2", "Carry weight 40/80"],
                        "dialogo con 'sei morto'": ["Se entri lì sei morto, ragazzo", "1. Accetta  2. Rifiuta"],
                        "menu di pausa": ["Resume", "Load game", "Settings", "Quit"]}.items():
        c = coach.Coach.alloc().init()
        s = scene(lines)
        out = play([s, s, scene(["Trosky"]), scene(["Trosky"]), s, s], c)
        check("negativo: " + name, not out and not c.tracker.deaths, f"morti contate: {len(c.tracker.deaths)}")

    # Schermata con testo sconosciuto: si insegna una volta (View+Menu) e poi la riconosce.
    c = coach.Coach.alloc().init()
    c.use_ai = False
    odd = scene(["La tua storia finisce qui", "Carica ultimo salvataggio"], bg=(0, 0, 0))
    before = play([scene(["bandito"]), odd, scene(["x"]), scene(["x"]), odd], c)
    c.last_lines = game.ocr(odd); c.mark_death()
    game.learned_lines()
    after = play([scene(["bandito"])] * 3 + [odd, scene(["x"]), scene(["x"]), odd], c)
    check("calibrazione View+Menu", not before and len(after) == 1, f"prima: {len(before)}, dopo: {len(after)}")
    pause = game.ocr(scene(["Riprendi", "Carica ultimo salvataggio"]))
    check("dopo calibrazione, pausa non è morte", not game.is_death_screen(pause, c.learned), str(pause))

    # Messaggi di morte con la causa, come riportati dalle guide (non verificati in gioco).
    for text in ("You have died in combat", "You have bled to death", "You have starved to death"):
        lines = game.ocr(dead(text))
        check("morte: " + text, game.is_death_screen(lines), str(lines))

    # Senza AI arriva comunque una scheda.
    c = coach.Coach.alloc().init()
    c.use_ai = False
    out = play([scene(["Lockpicking"])] * 3 + [dead(), scene(["x"]), scene(["x"]), dead()], c)
    check("senza AI", len(out) == 1 and "senza AI" in out[0], out[0].split("\n")[2] if out else "-")

    print(f"\n{sum(rows)}/{len(rows)} PASS")
    return 0 if all(rows) else 1


if __name__ == "__main__":
    sys.exit(main(int(os.environ.get("SIM_RUNS", "2"))))
