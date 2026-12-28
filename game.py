"""Finestra di gioco, screenshot, OCR e conteggio delle morti."""
import io, json, math, subprocess, tempfile, time, unicodedata
from collections import deque
from pathlib import Path

import Quartz, Vision
from Foundation import NSData
from PIL import Image

HERE = Path(__file__).parent
CONFIG = json.loads((HERE / "config.json").read_text())
LEARNED = HERE / "death_screen.local.json"

def is_game_window(owner, title):
    if owner in CONFIG["native_apps"]:
        return True
    return owner in CONFIG["browsers"] and any(t.lower() in (title or "").lower() for t in CONFIG["titles"])

def front_game_window(own_pid=None):
    """ID della finestra in primo piano solo se è un gioco in streaming, altrimenti None."""
    windows = Quartz.CGWindowListCopyWindowInfo(
        Quartz.kCGWindowListOptionOnScreenOnly | Quartz.kCGWindowListExcludeDesktopElements,
        Quartz.kCGNullWindowID) or []
    for w in windows:
        b = w.get("kCGWindowBounds", {})
        if w.get("kCGWindowLayer") != 0 or w.get("kCGWindowOwnerPID") == own_pid:
            continue
        if b.get("Width", 0) < 500 or b.get("Height", 0) < 300:
            continue
        # La prima finestra normale è quella davanti: se non è un gioco non si cattura niente.
        ok = is_game_window(w.get("kCGWindowOwnerName"), w.get("kCGWindowName"))
        return w.get("kCGWindowNumber") if ok else None
    return None

def capture(window_id, max_width=1280):
    """JPEG (bytes) della sola finestra indicata, o None."""
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "frame.jpg"
        subprocess.run(["screencapture", "-x", "-o", "-t", "jpg", "-l", str(window_id), str(path)],
                       capture_output=True, timeout=10)
        if not path.exists():
            return None
        image = Image.open(path).convert("RGB")
    image.thumbnail((max_width, max_width))
    buf = io.BytesIO()
    image.save(buf, "JPEG", quality=70)
    return buf.getvalue()

def ocr(jpeg):
    request = Vision.VNRecognizeTextRequest.alloc().init()
    request.setRecognitionLanguages_(["it-IT", "en-US"])
    handler = Vision.VNImageRequestHandler.alloc().initWithData_options_(
        NSData.dataWithBytes_length_(jpeg, len(jpeg)), None)
    ok, _ = handler.performRequests_error_([request], None)
    if not ok:
        return []
    return [str(o.topCandidates_(1)[0].string()) for o in (request.results() or [])]

def norm(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return " ".join("".join(ch if ch.isalnum() else " " for ch in s).split())

def learned_lines():
    try:
        return json.loads(LEARNED.read_text())
    except (OSError, ValueError):
        return []

def learn_death_screen(lines):
    """Salva le righe della schermata di morte indicata dal giocatore."""
    keep = sorted({norm(x) for x in lines if len(norm(x)) >= 5})[:8]
    if keep:
        LEARNED.write_text(json.dumps(keep))
    return len(keep)

def is_death_screen(lines, learned=()):
    screen = [norm(x) for x in lines]
    if any(line == norm(p) for p in CONFIG["death_phrases"] for line in screen):
        return True
    # "You have died in combat" e simili: conta l'inizio della riga.
    if any(line.startswith(norm(p)) for p in CONFIG["death_prefixes"] for line in screen):
        return True
    if learned:
        hits = sum(any(l in line for line in screen) for l in learned)
        return hits >= math.ceil(len(learned) * 0.6)
    return False

class DeathTracker:
    def __init__(self, window_s=600, need=2, clear_after=2, keep=6):
        self.window_s, self.need, self.clear_after = window_s, need, clear_after
        self.deaths, self.frames = deque(), deque(maxlen=keep)
        self.dead, self.clear = False, 0

    def feed(self, jpeg, lines, is_death, now=None):
        """True quando conviene dare un consiglio (tante morti ravvicinate)."""
        now = time.time() if now is None else now
        if not is_death:
            self.clear += 1
            if self.clear >= self.clear_after:
                self.dead = False
            self.frames.append((jpeg, lines))
            return False
        self.clear = 0
        if self.dead:
            return False
        self.dead = True
        self.deaths.append(now)
        while self.deaths and now - self.deaths[0] > self.window_s:
            self.deaths.popleft()
        return len(self.deaths) >= self.need

    def context(self):
        """Due istanti significativi prima di adesso, più il testo letto."""
        frames = list(self.frames)
        picked = frames[-4::3] if len(frames) >= 4 else frames[-1:]
        return [f for f, _ in picked], "\n".join(l for _, ls in picked for l in ls)
