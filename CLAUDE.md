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
| `requirements.txt` | `fast-flights==3.1.0`, `primp==2.0.2`, `typing_extensions`, `PyYAML`, `requests`, `tzdata` |
| `tests/test_radar.py` | 32 prove offline (nessuna rete), usano `tests/config_esempio.yaml` |
| `dati/` | Scritta solo dal bot su GitHub: `storico.csv`, `tratte.csv`, `stato.json`, `cache.json`, `dashboard.json` |
| `note/` | Guida di installazione e registro di progetto (`note/registro.md` è il riferimento) |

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
2. `carica_config(percorso, problemi)` legge `config.yaml` in modo tollerante: una ricerca scritta male
   viene saltata, un'impostazione sbagliata torna al valore predefinito; le spiegazioni vanno su Telegram
   (una volta, poi ogni 24 h finché restano), nel riepilogo e in `dashboard.json` (`problemi_config`).
   Il giro si ferma (exit 1) solo se il file non si legge o non resta nessuna ricerca valida: allora
   Telegram riceve l'errore e `dashboard.json` prende `errore_config`. Le date YAML restano testo
   (`_LettoreConfig`), così una data impossibile come 2027-02-30 diventa un errore spiegato.
   Se la `firma` di una ricerca (date, mete, partenze, notti...) cambia, `Archivio.allinea_firme`
   toglie le sue offerte salvate e la rotazione Google; storico e avvisi restano.
3. **Ryanair** (`services-api.ryanair.com/farfnd/v4/roundTripFares` e `oneWayFares`): ogni ricerca
   è divisa in blocchi di 14 giorni × partenze × destinazioni. Una chiamata restituisce la tariffa più
   bassa per ogni meta del blocco, ordinate per prezzo (circa 25 al massimo).
4. **Wizz Air** (classe `WizzAir`, API del sito senza iscrizione): la versione delle API si legge dalla
   pagina `www.wizzair.com/it-it` (`be.wizzair.com/29.33.0` il 20/12/2026; se manca usa `WIZZ_VERSIONE`);
   `asset/map` dà le rotte (una volta per giro); `search/timetable` (POST) dà per ogni giorno il prezzo
   più basso di andata e di ritorno, separati. Il codice li abbina secondo le notti e tiene la
   combinazione più economica per settimana di partenza. Blocchi di date tali che andata e ritorno
   stiano in 42 giorni; una richiesta per partenza × meta × blocco; al massimo 40 per giro
   (`WIZZ_MAX_PER_GIRO`), le ricerche con più di 4 richieste a rotazione (`cursori_wizzair`). Fa anche
   "ovunque" e i paesi (tutte le mete Wizz da VCE/TSF). Se la mappa delle rotte non arriva, Wizz salta
   il giro.
5. **Google Voli** (libreria `fast-flights` 3.1.0: `create_query`, `FlightQuery`, `Passengers`,
   `get_flights`, `FlightsNotFound`): una combinazione aeroporti+date per richiesta, al massimo 15 per
   giro (`google_max_per_controllo`). Le ricerche con al massimo 4 combinazioni si controllano a ogni
   giro, le altre a rotazione (`cursori_google` in `stato.json`). Non cerca per paese né "ovunque".
6. Ogni richiesta ha 3 tentativi (Wizz Air e Google 2), con attesa più lunga su HTTP 429. Se le prime 3 richieste
   di una fonte falliscono tutte, le altre di quel giro si saltano.
7. Le offerte vanno in `cache.json` (validità: Ryanair 6 h, Wizz Air 12 h, Google 48 h); ogni prezzo visto, anche
   fuori budget, alimenta `tratte.csv` (minimo del giorno per tratta e settimana di partenza).
8. Per ogni ricerca: offerte unite e ordinate, confronto con la **media della tratta**, regole degli
   avvisi, una riga in `storico.csv` (il prezzo migliore del giro), scheda in `dashboard.json`.
9. Il workflow salva `dati/` con un commit, copia `index.html` + `dashboard.json` + `storico.csv` in
   `_site/` e lo pubblica su Pages (deploy con `continue-on-error`).

Sezioni di `radar_voli.py`, in ordine: aeroporti/date/prezzi/link · lettura di `config.yaml` · struttura
dati (`Offerta`, `Compito`) · archivio su file (`Archivio`) · fonte Ryanair · fonte Google Voli ·
fonte Wizz Air · regole
e testi degli avvisi · invio Telegram · giro completo (`esegui`) · avvio (`main`).

## Regole degli avvisi (comportamento attuale)

- Giudizio rispetto alla media della tratta (partenze entro ±45 giorni, prezzi degli ultimi
  `giorni_media` giorni, almeno 3 prezzi): ≥35% *Affare eccezionale*, ≥20% *Ottimo prezzo*,
  ≥8% *Sotto la media*, oltre −8% *Nella media*, altrimenti *Sopra la media*.
- Fasce orarie facoltative per ricerca (`orari_andata: 5-15`, `orari_ritorno: 15-24`, 24 = 23:59):
  Ryanair le passa all'API, Wizz Air tiene solo i giorni in cui *tutti* i voli partono nella fascia
  (il prezzo è il minimo del giorno, non si sa di quale volo), `Archivio.offerte` scarta le offerte
  salvate con orario fuori fascia (senza orario si tengono). Entrano nella `firma` solo se presenti.
- Un volo è da segnalare se costa ≤ budget, oppure ≥ `sotto_media_percento` sotto la media della sua
  tratta anche fuori budget.
- Ogni volo (nelle ricerche "ovunque" e per paese: ogni meta) si segnala una volta; poi solo se scende
  di almeno il 10% (minimo 1 €, 2 € per meta) → messaggio "Prezzo sceso (era X €)". Il ricordo dura 14 giorni.
- "Nuovo minimo storico" per la ricerca dopo `controlli_minimi` giri.
- Fino a 3 voli: un messaggio ciascuno; di più: un elenco con i 5 più convenienti rispetto alla media.
- Riepilogo giornaliero all'`ora_riepilogo` (ora di Roma); avviso se una fonte fallisce 6 giri di fila
  e quando torna.
- Budget a persona, andata e ritorno. Google e Ryanair danno il totale per tutti i passeggeri:
  il codice lo divide (Ryanair verificato dal vivo il 20/12/2026: 46,28 € con 1 adulto, 92,56 € con 2).
  Wizz Air dà già il prezzo a persona (verificato con 1 e 2 adulti): non si divide.

## Da non rompere

- **`python -I`** nel workflow: i vecchi file della radice (tra cui `google.py`, che oscurava il
  pacchetto `google.protobuf` usato da `fast-flights`) sono stati tolti il 20/12/2026, ma `-I` resta
  come protezione. Non creare mai moduli nella radice con nomi di pacchetti esistenti (`google`,
  `telegram`, `yaml`, `requests`…).
- **`typing_extensions`** in `requirements.txt`: `fast-flights` 3.1.0 lo importa ma non lo dichiara;
  senza, ogni richiesta a Google Voli fallisce con `ModuleNotFoundError`.
- **ID ricerca** = `id_ricerca(nome)`: slug del nome + impronta del nome (maiuscole e spazi doppi non
  contano). Cambiare date, mete, notti, partenze o budget conserva lo storico; cambiare nome lo azzera.
  Due ricerche con lo stesso id: la seconda viene saltata.
- Testi Telegram in HTML: passa sempre testo e link da `esc()`. Limite 4096 caratteri (`_dividi`).
- Se aggiungi campi a `dashboard.json`, aggiorna `index.html`. La pagina usa Chart.js 4.4.1 da cdnjs.
- `dati/` la scrive solo il bot: non modificarla a mano.
- Runner GitHub: Python 3.12 (niente sintassi solo 3.13). Azioni: `checkout@v6`, `setup-python@v6`,
  `upload-pages-artifact@v5`, `deploy-pages@v5`. Pages → Source: **GitHub Actions**.
- API Ryanair verificate dal vivo il 20/12/2026: `market=it-it`, `durationFrom/To` = notti,
  `outboundDepartureDaysOfWeek=FRIDAY,SATURDAY` funziona, `arrivalCountryCode=es` funziona,
  `limit=100` viene rifiutato (`InvalidLimit`). HTTP 400/404 = tratta non servita (non è un guasto).
  Filtro orari `outbound/inboundDepartureTimeFrom/To` (`05:00`, `15:00`, `23:59`) verificato il 30/12/2026.
- API Wizz Air verificate dal vivo il 20/12/2026 (da un server di data center): `asset/map` e
  `search/timetable` rispondono senza iscrizione; `search/search` è protetta (Kasada, HTTP 429) e non
  si usa. Prezzi in euro anche per i ritorni da paesi senza euro; i giorni con `priceType` diverso da
  `price` (`checkPrice`, `noData`) non hanno prezzo. `wizzair.com/buildnumber` dà 404: la versione si
  legge dalla pagina iniziale. Link di prenotazione: `/it-it/booking/select-flight/VCE/BCN/andata/ritorno/1/0/0/null`.

## Fonti scartate (non riproporle senza motivo)

Amadeus Self-Service (chiuso il 17/07/2026) · Kiwi Tequila (solo su invito) · SerpApi (250 ricerche
gratis al mese, troppo poche) · Skyscanner (solo partner approvati, ricontrollato il 20/12/2026) ·
Travelpayouts (prezzi in cache, iscrizione: possibile aggiunta futura per "ovunque") · Volotea diretto
(anti-robot Incapsula) · easyJet tariffe complete (`routepricing` vuoto senza browser; "Inspire me" dà
solo date di esempio di sola andata) · AZair (risultati inaffidabili in automatico) · Vueling
(Akamai) · Eurowings e Transavia (Cloudflare) · servizi Apify (a pagamento).

## Stato e prossimi passi

Lo stato aggiornato è in `note/registro.md` (sezione Stato). Al 20/12/2026: repo allineato a questa
struttura (vecchi moduli della radice tolti), segreti `TELEGRAM_TOKEN` e `TELEGRAM_CHAT_ID` presenti
(mascherati nel registro dei giri), Pages attivo. Ricerca rinominata in "Ovunque sotto 70 euro
maggio-luglio".

- Lanciare una prova: da `gh` solo l'API REST funziona
  (`gh api -X POST repos/giovannimariaellerani/radar_voli/actions/workflows/radar.yml/dispatches
  -f ref=main -f 'inputs[modalita]=prova'`), poi leggi il log del passaggio "Controlla i voli":
  servono le righe `Ryanair: N richieste riuscite` e `Wizz Air: N richieste riuscite`.
- Se una fonte non risponde dai server di GitHub, riporta l'errore a Giovanni e proponi soluzioni
  gratuite.
- **Google Voli non funziona** (primo giro del 20/12/2026: 0 richieste riuscite, `IndexError` in
  `fast_flights/parser.py` su `payload[7][1][0]`). Google risponde con la pagina iniziale o con una
  pagina senza voli (`ds:1` di circa 200 caratteri): i risultati arrivano dopo, via JavaScript.
  `fast-flights` 3.1.0 è l'ultima versione; le sue integrazioni alternative (Bright Data, SearchApi) sono
  a pagamento. Provato anche un browser automatico (Chromium + Playwright, modulo compilato come una
  persona): il modulo funziona, ma Google risponde ai risultati (`GetShoppingResults`) con `ErrorResponse`,
  sia dai server di GitHub sia dalla sessione di Claude Code. Google è spento in `config.yaml`
  (`fonti: [ryanair]`) finché non c'è un modo gratuito che funzioni.
- Ryanair funziona dai server di GitHub (30 richieste su 30) e Telegram riceve i messaggi.
- **Wizz Air** aggiunta il 20/12/2026 (`fonti: [ryanair, wizzair]`): giro di prova dalla sessione di
  Claude Code 40 richieste su 40; da verificare il primo giro sui server di GitHub (riga
  `Wizz Air: N richieste riuscite`).
- Aperto: riepilogo giornaliero anche come chat Claude.

## Origine e riferimenti

- Ispirato al reel "Radar Voli" di @casti.creates (https://www.instagram.com/p/DhIprsgPI7m).
- Dal progetto "Radar Voli · AIR" (app locale Windows, solo Ryanair) sono stati presi: ricerca per
  paese, media della tratta con giudizio, blocchi di 14 giorni, "prezzo sceso", nuovi tentativi,
  ordinamento nella pagina.
- Originali su claude.ai: guida https://claude.ai/artifact/HThrCbAxs8zkqhTNnGyY9W, registro
  https://claude.ai/artifact/S11hD8SBhkrCxMKcrkWbFt. In `note/` ci sono copie di entrambi; quando
  prendi decisioni nuove, aggiorna `note/registro.md`.
