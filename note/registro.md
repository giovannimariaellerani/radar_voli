# Registro — Radar Voli

Dec 20, 2026 · @Giovanni

Ultimo aggiornamento: 2026-12-30

## Stato

- **Obiettivo**: bot personale che controlla ogni ora i prezzi dei voli da VCE e TSF, salva lo storico e avvisa su Telegram solo per gli affari. Ispirato al reel “Radar Voli” di @casti.creates ([post](https://www.instagram.com/p/DhIprsgPI7m)).
- **Prossimo passo**: il radar legge Ryanair e Wizz Air (anche dai server di GitHub). Per le altre low cost (easyJet, Volotea, Vueling…) l’unica strada gratuita trovata è Travelpayouts, che richiede un’iscrizione di Giovanni: da decidere. Google Voli è spento.
- **Domande aperte**:
  - Travelpayouts (iscrizione gratuita, prezzi in cache di tutte le compagnie): Giovanni vuole iscriversi?
  - easyJet: usare i prezzi indicativi di “Inspire me” (sola andata, date di esempio) per la ricerca “ovunque”?
  - Riepilogo giornaliero anche come chat Claude (attività programmata)? Rimandato.

## Vincoli

- Solo fonti di dati gratuite.
- Gira su GitHub Actions, attivo giorno e notte a PC spento.
- Partenze: Venezia (VCE) e Treviso (TSF).
- Tipi di ricerca: date precise, meta precisa con date flessibili, qualsiasi meta sotto budget.
- Le ricerche si cambiano modificando `config.yaml`, non con comandi Telegram.
- Esperienza di Giovanni con GitHub: “me la cavo con una guida”.
- Il token Telegram non va mai in chat né nei file: solo nei segreti di GitHub.

## Decisioni

- &#91;2026-12-20\] Fonti: API tariffe Ryanair (farfnd v4) + Google Voli tramite la libreria fast-flights 3.1.0 — sono le uniche gratuite che reggono un controllo orario.
- &#91;2026-12-20\] La ricerca “ovunque” usa solo Ryanair; Google Voli serve le ricerche con destinazione precisa.
- &#91;2026-12-20\] Avvisi: sotto budget; almeno 25% sotto la media degli ultimi 30 giorni; nuovo minimo storico; riepilogo giornaliero alle 8 (ora italiana). Media e minimo attivi dopo 24 controlli.
- &#91;2026-12-20\] Anti-ripetizione: nuovo avviso solo con calo ≥ 5% (minimo 1 €) sul prezzo migliore; ≥ 10% (minimo 2 €) per le singole mete della ricerca “ovunque”; il ricordo di un avviso scade dopo 14 giorni.
- &#91;2026-12-20\] Avviso “fonte non risponde” dopo 6 giri falliti di fila, e messaggio quando torna.
- &#91;2026-12-20\] Notifiche su Telegram, come nel reel.
- &#91;2026-12-20\] Budget espresso a persona, andata e ritorno.
- &#91;2026-12-20\] Repository pubblico: minuti di Actions illimitati e GitHub Pages gratis.
- &#91;2026-12-20\] Pagina dello storico pubblicata con deploy via Actions (Settings → Pages → Source: GitHub Actions).
- &#91;2026-12-20\] superata il 2026-12-20: lo storico di una ricerca riparte da zero solo se cambia il nome; date, mete, partenze, notti e budget si possono cambiare conservandolo (prima: se una ricerca cambia nome, date, mete, partenze o notti, il suo storico riparte da zero; il budget no).

* &#91;2026-12-20\] Struttura a file unico: tutto il codice in `radar_voli.py` alla radice, pagina in `index.html` alla radice, dati in `dati/`; il workflow avvia `python -I radar_voli.py` e assembla la pagina in `_site/`. Motivo: dal sito di GitHub Giovanni non riesce a caricare cartelle (prima: pacchetto `radar/` + `docs/`).

- &#91;2026-12-20\] Personalizzazione: partenze solo VCE e TSF; nessun vincolo sugli orari dei voli; avvisi inviati subito anche di notte; la ricerca “Barcellona ponte del 1° maggio” resta. Nessuna modifica al codice necessaria.

* &#91;2026-12-20\] Dal progetto “Radar Voli · AIR, Tool N° 001” (app locale Windows di un conoscente, solo Ryanair) Giovanni ha scelto di adottare: destinazione per paese (`arrivalCountryCode`, verificato dal vivo); media della tratta con giudizio; finestre Ryanair di 14 giorni; avviso “Prezzo sceso (era X €)” per singolo volo; nuovi tentativi su errore; ordinamento e offerte nuove nella pagina. Scartati: orizzonte mobile, @userinfobot nella guida.
* &#91;2026-12-20\] Nuova logica avvisi: un volo è “interessante” se ≤ budget oppure ≥ `sotto_media_percento` sotto la media della sua tratta; ogni volo (o meta, per ovunque/paesi) si segnala una volta e poi solo con calo ≥ 10% (minimo 1 €, 2 € per meta); ricordo 14 giorni; ≤ 3 voli = messaggi singoli, di più = un elenco con i 5 più convenienti. Il vecchio avviso “sotto la media della ricerca” è sostituito (prima: media del prezzo migliore della ricerca).
* &#91;2026-12-20\] Freno: se le prime 3 richieste di una fonte in un giro falliscono tutte, le altre si saltano (un giro senza rete passa da oltre 5 minuti a 40 secondi).

* &#91;2026-12-20\] Claude Code ha allineato il repo `giovannimariaellerani/radar_voli` (conferma di Giovanni prima del push): struttura a file unico caricata, tolti i 12 vecchi file della radice, `skyscanner` tolto dalle fonti.
* &#91;2026-12-20\] Ricerche facili da modificare (scelte da Giovanni): (1) l’id di una ricerca dipende solo dal nome, quindi cambiando date, mete, partenze o notti lo storico resta e si azzerano solo le offerte salvate con i vecchi parametri; (2) una ricerca scritta male viene saltata e spiegata su Telegram (una volta, poi ogni 24 h), nel riepilogo e in cima alla pagina; un’impostazione sbagliata torna al valore predefinito; il radar si ferma solo se il file non si legge o non resta nessuna ricerca valida; (3) pulsante “✏️ Modifica ricerche” in cima alla pagina dello storico; (4) promemoria di tutti i campi in cima a `config.yaml`. Motivo: Giovanni vuole poter cambiare le ricerche in corso d’opera senza difficoltà.
* &#91;2026-12-20\] Ricerca “Ovunque sotto 50 euro in primavera” rinominata “Ovunque sotto 70 euro maggio-luglio” (budget e date invariati) — il nome non corrispondeva a budget e date; lo storico era vuoto.

* &#91;2026-12-20\] Prezzo Ryanair diviso per il numero di passeggeri — il fare finder dà il totale, non il prezzo a persona; prima i prezzi della ricerca “Barcellona un weekend” (2 persone) risultavano doppi. Lo storico dei primi due giri di quella ricerca e i prezzi di quei giri in `tratte.csv` restano doppi (dati/ non si tocca a mano): si diluiscono nei giorni seguenti.
* &#91;2026-12-20\] Google Voli: Giovanni ha scelto di provare un browser automatico (gratis, sui server di GitHub) invece di spegnere la fonte o di usare servizi a pagamento. Google resta acceso in `config.yaml` nel frattempo.
* &#91;2026-12-20\] Google Voli spento in `config.yaml` (`fonti: [ryanair]`), scelto da Giovanni dopo la prova del browser automatico fallita. Sostituisce “Google resta acceso nel frattempo”. Si riaccende scrivendo `fonti: [ryanair, google]`.
* &#91;2026-12-30\] Ricerche cambiate da Giovanni: “Barcellona ponte del 1° maggio” ora 16–19 aprile 2027 per 2 persone e rinominata “Barcellona 16-19 aprile” (lo storico riparte, scelta di Giovanni); “Barcellona un weekend” parte dal 29/03/2027; budget 70 € a persona per entrambe. Avviso una tantum per il volo a 60,68 € (1–4 maggio), 68 centesimi sopra il vecchio budget di 60: budget alzato a 61 per un giro e poi rimesso.
* &#91;2026-12-30\] Fasce orarie per ricerca (`orari_andata`, `orari_ritorno`), chieste da Giovanni: partire con una sera di sabato e tornare il lunedì mattina lascia un giorno solo. Scelte: andata 5–15, ritorno 15–24, solo sulle due ricerche di Barcellona. Ryanair filtra gli orari da sé; Wizz Air tiene solo i giorni in cui tutti i voli partono nella fascia; le offerte salvate fuori fascia non contano. Negli elenchi e nel riepilogo ora compare anche l’orario. Sostituisce “nessun vincolo sugli orari dei voli” (decisione del 20/12).
* &#91;2026-12-20\] Wizz Air aggiunta come terza fonte (`fonti: [ryanair, wizzair]`), scelta da Giovanni (“aggiungi”); Giovanni ha anche lasciato libertà di aggiungere altre compagnie economiche se si trovano fonti gratuite. Come funziona: rotte da `asset/map` (una volta per giro), prezzi da `search/timetable` (andata e ritorno separati, abbinati secondo le notti, la combinazione più economica per settimana di partenza), al massimo 40 richieste per giro a rotazione, prezzi validi 12 ore, anche per “ovunque” e i paesi.

## Dati esatti

- Pacchetto consegnato in chat: `radar-voli.zip`. File da modificare: solo `config.yaml`.
- Cron: `17 * * * *` (ogni ora al minuto 17); timeout 15 min; Python 3.12.
- Actions: `actions/checkout@v6`, `actions/setup-python@v6`, `actions/upload-pages-artifact@v5`, `actions/deploy-pages@v5`.
- `requirements.txt`: `fast-flights==3.1.0`, `primp==2.0.2`, `PyYAML>=6.0`, `requests>=2.31`, `tzdata`.
- Segreti GitHub: `TELEGRAM_TOKEN`, `TELEGRAM_CHAT_ID`. Workflow manuale con input `modalita`: `prova` | `normale`.
- Endpoint Ryanair: `https://services-api.ryanair.com/farfnd/v4/roundTripFares` e `.../oneWayFares`. Parametri usati: `market=it-it`, `currency=EUR`, `adultPaxCount`, `durationFrom`/`durationTo`, `outboundDepartureDaysOfWeek=FRIDAY,SATURDAY`, `arrivalAirportIataCode`. `limit=100` rifiutato (`InvalidLimit`). Risposta ordinata per prezzo, al massimo circa 25 mete, una tariffa (la più bassa) per meta.
- Verifica del 2026-12-20 dal browser: VCE→LTN andata e ritorno 4–6 mar 2027 a 43,89 €; filtro venerdì/sabato funzionante.
- Google Voli: 15 richieste per giro (`google_max_per_controllo`), a rotazione; le ricerche con ≤ 4 combinazioni sono controllate a ogni giro. Prezzo Google = totale per tutti i passeggeri, diviso per persona.
- Validità dei prezzi salvati: Ryanair 6 h, Google 48 h. Pausa tra richieste: Ryanair 0,8–2 s, Google 2–4,5 s.
- Codici città: LON = STN, LTN, LGW, LHR · PAR = CDG, ORY, BVA · MIL = MXP, LIN, BGY · ROM = FCO, CIA · BRU = BRU, CRL · STO = ARN, NYO · OSL = OSL, TRF · BUH = OTP · NYC = JFK, EWR · TYO = HND, NRT · VEN = VCE, TSF.
- Dati salvati in `docs/data/`: `storico.csv` (una riga per ricerca per giro), `stato.json`, `cache.json`, `dashboard.json`.
- ID ricerca = slug del nome + impronta di partenze, destinazioni, date, notti, giorni, passeggeri, solo\_diretti.
- Prove offline: 14 test superati, compresa una simulazione di 72 ore (riepiloghi alle 08:17, avviso guasto al 6° giro fallito, ripresa, minimo storico).
- Pagina dello storico: `https://<nome-utente>.github.io/radar-voli/`.

* Repo di Giovanni: `giovannimariaellerani/radar_voli` (pubblico, nome con trattino basso); pagina: `https://giovannimariaellerani.github.io/radar_voli/`.
* Workflow v2: `python -I radar_voli.py` (`-I` serve perché un `google.py` nella radice oscura il pacchetto `google.protobuf` usato da fast-flights: verificato, senza `-I` Google fallisce con ImportError); `git add dati`; pagina = `index.html` + `dati/` copiati in `_site/data/`; `upload-pages-artifact` con `path: _site`.
* Prove offline sul file unico: 14 test superati.

- `config.yaml` di Giovanni (commit del 2026-12-20, 12:47): `ora_riepilogo: 7`, `sotto_media_percento: 20`, `giorni_media: 60`, `fonti: [ryanair, google, skyscanner]` (skyscanner non valido, da togliere). Ricerche: “Barcellona ponte del 1° maggio” (VCE, TSF → BCN, 30 apr – 3 mag 2027, budget 90, 1 persona); “Barcellona un weekend” (VCE, TSF → BCN, partenza 1 mar – 31 mag 2027, 2–3 notti, gio/ven/sab, budget 60 a persona, 2 persone); “Ovunque sotto 50 euro in primavera” (TSF, VCE → ovunque, partenza 1 mag – 31 lug 2027, 2–7 notti, budget 70, escludi CAG).

* Media della tratta: file `dati/tratte.csv` (giorno, origine, destinazione, tipo ar/sa, settimana di partenza, prezzo minimo del giorno); media su partenze entro ±45 giorni, osservate negli ultimi `giorni_media` giorni, minimo 3 prezzi. Giudizio: ≥35% Affare eccezionale, ≥20% Ottimo prezzo, ≥8% Sotto la media, >−8% Nella media, altrimenti Sopra la media.
* Tentativi: Ryanair 3, Google 2; attesa 2 s × tentativo (5 s × tentativo se HTTP 429). Pausa Ryanair 0,6–1,5 s.
* Paesi accettati in `destinazione`: nomi italiani (Spagna, Portogallo, Grecia, Regno Unito, Italia…) → codici ISO; Google Voli non cerca per paese.
* Con il `config.yaml` di Giovanni (senza skyscanner): 30 richieste Ryanair per giro. La pagina pubblica solo `dashboard.json` e `storico.csv`.
* Prove offline: 21 test superati.

* &#91;2026-12-20\] `requirements.txt`: aggiunto `typing_extensions` — `fast-flights` 3.1.0 lo importa (`querying.py`) senza dichiararlo; senza, ogni richiesta a Google Voli fallisce con `ModuleNotFoundError` e i link Google ripiegano sulla ricerca testuale.
* &#91;2026-12-20\] Date in `config.yaml` lette come testo: prima una data impossibile (es. `2027-02-30`) faceva crashare il radar senza messaggio.
* &#91;2026-12-20\] ID ricerca = `id_ricerca(nome)` = slug del nome + impronta del nome (maiuscole e spazi doppi non contano). La `firma` (impronta di partenze, destinazioni, paesi, date, notti, giorni, passeggeri, solo\_diretti) sta in `stato.json` → `firme`.
* &#91;2026-12-20\] Segreti `TELEGRAM_TOKEN` e `TELEGRAM_CHAT_ID` presenti (mascherati `***` nel registro del giro dell’11:40 UTC); GitHub Pages attivo (`has_pages: true`). Workflow “Radar Voli” id 461288851. Fino all’allineamento ogni giro falliva con `ImportError: attempted relative import with no known parent package` (`python -m radar`).
* &#91;2026-12-30\] Ricerche attuali: “Barcellona 16-19 aprile”, “Barcellona un weekend”, “Ovunque sotto 70 euro maggio-luglio” (prima: “Barcellona ponte del 1° maggio” al posto della prima).
* &#91;2026-12-20\] Prove offline: 26 test superati, anche con Python 3.12 e librerie installate da zero. Con Wizz Air: 29 test superati (anche con Python 3.12). Con le fasce orarie (30/12): 32.
* &#91;2026-12-20\] Prova da riga di comando (solo API REST di `gh`): `gh api -X POST repos/giovannimariaellerani/radar_voli/actions/workflows/radar.yml/dispatches -f ref=main -f 'inputs[modalita]=prova'`.

* &#91;2026-12-20\] Primo giro di prova dopo l’allineamento (run 50644308164, modalità prova): `Ryanair: 30 richieste riuscite, 0 fallite`; `Google Voli: 0 richieste riuscite, 3 fallite, 12 saltate perché la fonte non risponde` con `IndexError: list index out of range`; `Messaggi inviati: 5`; storico salvato e pagina pubblicata.
* &#91;2026-12-20\] Ryanair, stesso volo VCE→BCN 11–13 mar 2027: 1 adulto andata 27,29 + ritorno 18,99 = 46,28 €; 2 adulti 54,58 + 37,98 = 92,56 €.
* &#91;2026-12-20\] Errore Google riprodotto: `fast_flights/parser.py` riga 59, `payload[7][1][0]`. La pagina ricevuta è quella iniziale di Google Voli (titolo “Trova voli economici nel mondo…”), con le date lette e gli aeroporti vuoti; `ds:1` di 204 caratteri. Con l’indirizzo `/travel/flights/search` e gli aeroporti nel formato del sito (`{1: 1, 2: "VCE"}`) a volte arriva una pagina di risultati con `errorHasStatus: true`, a volte senza `ds:1`.
* &#91;2026-12-20\] Ambiente cloud personale “radar_voli” per le sessioni di Claude Code: rete aperta verso `www.google.com`, `consent.google.com`, `www.gstatic.com`, `services-api.ryanair.com`; script di preparazione `pip install -q -r requirements-dev.txt` (non ancora provato in una sessione nuova). Aggiunti poi per le prove delle compagnie: `wizzair.com`, `www.wizzair.com`, `be.wizzair.com`, `azair.eu`, `www.azair.eu`, `www.easyjet.com`, `www.volotea.com`.
* &#91;2026-12-20\] Correzione Ryanair confermata dal giro 50646771050: “Barcellona un weekend” 46,28 € a persona (prima 92,56).
* &#91;2026-12-20\] Prova Google Voli con browser automatico (Chromium + Playwright, modulo compilato come una persona: aeroporti, date in formato `30/04/2027`, “Fine”, “Cerca”): il modulo funziona, ma la richiesta dei risultati `GetShoppingResults` torna con `ErrorResponse` e la pagina mostra “Spiacenti. Si è verificato un problema.”. Stesso esito dalla sessione di Claude Code e dai server di GitHub (run 50648565505, ramo di prova, ~3 minuti). Dalla sessione di Claude Code, dopo molte prove, Google ha mostrato anche il reCAPTCHA “traffico insolito”. Indirizzo di ricerca creato dal sito: `/travel/flights/search?tfs=CBwQAhoe…` (campo 2 = 2, data nel campo 2 di ogni tratta).
* &#91;2026-12-20\] Wizz Air, provato dalla sessione di Claude Code (server di data center, nessuna iscrizione). Versione delle API letta dalla pagina `www.wizzair.com/it-it` → `be.wizzair.com/29.33.0` (`wizzair.com/buildnumber` dà 404). `GET /Api/asset/map?languageCode=it-it` (700 KB): da VCE 36 mete (AGP, AHO, ALC, ATH, BBU, BCN, BIO, BOD, BUD, CAG, CLJ, CRA, CTA, EVN, IAS, KRK, KUT, LCA, LON, LTN, MAD, NAP, OTP, PMO, RMO, SCV, SKP, SSH, SVQ, TIA, TLL, TLV, TSR, VLC, WAW, WSW); da TSF 9 (BBU, CLJ, CRA, IAS, OTP, SCV, SKP, TIA, TSR). `POST /Api/search/timetable` con `flightList` (andata e ritorno), `priceType: "regular"`, `adultCount: 1`: prezzo più basso di ogni giorno e orari. Esempi: VCE→TIA 10/01/2027 17,99 €, 12/01 14,99 €; VCE→BUD marzo 2027 23,99–29,99 €. VCE↔BCN: nessun volo in gen–feb 2027 né dal 25/04 al 10/05/2027. Secondo la libreria Flywizz 0.2.1 (documentazione su PyPI): finestra massima 42 giorni, prezzi nella valuta dell’aeroporto di partenza, giorni senza prezzo (`checkPrice`), ricerca completa `search/search` bloccata da Kasada.
* &#91;2026-12-20\] Wizz Air, altri dati verificati dal vivo: il prezzo di `search/timetable` è già a persona (con 2 adulti 24,99 invece di 23,99 € in un giorno: è il prezzo per persona della tariffa disponibile per 2); i ritorni da KRK, TIA, TLV, OTP, SKP e BUD arrivano in euro; una finestra di 43 giorni viene accettata (il codice resta a 42); niente numeri di volo. Primo giro reale in una cartella separata (Ryanair + Wizz Air, ricerche di Giovanni): `Ryanair: 30 richieste riuscite`, `Wizz Air: 40 richieste riuscite, 0 fallite`, 1 minuto e 50 secondi; migliori Wizz per “Ovunque”: Tirana da TSF 29,98 €, Budapest 34,98 €, Alicante 39,98 €. Richieste Wizz necessarie per le ricerche attuali: 130 (1 + 3 + 126) → coperte in 4 giri.
* &#91;2026-12-20\] Primo giro con Wizz Air sui server di GitHub (run 50670239613, modalità normale): `Ryanair: 30 richieste riuscite, 0 fallite`, `Wizz Air: 38 richieste riuscite, 2 fallite` (HTTP 503 su VCE→SCV e VCE→SKP, temporanei), `Messaggi inviati: 1`. Migliori per “Ovunque”: Tirana 29,98 €, Budapest 34,98 €, Alicante 39,98 € (tutti Wizz Air).
* &#91;2026-12-30\] Ryanair, filtro orari verificato dal vivo (VCE→BCN, 2 adulti, apr–mag 2027, 2–3 notti, gio/ven/sab): senza filtro la tariffa più bassa è sab 1/5 20:10 → mar 4/5 17:50; con `outboundDepartureTimeFrom=00:00`, `outboundDepartureTimeTo=14:00`, `inboundDepartureTimeFrom=15:00`, `inboundDepartureTimeTo=23:59` diventa gio 8/4 06:15 → sab 10/4 22:40 (65,98 € a persona). Giro reale con le fasce 5–15 / 15–24 (cartella separata): “Barcellona un weekend” 65,98 € (8–10 apr) e 69,80 € (15–17 apr), tutti con partenza 06:15 e ritorno 22:40; “Barcellona 16-19 aprile” 110,98 € (ven 16/4 09:00 → lun 19/4 22:50). Giri su GitHub del 30/12: 52811351674, 52812433852 (avviso 60,68 €), 52813810931 (3 avvisi weekend), tutti Ryanair 26/26 e Wizz Air 40/40.
* &#91;2026-12-20\] easyJet: `GET www.easyjet.com/ejcms/cache2m/api/inspireme/getroutedata?currencyId=4&originIata=VCE&sc_lang=en` risponde senza browser: 13 mete da VCE (LYS, NCE, BSL, GVA, AMS, CDG, ORY, BER, BRS, MAN, EDI, LGW, BOD), da 9 a 24 date di sola andata per meta nell’arco di un anno, prezzi come 17,554 € (probabilmente convertiti). `api/routepricing/v3/searchfares/GetAllFaresByDate` risponde ma con elenco vuoto, anche su LGW→BCN.

## Provato e scartato

- &#91;2026-12-20\] Amadeus Self-Service API — chiusa il 17 luglio 2026, chiavi disattivate.
- &#91;2026-12-20\] Kiwi.com Tequila — accesso solo su invito.
- &#91;2026-12-20\] SerpApi Google Flights — piano gratuito di 250 ricerche al mese, insufficiente per controlli orari; il piano da 25 $ al mese è escluso dal vincolo “solo gratis”.
- &#91;2026-12-20\] Travelpayouts / Aviasales Data API — prezzi in cache delle ricerche altrui e iscrizione necessaria; tenuta come possibile fonte aggiuntiva per “ovunque”.
- &#91;2026-12-20\] GitHub Pages “deploy from a branch” — incertezza sui push fatti dal bot; scelto il deploy via Actions.
- &#91;2026-12-20\] Repository privato — Pages non disponibile con l’account gratuito e minuti limitati.
- &#91;2026-12-20\] Comandi via Telegram (es. `/cerca VCE LON 60`) — Giovanni ha scelto di modificare il file.

* &#91;2026-12-20\] Caricamento di cartelle dal sito GitHub — la cartella `.github` nascosta non è partita e le cartelle `radar/` e `docs/` sono finite “appiattite” nella radice (l’`__init__.py` di `sources` sovrascritto). Sostituito dalla struttura a file unico.
* &#91;2026-12-20\] `fast-flights` 3.1.0 così com’è, senza browser — Google manda pagine senza voli: 0 richieste riuscite dai server di GitHub e dalla sessione di Claude Code. È l’ultima versione su PyPI (18/08/2026).
* &#91;2026-12-20\] Integrazioni di `fast-flights` Bright Data e SearchApi — a pagamento, escluse dal vincolo “solo gratis”.
* &#91;2026-12-20\] Aeroporti nel formato del sito (`{1: 1, 2: codice}`) e indirizzo `/search` — risposte di Google incostanti, nessun volo letto.
* &#91;2026-12-20\] Google Voli con browser automatico (Chromium) sui server di GitHub — Google rifiuta i risultati ai server dei data center (`ErrorResponse` in `GetShoppingResults`): il browser non basta. Riprovare solo con un modo per uscire da un indirizzo non da data center.
* &#91;2026-12-20\] Volotea diretto — `www.volotea.com` risponde con la pagina di controllo anti-robot Incapsula.
* &#91;2026-12-20\] Skyscanner — ricontrollato: la Travel API è solo per partner approvati (requisito indicato: almeno 100.000 utenti attivi al mese); le alternative trovate (RapidAPI, Apify) sono a pagamento o limitate.
* &#91;2026-12-20\] AZair (motore che riunisce le low cost) — il sito risponde, ma i nomi degli aeroporti vanno presi da un elenco su un altro sito e anche VCE→TIA a gennaio dà “no flights”: per ora non affidabile.
* &#91;2026-12-20\] easyJet tariffe complete (`routepricing`) — elenchi vuoti senza browser.
* &#91;2026-12-20\] Servizi Apify per easyJet, Volotea, Wizz Air — a pagamento, esclusi dal vincolo “solo gratis”.
* &#91;2026-12-20\] Vueling — `www.vueling.com` risponde “Access Denied” (Akamai, HTTP 403) a un server di data center; secondo un servizio Apify anche le sue API bloccano gli indirizzi dei data center.
* &#91;2026-12-20\] Eurowings e Transavia — `www.eurowings.com` e `www.transavia.com` rispondono con la pagina di controllo Cloudflare (“Just a moment”, HTTP 403).

## Archivio

- Nessuna voce.
