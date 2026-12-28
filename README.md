# Coach KCD2

Overlay per macOS che aiuta nei punti difficili di Kingdom Come: Deliverance II giocato in streaming
(Amazon Luna, Boosteroid, GeForce NOW, Xbox Cloud). Legge solo la finestra del gioco e **non invia
nessun input**.

## Avvio

    ./run.sh

Il terminale che lo lancia deve avere il permesso "Registrazione schermo". Si chiude da "⚔︎ Coach" nella
barra dei menu, o con Ctrl+C.

## Isola sul notch

Col gioco davanti compare "⚔︎ ⌘H" accanto al notch. **⌘H** la apre e la richiude; i consigli automatici
la aprono da soli per 25 secondi. ⌘H è agganciata solo col gioco in primo piano: altrove resta
"Nascondi" di macOS.

## Comandi (tieni premuto View sul pad Xbox)

| Tasto | Azione |
|---|---|
| Y | Aiuto adesso |
| X | Golden drop successivo |
| B | Power-up successivo |
| A | Chiudi |
| Menu | "Questa è la schermata di morte" (da fare alla prima morte) |

Il gioco riceve comunque questi tasti. Le stesse azioni sono nel menu "⚔︎ Coach".

## Come funziona

Ogni 1,5 s, solo se la finestra davanti è un gioco (`config.json`), la legge con l'OCR di Apple.
Dopo due morti in 10 minuti, o su richiesta, manda due fotogrammi a `claude -p` (modello `haiku`,
login personale claude.ai, consuma la quota dell'abbonamento; Vertex è escluso). Il modello sceglie
solo quali schede di `cards.json` mostrare, non scrive consigli. `COACH_AI=0 ./run.sh` lo disattiva.

## Schede

Scritte da guide di method.gg e dal wiki Fextralife di inizio 2025: molte hanno una sola fonte e le
patch successive possono averle cambiate. Ogni scheda ha il link in `src`.

## Test

    uv run --with-requirements requirements.txt --with pytest pytest -q test_coach.py

## Progetti simili

[CoachHUD](https://github.com/blastbeng/coachhud) (MIT) è il più vicino, ma è solo per Windows e Linux.
