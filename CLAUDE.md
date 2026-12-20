# Radar Voli · istruzioni per Claude Code

Bot personale di Giovanni che ogni ora controlla i prezzi dei voli da Venezia (VCE) e Treviso (TSF),
salva lo storico e scrive su Telegram solo per gli affari. Gira gratis su GitHub Actions nel repo
pubblico `giovannimariaellerani/radar_voli`; la pagina con i grafici è su GitHub Pages
(`https://giovannimariaellerani.github.io/radar_voli/`).

## Come lavorare con Giovanni

- Scrivi in italiano: risposte, commenti nel codice, messaggi Telegram, pagina, `config.yaml`.
- Giovanni non è uno sviluppatore ("me la cavo con una guida"): spiega i passi in modo semplice,
  senza gergo. Per richieste complesse o ambigue fai 2–4 domande mirate prima di procedere;
  per quelle semplici procedi subito.
- Chiedi conferma prima di: `git push` sul suo repo, modificare le sue ricerche in `config.yaml`,
  cancellare file, toccare impostazioni o segreti del repo.
- Il token Telegram non va mai chiesto, scritto in chat o nei file: sta solo nei segreti GitHub
  `TELEGRAM_TOKEN` e `TELEGRAM_CHAT_ID`.
- Solo fonti di dati gratuite: è un suo vincolo esplicito.

## File

| File | Cosa contiene |
|---|---|
| `radar_voli.py` | Tutto il codice del radar, in un solo file (vedi sotto) |
| `config.yaml` | Le ricerche personali di Giovanni e le soglie (lo modifica lui) |
| `index.html` | Pagina dello storico: legge `data/dashboard.json` e `data/storico.csv` |
| `.github/workflows/radar.yml` | Giro orario (cron `17 * * * *`), salvataggio dati, pubblicazione pagina |
| `requirements.txt` | `fast-flights==3.1.0`, `primp==2.0.2`, `PyYAML`, `requests`, `tzdata` |
| `tests/test_radar.py` | 21 prove offline (nessuna rete), usano `tests/config_esempio.yaml` |
| `dati/` | Scritta solo dal bot su GitHub: `storico.csv`, `tratte.csv`, `stato.json`, `cache.json`, `dashboard.json` |
| `note/` | Copie della guida di installazione e del registro di progetto al 20/12/2026 |

Perché un solo file: dal sito di GitHub Giovanni non riesce a caricare cartelle, quindi il codice
sta tutto in `radar_voli.py`. Mantieni questa struttura anche se da qui puoi fare `git push`:
deve restare possibile aggiornare il radar caricando un singolo file dal browser.

## Comandi

```bash
pip install -r requirements-dev.txt
python -m pytest tests -q          # prove offline
python -m pyflakes radar_voli.py   # controllo errori

# un giro reale in una cartella separata (serve rete; senza TELEGRAM_* stampa i messaggi)
mkdir -p /tmp/rv && cp config.yaml /tmp/rv/ && RADAR_CARTELLA=/tmp/rv python -I radar_voli.py
MODALITA=prova RADAR_CARTELLA=/tmp/rv python -I radar_voli.py   # + messaggio di test e riepilogo
```

Non lanciare un giro reale nella cartella del repo: scriverebbe in `dati/` e andrebbe in conflitto
con i commit orari del bot. Prima di ogni push fai `git pull --rebase`.

## Architettura

1. Il workflow parte ogni ora e lancia `python -I radar_voli.py`.
2. `carica_config` legge `config.yaml`; se c'è un errore il giro si ferma (exit 1) e Telegram riceve
   la spiegazione una volta sola (poi ogni 24 h finché resta).
3. **Ryanair** (`services-api.ryanair.com/farfnd/v4/roundTripFares` e `oneWayFares`): ogni ricerca
   è divisa in blocchi di 14 giorni × partenze × destinazioni. Una chiamata restituisce la tariffa più
   bassa per ogni meta del blocco, ordinate per prezzo (circa 25 al massimo).
4. **Google Voli** (libreria `fast-flights` 3.1.0: `create_query`, `FlightQuery`, `Passengers`,
   `get_flights`, `FlightsNotFound`): una combinazione aeroporti+date per richiesta, al massimo 15 per
   giro (`google_max_per_controllo`). Le ricerche con al massimo 4 combinazioni si controllano a ogni
   giro, le altre a rotazione (`cursori_google` in `stato.json`). Non cerca per paese né "ovunque".
5. Ogni richiesta ha 3 tentativi (Google 2), con attesa più lunga su HTTP 429. Se le prime 3 richieste
   di una fonte falliscono tutte, le altre di quel giro si saltano.
6. Le offerte vanno in `cache.json` (validità: Ryanair 6 h, Google 48 h); ogni prezzo visto, anche
   fuori budget, alimenta `tratte.csv` (minimo del giorno per tratta e settimana di partenza).
7. Per ogni ricerca: offerte unite e ordinate, confronto con la **media della tratta**, regole degli
   avvisi, una riga in `storico.csv` (il prezzo migliore del giro), scheda in `dashboard.json`.
8. Il workflow salva `dati/` con un commit, copia `index.html` + `dashboard.json` + `storico.csv` in
   `_site/` e lo pubblica su Pages (deploy con `continue-on-error`).

Sezioni di `radar_voli.py`, in ordine: aeroporti/date/prezzi/link · lettura di `config.yaml` · struttura
dati (`Offerta`, `Compito`) · archivio su file (`Archivio`) · fonte Ryanair · fonte Google Voli · regole
e testi degli avvisi · invio Telegram · giro completo (`esegui`) · avvio (`main`).

## Regole degli avvisi (comportamento attuale)

- Giudizio rispetto alla media della tratta (partenze entro ±45 giorni, prezzi degli ultimi
  `giorni_media` giorni, almeno 3 prezzi): ≥35% *Affare eccezionale*, ≥20% *Ottimo prezzo*,
  ≥8% *Sotto la media*, oltre −8% *Nella media*, altrimenti *Sopra la media*.
- Un volo è da segnalare se costa ≤ budget, oppure ≥ `sotto_media_percento` sotto la media della sua
  tratta anche fuori budget.
- Ogni volo (nelle ricerche "ovunque" e per paese: ogni meta) si segnala una volta; poi solo se scende
  di almeno il 10% (minimo 1 €, 2 € per meta) → messaggio "Prezzo sceso (era X €)". Il ricordo dura 14 giorni.
- "Nuovo minimo storico" per la ricerca dopo `controlli_minimi` giri.
- Fino a 3 voli: un messaggio ciascuno; di più: un elenco con i 5 più convenienti rispetto alla media.
- Riepilogo giornaliero all'`ora_riepilogo` (ora di Roma); avviso se una fonte fallisce 6 giri di fila
  e quando torna.
- Budget a persona, andata e ritorno. Google dà il totale per tutti i passeggeri: il codice lo divide.

## Da non rompere

- **`python -I`** nel workflow: nella radice del repo ci sono vecchi file (tra cui `google.py`) che,
  senza `-I`, oscurano il pacchetto `google.protobuf` usato da `fast-flights`. Non creare mai moduli
  nella radice con nomi di pacchetti esistenti (`google`, `telegram`, `yaml`, `requests`…).
- **ID ricerca** = slug del nome + impronta di partenze, destinazioni, paesi, date, notti, giorni,
  passeggeri, solo_diretti: cambiarli azzera lo storico di quella ricerca (il budget no).
- Testi Telegram in HTML: passa sempre testo e link da `esc()`. Limite 4096 caratteri (`_dividi`).
- Se aggiungi campi a `dashboard.json`, aggiorna `index.html`. La pagina usa Chart.js 4.4.1 da cdnjs.
- `dati/` la scrive solo il bot: non modificarla a mano.
- Runner GitHub: Python 3.12 (niente sintassi solo 3.13). Azioni: `checkout@v6`, `setup-python@v6`,
  `upload-pages-artifact@v5`, `deploy-pages@v5`. Pages → Source: **GitHub Actions**.
- API Ryanair verificate dal vivo il 20/12/2026: `market=it-it`, `durationFrom/To` = notti,
  `outboundDepartureDaysOfWeek=FRIDAY,SATURDAY` funziona, `arrivalCountryCode=es` funziona,
  `limit=100` viene rifiutato (`InvalidLimit`). HTTP 400/404 = tratta non servita (non è un guasto).

## Fonti scartate (non riproporle senza motivo)

Amadeus Self-Service (chiuso il 17/07/2026) · Kiwi Tequila (solo su invito) · SerpApi (250 ricerche
gratis al mese, troppo poche) · Skyscanner (nessun accesso gratuito) · Travelpayouts (prezzi in cache,
iscrizione: possibile aggiunta futura per "ovunque").

## Stato al 20/12/2026 e prossimi passi

Il repo su GitHub **non è ancora allineato** a questa cartella: contiene un vecchio workflow
(`python -m radar`), il vecchio `index.html`, `fonti` con `skyscanner` e i moduli caricati
"appiattiti" nella radice. Nessun giro è ancora riuscito.

1. Allinea il repo (chiedi conferma prima del push): clona
   `https://github.com/giovannimariaellerani/radar_voli`, copia i file di questa cartella, cancella i
   vecchi file della radice (`__init__.py`, `__main__.py`, `alerts.py`, `config.py`, `google.py`,
   `model.py`, `radar.py`, `ryanair.py`, `store.py`, `telegram.py`, `util.py`, `radar.yml`), fai commit
   e push. Il `config.yaml` qui è quello di Giovanni con `skyscanner` tolto e i commenti aggiornati.
2. Verifica con Giovanni (o con `gh`, se autenticato) che esistano i segreti `TELEGRAM_TOKEN` e
   `TELEGRAM_CHAT_ID` e che Pages abbia Source = GitHub Actions.
3. Lancia la prova: `gh workflow run radar.yml -f modalita=prova`, poi leggi il log del passaggio
   "Controlla i voli": servono le righe `Ryanair: N richieste riuscite` e `Google Voli: N richieste riuscite`.
4. Se una fonte non risponde dai server di GitHub, riporta l'errore a Giovanni e proponi soluzioni
   gratuite.
5. Aperti: riepilogo giornaliero anche come chat Claude; la ricerca "Ovunque sotto 50 euro in
   primavera" ha budget 70 € e date maggio–luglio (rinominarla azzera lo storico, che ora è vuoto).

## Origine e riferimenti

- Ispirato al reel "Radar Voli" di @casti.creates (https://www.instagram.com/p/DhIprsgPI7m).
- Dal progetto "Radar Voli · AIR" (app locale Windows, solo Ryanair) sono stati presi: ricerca per
  paese, media della tratta con giudizio, blocchi di 14 giorni, "prezzo sceso", nuovi tentativi,
  ordinamento nella pagina.
- Originali su claude.ai: guida https://claude.ai/artifact/HThrCbAxs8zkqhTNnGyY9W, registro
  https://claude.ai/artifact/S11hD8SBhkrCxMKcrkWbFt. In `note/` ci sono copie di entrambi; quando
  prendi decisioni nuove, aggiorna `note/registro.md`.
