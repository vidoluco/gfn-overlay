"""Esegui con: uv run --with-requirements requirements.txt --with pytest pytest -q"""
import brain, game


def test_front_window_only_games():
    assert game.is_game_window("Boosteroid", "")
    assert game.is_game_window("GeForceNOW", None)
    assert game.is_game_window("Brave Browser", "Amazon Luna - Gioca")
    assert not game.is_game_window("Brave Browser", "Inbox - Outlook")
    assert not game.is_game_window("Microsoft Teams", "Amazon Luna")


def test_death_screen_detection():
    assert game.is_death_screen(["YOU ARE DEAD"])
    assert game.is_death_screen(["Sei morto!"])
    assert not game.is_death_screen(["Il bandito è quasi sei morto di fame", "Inventario"])
    learned = [game.norm("La tua storia finisce qui"), game.norm("Carica salvataggio")]
    assert game.is_death_screen(["La tua storia finisce qui", "Carica salvataggio"], learned)
    assert not game.is_death_screen(["Salute", "Stamina"], learned)


def test_two_deaths_trigger_once_each():
    t = game.DeathTracker()
    feed = lambda dead, now: t.feed(b"x", [], dead, now)
    assert not feed(False, 0)
    assert not feed(True, 10)          # prima morte
    assert not feed(True, 11)          # stessa schermata
    assert not feed(False, 20) and not feed(False, 22)
    assert feed(True, 100)             # seconda morte
    assert not feed(True, 101)


def test_old_deaths_do_not_count():
    t = game.DeathTracker()
    t.feed(b"x", [], True, 0)
    t.feed(b"x", [], False, 1); t.feed(b"x", [], False, 2)
    assert not t.feed(b"x", [], True, 5000)


def test_local_fallback_follows_tags_and_never_repeats():
    seen = set()
    _, first, source = brain.choose([], "lockpick", seen, use_ai=False)
    _, second, _ = brain.choose([], "lockpick", seen, use_ai=False)
    assert source == "locale" and first[0]["id"] == "lockpick"
    assert second[0]["id"] != "lockpick"


def test_child_env_has_no_vertex():
    assert not any(k.startswith(("CLAUDE", "ANTHROPIC", "CLOUD_ML")) for k in brain.clean_env())


def test_one_shared_line_is_not_a_death():
    learned = [game.norm("La tua storia finisce qui"), game.norm("Carica salvataggio")]
    assert not game.is_death_screen(["Riprendi", "Carica salvataggio"], learned)


def test_local_fallback_never_runs_out():
    seen = set()
    for _ in range(40):
        assert brain.choose([], "", seen, use_ai=False)[1]


def test_death_messages_with_a_cause():
    for text in ("You have died in combat.", "You have bled to death", "GAME OVER... You were executed"):
        assert game.is_death_screen([text]), text
    assert not game.is_death_screen(["You have been poisoned", "Press to use antidote"])
    assert not game.is_death_screen(["If you have died once, you know"])
