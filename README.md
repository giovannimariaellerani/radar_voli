# Radar Voli ✈️

Un radar personale dei prezzi dei voli. Ogni ora controlla le ricerche scritte in
`config.yaml`, salva ogni prezzo e scrive su Telegram solo quando trova un affare.
Gira gratis su GitHub, anche a computer spento.

## Cambiare cosa cerca

Apri `config.yaml` su GitHub, premi la matita ✏️, modifica e salva con **Commit changes**.
Dal controllo successivo il radar usa i nuovi valori. Dalla pagina dello storico ci arrivi
con il pulsante **✏️ Modifica ricerche**, anche dal telefono. In cima a `config.yaml` c'è un
promemoria di tutti i campi.

| Campo | Cosa fa | Esempio |
|---|---|---|
| `nome` | Nome della ricerca (deve essere unico) | `Londra un weekend di marzo` |
| `partenze` | Aeroporti di partenza | `[VCE, TSF]` |
| `destinazione` | Aeroporto, città (`LON`, `PAR`, `MIL`, `ROM`, `BRU`...), paese, elenco, oppure `ovunque` | `BCN` · `LON` · `Spagna` · `[Spagna, Portogallo]` |
| `andata` + `ritorno` | Date precise (senza `ritorno` = solo andata) | `2027-04-30` |
| `andata_dal` + `andata_al` | Finestra in cui puoi partire | `2027-03-01` / `2027-03-31` |
| `notti` | Durata del viaggio, minimo e massimo (senza = solo andata) | `[2, 3]` |
| `giorni_partenza` | Facoltativo: giorni in cui vuoi partire | `[ven, sab]` |
| `orari_andata` | Facoltativo: fascia oraria di partenza del volo di andata (24 = mezzanotte) | `5-15` |
| `orari_ritorno` | Facoltativo: fascia oraria di partenza del volo di ritorno | `15-24` |
| `budget` | Euro a persona, andata e ritorno | `60` |
| `passeggeri` | Da 1 a 9 (di default 1) | `2` |
| `solo_diretti` | `true` o `false` (di default `true`) | `true` |
| `escludi` | Per `ovunque` e paesi: aeroporti da ignorare | `[CAG, PMO]` |
| `attiva` | `false` per mettere in pausa | `false` |

Puoi cambiare date, mete, partenze, notti e budget quando vuoi: lo storico della ricerca resta.
Riparte da zero solo se cambi il nome (se trasformi una ricerca in un'altra, dalle un nome nuovo).

Se scrivi male una ricerca, il radar salta solo quella, continua con le altre e ti scrive su
Telegram cosa correggere; lo stesso avviso compare in cima alla pagina dello storico. Si ferma del
tutto solo se il file non si legge più (di solito un rientro sbagliato o il tasto Tab).

## Quando ti scrive

Ogni volo viene confrontato con la **media della sua tratta**: i prezzi visti negli ultimi
30 giorni per lo stesso percorso, con partenze entro 45 giorni prima o dopo. Ne esce un giudizio:
*Affare eccezionale* (almeno 35% sotto la media), *Ottimo prezzo* (20%), *Sotto la media* (8%),
*Nella media*, *Sopra la media*.

- **Affare trovato**: un volo sotto il tuo budget, oppure almeno 20% sotto la media della sua tratta
  anche se supera il budget.
- **Prezzo sceso (era X €)**: un volo già segnalato che costa almeno il 10% in meno.
- **Nuovo minimo storico**: il prezzo più basso mai visto per quella ricerca (dopo 24 controlli).
- **Riepilogo giornaliero**: ogni mattina, con prezzo attuale, giudizio e tendenza.

Fino a 3 voli da segnalare arrivano in messaggi separati; se sono di più, un solo elenco con i
5 più convenienti rispetto alla media. Nelle ricerche "ovunque" e per paese si ragiona meta per meta.
Se una fonte non risponde per 6 ore di fila ti avvisa, e ti avvisa di nuovo quando torna.
Ogni richiesta viene ritentata fino a 3 volte prima di darla per fallita; se le prime 3
richieste a una fonte falliscono tutte, in quel giro il radar salta le altre.

Le soglie si cambiano nella sezione `impostazioni` di `config.yaml`.

## Da dove prende i prezzi

- **Ryanair**: l'API pubblica delle tariffe del sito ryanair.com. Copre la ricerca
  "ovunque" e quella per paese. Il periodo viene diviso in blocchi di 14 giorni, una richiesta
  per blocco: più date proposte e più prezzi per calcolare le medie.
- **Wizz Air**: le API del sito wizzair.com, senza iscrizione. Da Venezia vola su circa
  35 mete, da Treviso su 9. Dà il prezzo più basso di ogni giorno, separato per andata e
  ritorno: il radar li abbina secondo le notti scelte. Copre anche "ovunque" e i paesi.
  Fa al massimo 40 richieste a ogni giro, a rotazione: copre tutte le ricerche in qualche ora.
- **Google Voli**: tramite la libreria open source `fast-flights`. Copre tutte le
  compagnie (easyJet, Wizz, Volotea, ITA...). Per le date flessibili controlla
  15 combinazioni a ogni giro, a rotazione, e le copre tutte in qualche ora.
  **Ora è spenta** (in `config.yaml` c'è `fonti: [ryanair, wizzair]`): dal 20/12/2026 Google
  non dà i prezzi ai server di GitHub, nemmeno con un browser automatico. Per riaccenderla
  aggiungi `google` all'elenco delle fonti.

Sono fonti gratuite ma non ufficiali: possono smettere di funzionare se i siti
cambiano qualcosa. I prezzi sono del solo volo, a persona, senza bagaglio grande:
verificali sempre sul sito prima di prenotare.

## Pagina dello storico

Grafici e offerte attuali sono su GitHub Pages, all'indirizzo
`https://<tuo-nome-utente>.github.io/<nome-del-progetto>/`. Si aggiorna a ogni giro.

## Controllo a mano

Scheda **Actions** → **Radar Voli** → **Run workflow**. Con `prova` ricevi subito un
messaggio di test e il riepilogo.

## Problemi comuni

| Sintomo | Cosa controllare |
|---|---|
| Nessun messaggio su Telegram | I segreti `TELEGRAM_TOKEN` e `TELEGRAM_CHAT_ID` in Settings → Secrets and variables → Actions; di aver scritto `/start` al bot |
| Giri segnati in rosso | Apri il giro in Actions: di solito `config.yaml` non si legge (rientri, tasto Tab); l'errore è spiegato anche su Telegram e nella pagina |
| La pagina non si apre | Settings → Pages → Source: **GitHub Actions** |
| Il radar si è fermato da solo | GitHub sospende i controlli automatici dopo 60 giorni senza attività: in Actions premi **Enable workflow** |

## File

Tutti i file stanno al primo livello del progetto, senza cartelle da caricare:

- `config.yaml`: le tue ricerche (l'unico file da modificare)
- `radar_voli.py`: tutto il codice del radar
- `index.html`: la pagina dello storico
- `requirements.txt`: le librerie da installare
- `.github/workflows/radar.yml`: l'orario dei controlli (si crea dal sito di GitHub)
- `dati/`: storico dei prezzi, medie delle tratte e stato, creata e aggiornata dal radar
