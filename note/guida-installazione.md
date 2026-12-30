# Radar Voli: guida di installazione

Dec 20, 2026 · @Giovanni

## Cosa stai per installare

Radar Voli controlla ogni ora i prezzi dei voli da Venezia e Treviso, salva ogni prezzo e ti scrive su Telegram solo quando trova un affare. Gira gratis sui server di GitHub, anche a computer spento.

- **Costo**: zero. Servono un account GitHub gratuito e Telegram sul telefono.
- **Tempo**: circa 20 minuti, tutto dal browser. Non serve installare niente sul computer.
- **Cosa ti serve**: il file `radar-voli.zip` che ti ho mandato in chat, estratto in una cartella.

I passi sono sei: bot Telegram, progetto su GitHub, segreti, pagina dello storico, prova, ricerche tue.

## Passo 1 · Crea il bot Telegram

Il bot è il “contatto” che ti scriverà gli avvisi. Alla fine di questo passo avrai due codici: il **token** e il **chat id**.

1. Su Telegram cerca **@BotFather** (ha la spunta blu) e premi **Avvia**.
2. Scrivi `/newbot`.
3. Come nome scrivi `Radar Voli`.
4. Come nome utente scrivi qualcosa di unico che finisca con `bot`, per esempio `radarvoli_giovanni_bot`.
5. BotFather risponde con il **token**, una riga simile a `123456789:AAH...xyz`. Copialo in un posto sicuro.
6. Apri il link al tuo bot che BotFather ti ha dato e premi **Avvia** (o scrivi `/start`). Senza questo il bot non può scriverti.
7. Nel browser apri questo indirizzo, mettendo il tuo token al posto di `TOKEN`: `https://api.telegram.org/botTOKEN/getUpdates`
8. Nella pagina cerca `"chat":{"id":` seguito da un numero, per esempio `"chat":{"id":123456789`. Quel numero è il **chat id**.

Se la pagina mostra `"result":[]`, scrivi un messaggio qualsiasi al bot e ricarica.

Il token è una password: non incollarlo in chat con Claude né in `config.yaml`. Va solo nei segreti di GitHub (Passo 3).

## Passo 2 · Crea il progetto su GitHub e carica i file

1. Vai su [github.com](https://github.com) e accedi (o crea un account gratuito).
2. In alto a destra premi **+** → **New repository**.
3. Come nome scrivi `radar-voli` (va bene anche un altro nome). Scegli **Public**. Non spuntare “Add a README”. Premi **Create repository**.
4. Nella pagina che si apre premi il link **uploading an existing file**.
5. Dalla cartella estratta dallo zip trascina i cinque file: `config.yaml`, `radar_voli.py`, `index.html`, `requirements.txt`, `README.md`. Premi **Commit changes**.
6. Crea il file dell’orario: **Add file** → **Create new file**. Come nome scrivi `.github/workflows/radar.yml` (le barre creano le cartelle), incolla il testo dell’Appendice in fondo a questa guida e premi **Commit changes**.

Non serve caricare cartelle: tutto il radar sta nel file `radar_voli.py`. Il file dell’orario va creato a mano perché il caricamento dal sito non porta con sé la cartella `.github`, che è nascosta.

Perché pubblico: così i controlli orari sono gratuiti senza limiti e la pagina dello storico funziona con l’account gratuito. Chiunque abbia il link vede quali rotte segui e i prezzi raccolti; il token di Telegram resta nascosto.

## Passo 3 · Aggiungi i segreti di Telegram

I segreti sono il posto sicuro dove GitHub custodisce token e chat id: non compaiono mai nei file né nei registri.

1. Nel progetto apri **Settings** → **Secrets and variables** → **Actions**.
2. Premi **New repository secret** e crea i due segreti qui sotto, uno alla volta. I nomi vanno scritti esattamente così, in maiuscolo.

| Name | Secret |
| --- | --- |
| `TELEGRAM_TOKEN` | il token di BotFather (Passo 1, punto 5) |
| `TELEGRAM_CHAT_ID` | il numero trovato con getUpdates (Passo 1, punto 8) |

## Passo 4 · Attiva la pagina dello storico

La pagina con grafici e offerte attuali viene pubblicata con GitHub Pages a ogni controllo.

1. Nel progetto apri **Settings** → **Pages**.
2. In **Build and deployment**, alla voce **Source**, scegli **GitHub Actions**. Non serve salvare altro.

L’indirizzo della pagina sarà `https://<tuo-nome-utente>.github.io/<nome-del-progetto>/`, scritto tutto in minuscolo. Conviene salvarlo tra i preferiti del telefono.

## Passo 5 · Primo avvio di prova

La prova serve a verificare che Telegram sia collegato e che Ryanair e Wizz Air rispondano dai server di GitHub. Questo controllo non ho potuto farlo io: è il momento della verità.

1. Apri la scheda **Actions**. Se GitHub chiede di abilitare i workflow, conferma.
2. A sinistra scegli **Radar Voli**, poi a destra **Run workflow**. Lascia `prova` e premi il pulsante verde.
3. Dopo 2–3 minuti su Telegram devono arrivare un messaggio “Radar Voli è collegato!”, il riepilogo e, se ci sono già prezzi sotto budget, i primi avvisi.
4. Apri il giro appena fatto, poi il passaggio **Controlla i voli**. Cerca le due righe con il conteggio delle richieste:

| Cosa leggi | Cosa significa |
| --- | --- |
| `Ryanair: 30 richieste riuscite, 0 fallite` (il numero dipende dalle ricerche) | Ryanair funziona |
| `Wizz Air: 40 richieste riuscite, 0 fallite` (al massimo 40 per giro) | Wizz Air funziona |
| `0 richieste riuscite` per una fonte | Quella fonte è bloccata: mandami le righe di errore sopra il conteggio |
| `Telegram non configurato` | Mancano i segreti, o hanno un nome diverso |

Da qui in poi il radar parte da solo ogni ora, al minuto 17. Nelle ore di traffico GitHub può ritardare un giro di qualche minuto.

## Passo 6 · Scrivi le tue ricerche

Il file `config.yaml` contiene tre ricerche di esempio, una per tipo: sostituiscile con i viaggi che ti interessano davvero. Si modifica anche dal telefono.

1. Nel progetto apri `config.yaml` (oppure premi **✏️ Modifica ricerche** nella pagina dello storico) e premi la matita in alto a destra.
2. Modifica, aggiungi o cancella ricerche. Ognuna inizia con `- nome:`.
3. Premi **Commit changes**. Il giro successivo usa i nuovi valori.

| Voglio cercare | Cosa scrivere |
| --- | --- |
| Date precise | `andata: 2027-04-30` e `ritorno: 2027-05-03` |
| Solo andata | `andata` senza `ritorno` |
| Date flessibili | `andata_dal`, `andata_al` e `notti: [2, 3]` |
| Solo partenze di venerdì o sabato | `giorni_partenza: [ven, sab]` |
| Partire la mattina e tornare la sera | `orari_andata: 5-15` e `orari_ritorno: 15-24` (ora di partenza di ciascun volo; 24 = mezzanotte) |
| Tutti gli aeroporti di una città | `destinazione: LON` (anche PAR, MIL, ROM, BRU, STO, OSL, NYC, TYO) |
| Tutte le mete di uno o più paesi | `destinazione: [Spagna, Portogallo]` (solo voli Ryanair) |
| Qualsiasi meta | `destinazione: ovunque` |
| Due persone | `passeggeri: 2` (il budget resta a persona) |
| Anche voli con scalo | `solo_diretti: false` |
| Mettere in pausa | `attiva: false` |

Tre regole di scrittura: i rientri si fanno con gli spazi e mai con il tasto Tab; le date si scrivono `2027-03-15`; il budget è in euro, a persona, andata e ritorno.

Se scrivi male una ricerca, il radar salta solo quella, continua con le altre e su Telegram ti spiega cosa correggere e dove (lo stesso avviso compare in cima alla pagina dello storico). Puoi cambiare date, mete, partenze, notti e budget quando vuoi: lo storico della ricerca resta; riparte da zero solo se cambi il nome. In cima a `config.yaml` c'è un promemoria di tutti i campi, e dalla pagina dello storico ci arrivi con il pulsante **✏️ Modifica ricerche**.

## Cosa aspettarti

Ogni volo viene confrontato con la **media della sua tratta**: i prezzi visti negli ultimi giorni per lo stesso percorso, con partenze entro 45 giorni prima o dopo. Il giudizio va da *Affare eccezionale* (almeno 35% sotto la media) a *Ottimo prezzo* (20%), *Sotto la media* (8%), *Nella media* e *Sopra la media*. Ogni messaggio lo riporta.

| Messaggio | Quando arriva |
| --- | --- |
| Affare trovato | Un volo sotto il tuo budget, oppure almeno 20% sotto la media della sua tratta anche se supera il budget |
| Prezzo sceso (era X €) | Un volo già segnalato che ora costa almeno il 10% in meno |
| Nuovo minimo storico | Il prezzo più basso mai visto per quella ricerca, dopo 24 controlli |
| Riepilogo | Ogni mattina all’ora scelta, con prezzo attuale, giudizio e tendenza rispetto al giorno prima |

Fino a 3 voli da segnalare arrivano in messaggi separati; se sono di più, un solo elenco con i 5 più convenienti rispetto alla media. Nelle ricerche “ovunque” e per paese il radar ragiona meta per meta. Se una fonte non risponde per 6 ore di fila arriva un avviso, e un altro quando torna; prima di dare per fallita una richiesta la riprova fino a 3 volte.

Ogni messaggio ha il link per prenotare e quello a Google Voli con la stessa ricerca già impostata. Al primo giro è normale ricevere più avvisi insieme, raccolti in un elenco. Nella pagina dello storico puoi ordinare le offerte per convenienza, prezzo o data; quelle viste per la prima volta nelle ultime 24 ore sono segnate come nuove.

## Limiti da conoscere

- **Fonti non ufficiali.** Ryanair e Wizz Air sono letti come li legge un browser, gratis ma senza garanzie: se cambiano qualcosa, una fonte può smettere di funzionare. Il radar continua con l’altra e ti avvisa. Google Voli è spento dal 20/12/2026 perché non dà prezzi ai server di GitHub.
- **Mancano easyJet e Volotea.** Il radar legge Ryanair e Wizz Air, anche per “ovunque”. easyJet e Volotea non hanno prezzi leggibili gratis dai server: i loro voli non compaiono.
- **Le ricerche grandi richiedono tempo.** Wizz Air fa al massimo 40 richieste all’ora, a rotazione: “ovunque” su tre mesi (circa 130 richieste) viene coperto in circa 4 ore.
- **Solo il volo.** I prezzi sono a persona, senza bagaglio grande, scelta del posto o altri extra. Controllali sempre sul sito prima di prenotare.
- **Progetto pubblico.** Le rotte che segui e lo storico dei prezzi sono visibili a chi ha il link del progetto.

## Se qualcosa non va

| Problema | Cosa fare |
| --- | --- |
| Su Telegram non arriva niente | Controlla i nomi dei segreti (`TELEGRAM_TOKEN`, `TELEGRAM_CHAT_ID`) e di aver premuto **Avvia** nella chat con il bot |
| Nel registro leggi “invio rifiutato (chat not found)” | Il chat id è sbagliato: ripeti il Passo 1 dal punto 7 |
| Nel registro leggi “invio rifiutato (Unauthorized)” | Il token è sbagliato o incompleto: ricopialo da BotFather |
| Un giro è segnato in rosso | Quasi sempre `config.yaml` non si legge più (rientri o tasto Tab): il messaggio su Telegram dice dove |
| La pagina dello storico non si apre | Settings → Pages → Source deve essere **GitHub Actions**; poi aspetta il giro successivo |
| “Ryanair (o Wizz Air) non risponde” | Se dura più di un giorno, mandami il messaggio di errore: probabilmente la fonte è cambiata |
| I controlli si sono fermati da soli | In Actions, se compare il pulsante **Enable workflow**, premilo |
| Vuoi fermare il radar | Actions → Radar Voli → menu **…** → **Disable workflow** |

## Appendice · Il file radar.yml

È il contenuto del file `.github/workflows/radar.yml` (Passo 2, punto 6). Incollalo così com’è, rientri compresi. Se il file esiste già, aprilo, premi la matita, cancella tutto e incolla questo.

```yaml
name: Radar Voli

on:
  schedule:
    - cron: "17 * * * *"        # ogni ora, al minuto 17
  workflow_dispatch:            # pulsante "Run workflow" per un controllo a mano
    inputs:
      modalita:
        description: "prova = messaggio di test + riepilogo subito"
        type: choice
        default: prova
        options: [prova, normale]

permissions:
  contents: write     # per salvare lo storico nel progetto
  pages: write        # per pubblicare la pagina con i grafici
  id-token: write

concurrency:
  group: radar-voli
  cancel-in-progress: false

jobs:
  controlla:
    runs-on: ubuntu-latest
    timeout-minutes: 15
    environment:
      name: github-pages
      url: ${{ steps.pagina.outputs.page_url }}
    steps:
      - name: Scarica il progetto
        uses: actions/checkout@v6

      - name: Prepara Python
        uses: actions/setup-python@v6
        with:
          python-version: "3.12"
          cache: pip

      - name: Installa le librerie
        run: pip install -r requirements.txt

      - name: Controlla i voli
        env:
          TELEGRAM_TOKEN: ${{ secrets.TELEGRAM_TOKEN }}
          TELEGRAM_CHAT_ID: ${{ secrets.TELEGRAM_CHAT_ID }}
          MODALITA: ${{ inputs.modalita || 'normale' }}
        run: python -I radar_voli.py

      - name: Salva lo storico
        if: always()
        run: |
          if [ ! -d dati ]; then echo "Niente da salvare."; exit 0; fi
          git config user.name "radar-voli"
          git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
          git add dati
          if git diff --cached --quiet; then echo "Niente da salvare."; exit 0; fi
          git commit -q -m "Prezzi aggiornati $(date -u +'%Y-%m-%d %H:%M') UTC"
          for tentativo in 1 2 3; do
            git pull -q --rebase && git push -q && exit 0
            sleep 5
          done
          echo "Impossibile salvare lo storico in questo giro." && exit 1

      - name: Prepara la pagina
        if: always()
        run: |
          mkdir -p _site/data
          cp index.html _site/
          for f in dashboard.json storico.csv; do
            if [ -f "dati/$f" ]; then cp "dati/$f" _site/data/; fi
          done

      - name: Carica la pagina
        if: always()
        uses: actions/upload-pages-artifact@v5
        with:
          path: _site

      - name: Pubblica la pagina
        if: always()
        id: pagina
        continue-on-error: true   # se GitHub Pages non è ancora attivo, il radar funziona lo stesso
        uses: actions/deploy-pages@v5
```
