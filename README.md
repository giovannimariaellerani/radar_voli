# Radar Voli ✈️

Un radar personale dei prezzi dei voli. Ogni ora controlla le ricerche scritte in
`config.yaml`, salva ogni prezzo e scrive su Telegram solo quando trova un affare.
Gira gratis su GitHub, anche a computer spento.

## Cambiare cosa cerca

Apri `config.yaml` su GitHub, premi la matita ✏️, modifica e salva con **Commit changes**.
Dal controllo successivo il radar usa i nuovi valori.

| Campo | Cosa fa | Esempio |
|---|---|---|
| `nome` | Nome della ricerca (deve essere unico) | `Londra un weekend di marzo` |
| `partenze` | Aeroporti di partenza | `[VCE, TSF]` |
| `destinazione` | Aeroporto, città (`LON`, `PAR`, `MIL`, `ROM`, `BRU`...), elenco, oppure `ovunque` | `BCN` · `LON` · `[STN, LTN]` |
| `andata` + `ritorno` | Date precise (senza `ritorno` = solo andata) | `2027-04-30` |
| `andata_dal` + `andata_al` | Finestra in cui puoi partire | `2027-03-01` / `2027-03-31` |
| `notti` | Durata del viaggio, minimo e massimo (senza = solo andata) | `[2, 3]` |
| `giorni_partenza` | Facoltativo: giorni in cui vuoi partire | `[ven, sab]` |
| `budget` | Euro a persona, andata e ritorno | `60` |
| `passeggeri` | Da 1 a 9 (di default 1) | `2` |
| `solo_diretti` | `true` o `false` (di default `true`) | `true` |
| `escludi` | Solo per `ovunque`: mete da ignorare | `[CAG, PMO]` |
| `attiva` | `false` per mettere in pausa | `false` |

Se cambi nome, date, mete, partenze o notti, lo storico di quella ricerca riparte da zero.
Il budget puoi cambiarlo quando vuoi.

Se il file contiene un errore, il radar si ferma e ti scrive su Telegram cosa correggere.

## Quando ti scrive

- **Sotto budget**: il prezzo migliore è sotto il budget della ricerca.
- **Molto sotto la media**: almeno il 25% sotto la media degli ultimi 30 giorni.
- **Nuovo minimo storico**: il prezzo più basso mai visto per quella ricerca.
- **Riepilogo giornaliero**: ogni mattina alle 8, con prezzo attuale, media, minimo e tendenza.

Media e minimo storico entrano in gioco dopo 24 controlli (circa un giorno).
Lo stesso affare non viene ripetuto: ti riscrive solo se il prezzo scende ancora
(almeno 5%, oppure 10% per le singole mete della ricerca "ovunque").
Se una fonte non risponde per 6 ore di fila ti avvisa, e ti avvisa di nuovo quando torna.

Le soglie si cambiano nella sezione `impostazioni` di `config.yaml`.

## Da dove prende i prezzi

- **Ryanair**: l'API pubblica delle tariffe del sito ryanair.com. Copre la ricerca
  "ovunque" e tutte le finestre di date con una sola richiesta.
- **Google Voli**: tramite la libreria open source `fast-flights`. Copre tutte le
  compagnie (easyJet, Wizz, Volotea, ITA...). Per le date flessibili controlla
  15 combinazioni a ogni giro, a rotazione, e le copre tutte in qualche ora.

Sono fonti gratuite ma non ufficiali: possono smettere di funzionare se i siti
cambiano qualcosa. I prezzi sono del solo volo, a persona, senza bagaglio grande:
verificali sempre sul sito prima di prenotare.

## Pagina dello storico

Grafici e offerte attuali sono su GitHub Pages, all'indirizzo
`https://<tuo-nome-utente>.github.io/radar-voli/`. Si aggiorna a ogni giro.

## Controllo a mano

Scheda **Actions** → **Radar Voli** → **Run workflow**. Con `prova` ricevi subito un
messaggio di test e il riepilogo.

## Problemi comuni

| Sintomo | Cosa controllare |
|---|---|
| Nessun messaggio su Telegram | I segreti `TELEGRAM_TOKEN` e `TELEGRAM_CHAT_ID` in Settings → Secrets and variables → Actions; di aver scritto `/start` al bot |
| Giri segnati in rosso | Apri il giro in Actions: di solito è un errore in `config.yaml`, spiegato anche su Telegram |
| La pagina non si apre | Settings → Pages → Source: **GitHub Actions** |
| Il radar si è fermato da solo | GitHub sospende i controlli automatici dopo 60 giorni senza attività: in Actions premi **Enable workflow** |

## File

- `config.yaml`: le tue ricerche (l'unico file da modificare)
- `radar/`: il codice del radar
- `docs/index.html`: la pagina dello storico
- `docs/data/`: storico dei prezzi e stato, scritti dal radar
- `.github/workflows/radar.yml`: l'orario dei controlli
