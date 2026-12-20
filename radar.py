"""Un giro completo del radar: legge le fonti, aggiorna lo storico, avvisa."""

from __future__ import annotations

import copy
import os
import random
import time
from datetime import date, datetime, timedelta
from pathlib import Path

from .alerts import (ETICHETTE_FONTI, statistiche, testo_errore_config, testo_fonte_ko,
                     testo_fonte_ok, testo_prova, testo_riepilogo, valuta)
from .config import ConfigError, Ricerca, carica_config
from .sources import GoogleVoli, Ryanair
from .store import Archivio, da_iso, iso
from .telegram import Telegram
from .util import ROMA, impronta

SOGLIA_GUASTO = 6                       # controlli falliti di fila prima di avvisare
PAUSE = {"ryanair": (0.8, 2.0), "google": (2.0, 4.5)}   # secondi tra una richiesta e l'altra
CLASSI_FONTI = {"ryanair": Ryanair, "google": GoogleVoli}


def url_pagina() -> str | None:
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    if "/" not in repo:
        return None
    proprietario, nome = repo.split("/", 1)
    if nome.lower() == f"{proprietario.lower()}.github.io":
        return f"https://{proprietario.lower()}.github.io/"
    return f"https://{proprietario.lower()}.github.io/{nome}/"


def pianifica_google(ricerche: list[Ricerca], fonte, stato: dict, massimo: int,
                     oggi: date) -> list:
    """Sceglie quali combinazioni chiedere a Google in questo giro.

    Le ricerche con poche combinazioni vengono controllate sempre; le altre
    a rotazione, ripartendo ogni volta da dove si era rimasti.
    """
    cursori = stato.setdefault("cursori_google", {})
    piano, a_rotazione = [], []
    for r in ricerche:
        compiti = fonte.compiti(r, oggi)
        if not compiti:
            continue
        if len(compiti) <= 4:
            piano += [(r, c) for c in compiti]
        else:
            a_rotazione.append((r, compiti))
    restanti = max(0, massimo - len(piano))
    inizio = {r.id: cursori.get(r.id, 0) % len(c) for r, c in a_rotazione}
    presi = {r.id: 0 for r, _ in a_rotazione}
    while restanti > 0 and any(presi[r.id] < len(c) for r, c in a_rotazione):
        for r, compiti in a_rotazione:
            if restanti == 0:
                break
            if presi[r.id] >= len(compiti):
                continue
            piano.append((r, compiti[(inizio[r.id] + presi[r.id]) % len(compiti)]))
            presi[r.id] += 1
            restanti -= 1
    for r, compiti in a_rotazione:
        cursori[r.id] = (inizio[r.id] + presi[r.id]) % len(compiti)
    return piano


def esegui(radice: Path, ora: datetime, modalita: str = "normale", fonti: dict | None = None,
           telegram: Telegram | None = None, attesa: bool = True) -> int:
    radice = Path(radice)
    archivio = Archivio(radice / "docs" / "data")
    stato = archivio.stato
    tg = telegram or Telegram.da_ambiente()
    pagina = os.environ.get("RADAR_URL_PAGINA") or url_pagina()

    # ---------- configurazione ----------
    try:
        imp, ricerche = carica_config(radice / "config.yaml")
    except ConfigError as e:
        errore = str(e)
        print("Errore in config.yaml:\n" + errore)
        precedente = stato.get("errore_config") or {}
        if (precedente.get("impronta") != impronta(errore)
                or ora - da_iso(precedente["ts"]) > timedelta(hours=24)):
            tg.invia(testo_errore_config(errore))
            stato["errore_config"] = {"impronta": impronta(errore), "ts": iso(ora)}
        archivio.salva()
        return 1
    messaggi: list[str] = []
    if stato.pop("errore_config", None):
        messaggi.append("✅ config.yaml è di nuovo corretto: il radar è ripartito.")

    oggi = ora.astimezone(ROMA).date()
    if fonti is None:
        fonti = {n: CLASSI_FONTI[n]() for n in imp.fonti}
    attive = [r for r in ricerche if r.attiva and r.andata_al >= oggi]
    archivio.pulisci({r.id for r in ricerche}, ora)
    print(f"Radar Voli · {ora.astimezone(ROMA):%d/%m/%Y %H:%M} · "
          f"{len(attive)} ricerche attive · fonti: {', '.join(fonti) or 'nessuna'}")

    # ---------- lettura delle fonti ----------
    esiti = {n: {"ok": 0, "ko": 0, "errore": ""} for n in fonti}

    def chiama(fonte, r: Ricerca, compito) -> None:
        try:
            offerte = fonte.esegui(r, compito, oggi)
            archivio.aggiorna(r.id, fonte.nome, compito.chiave, offerte, ora)
            if fonte.nome == "google":
                archivio.segna_visto(r.id, compito.chiave, ora)
            esiti[fonte.nome]["ok"] += 1
        except Exception as e:  # una fonte che sbaglia non deve fermare il giro
            errore = f"{type(e).__name__}: {e}"[:200]
            esiti[fonte.nome]["ko"] += 1
            esiti[fonte.nome]["errore"] = errore
            print(f"  [{fonte.etichetta}] {r.nome} · {compito.chiave} → {errore}")
        if attesa:
            time.sleep(random.uniform(*PAUSE.get(fonte.nome, (1, 2))))

    if "ryanair" in fonti:
        for r in attive:
            for compito in fonti["ryanair"].compiti(r, oggi):
                chiama(fonti["ryanair"], r, compito)
    if "google" in fonti:
        for r, compito in pianifica_google(attive, fonti["google"], stato,
                                           imp.google_max_per_controllo, oggi):
            chiama(fonti["google"], r, compito)

    # ---------- salute delle fonti ----------
    salute = stato.setdefault("fonti", {})
    problemi = []
    for nome, es in esiti.items():
        s = salute.setdefault(nome, {"errori_consecutivi": 0, "avvisato": False})
        etichetta = ETICHETTE_FONTI.get(nome, nome)
        print(f"  {etichetta}: {es['ok']} richieste riuscite, {es['ko']} fallite")
        if es["ok"] + es["ko"] == 0:
            continue
        s["ultimo_controllo"] = iso(ora)
        if es["ok"] > 0:
            if s.get("avvisato"):
                messaggi.append(testo_fonte_ok(etichetta))
            s.update(errori_consecutivi=0, avvisato=False, ultimo_ok=iso(ora), ultimo_errore="")
        else:
            s["errori_consecutivi"] = s.get("errori_consecutivi", 0) + 1
            s["ultimo_errore"] = es["errore"]
            if s["errori_consecutivi"] >= SOGLIA_GUASTO and not s.get("avvisato"):
                messaggi.append(testo_fonte_ko(etichetta, s["errori_consecutivi"], es["errore"]))
                s["avvisato"] = True
        if s.get("errori_consecutivi", 0) >= SOGLIA_GUASTO:
            problemi.append(f"⚠️ {etichetta} non risponde da {s['errori_consecutivi']} controlli.")

    # ---------- avvisi e storico ----------
    avvisi_prima = copy.deepcopy(stato.get("avvisi", {}))
    blocchi, schede = [], []
    for r in ricerche:
        scheda = {
            "id": r.id, "nome": r.nome, "tipo": r.tipo, "descrizione": r.descrizione(),
            "budget": r.budget, "passeggeri": r.passeggeri, "stato": "attiva",
            "attuale": None, "offerte": [], "media": None, "minimo": None, "n": 0,
            "variazione_24h": None, "copertura_google": None,
        }
        schede.append(scheda)
        if not r.attiva:
            scheda["stato"] = "in pausa"
            continue
        if r.andata_al < oggi:
            scheda["stato"] = "scaduta"
            blocchi.append({"ricerca": r, "scaduta": True})
            continue

        offerte = archivio.offerte(r, ora)
        st = statistiche(archivio.storico(r.id), ora, imp.giorni_media)
        testo = valuta(r, offerte, st, imp, stato, ora)
        if testo:
            messaggi.append(testo)
        if offerte:
            archivio.aggiungi_storico(r.id, offerte[0], ora)
        blocchi.append({"ricerca": r, "offerte": offerte, "stat": st})

        dopo = statistiche(archivio.storico(r.id), ora, imp.giorni_media)
        scheda.update({
            "attuale": ({**offerte[0].to_dict(), "sotto_budget": offerte[0].prezzo <= r.budget}
                        if offerte else None),
            "offerte": [o.to_dict() for o in offerte[:12 if r.tipo == "ovunque" else 8]],
            "media": round(dopo.media, 2) if dopo.media else None,
            "minimo": dopo.minimo, "n": dopo.n,
            "variazione_24h": (round(offerte[0].prezzo - dopo.prezzo_24h, 2)
                               if offerte and dopo.prezzo_24h is not None else None),
        })
        if "google" in fonti and r.destinazioni is not None:
            chiavi = [c.chiave for c in fonti["google"].compiti(r, oggi)]
            scheda["copertura_google"] = list(archivio.copertura(r.id, chiavi, ora))

    # ---------- riepilogo giornaliero ----------
    dovuto = (ora.astimezone(ROMA).hour >= imp.ora_riepilogo
              and stato.get("ultimo_riepilogo") != oggi.isoformat())
    if modalita == "prova":
        messaggi.insert(0, testo_prova(imp.ora_riepilogo, len(attive)))
    if dovuto or modalita == "prova":
        messaggi.append(testo_riepilogo(oggi, blocchi, problemi, pagina))

    # ---------- invio ----------
    riusciti = all([tg.invia(m) for m in messaggi]) if messaggi else True
    if riusciti:
        if dovuto:
            stato["ultimo_riepilogo"] = oggi.isoformat()
    else:
        # Telegram non ha accettato: riproviamo al prossimo giro.
        stato["avvisi"] = avvisi_prima
    print(f"  Messaggi inviati: {len(messaggi)}" + ("" if riusciti else " (con errori)"))

    dashboard = {
        "aggiornato": iso(ora),
        "repo": os.environ.get("GITHUB_REPOSITORY", ""),
        "impostazioni": {"giorni_media": imp.giorni_media,
                         "sotto_media_percento": imp.sotto_media_percento,
                         "ora_riepilogo": imp.ora_riepilogo},
        "fonti": {n: {"etichetta": ETICHETTE_FONTI.get(n, n), "attiva": n in fonti,
                      **salute.get(n, {})} for n in CLASSI_FONTI},
        "ricerche": schede,
    }
    archivio.salva(dashboard)
    return 0
