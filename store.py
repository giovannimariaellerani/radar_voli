"""Archivio su file: storico dei prezzi, offerte recenti e stato del radar.

Tutto sta in docs/data/, così la pagina dello storico può leggerlo.
"""

from __future__ import annotations

import csv
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .config import Ricerca
from .model import Offerta
from .util import ROMA

CAMPI_STORICO = ["ts", "ricerca", "prezzo", "origine", "destinazione",
                 "andata", "ritorno", "compagnia", "fonte"]

# Per quanto tempo un prezzo letto resta valido se la fonte non risponde.
FRESCHEZZA = {"ryanair": timedelta(hours=6), "google": timedelta(hours=48)}


def iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def da_iso(testo: str) -> datetime:
    return datetime.fromisoformat(testo.replace("Z", "+00:00"))


def _scrivi_json(percorso: Path, dati, compatto: bool = False) -> None:
    tmp = percorso.with_suffix(percorso.suffix + ".tmp")
    testo = (json.dumps(dati, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
             if compatto else json.dumps(dati, ensure_ascii=False, sort_keys=True, indent=1))
    tmp.write_text(testo, encoding="utf-8")
    os.replace(tmp, percorso)


def _leggi_json(percorso: Path) -> dict:
    try:
        return json.loads(percorso.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return {}


class Archivio:
    def __init__(self, cartella: str | Path):
        self.cartella = Path(cartella)
        self.cartella.mkdir(parents=True, exist_ok=True)
        self.p_stato = self.cartella / "stato.json"
        self.p_cache = self.cartella / "cache.json"
        self.p_storico = self.cartella / "storico.csv"
        self.p_dashboard = self.cartella / "dashboard.json"
        self.stato: dict = _leggi_json(self.p_stato)
        self.cache: dict = _leggi_json(self.p_cache)
        self._storico: dict[str, list[tuple[datetime, float]]] | None = None
        self._nuove: list[dict] = []

    # ---------- storico ----------
    def _carica_storico(self) -> None:
        self._storico = {}
        if not self.p_storico.exists():
            return
        with self.p_storico.open(encoding="utf-8", newline="") as f:
            for riga in csv.DictReader(f):
                try:
                    self._storico.setdefault(riga["ricerca"], []).append(
                        (da_iso(riga["ts"]), float(riga["prezzo"])))
                except (KeyError, ValueError):
                    continue

    def storico(self, rid: str) -> list[tuple[datetime, float]]:
        if self._storico is None:
            self._carica_storico()
        return self._storico.get(rid, [])

    def aggiungi_storico(self, rid: str, o: Offerta, ora: datetime) -> None:
        if self._storico is None:
            self._carica_storico()
        self._storico.setdefault(rid, []).append((ora, o.prezzo))
        self._nuove.append({
            "ts": iso(ora), "ricerca": rid, "prezzo": f"{o.prezzo:.2f}",
            "origine": o.origine, "destinazione": o.destinazione,
            "andata": o.andata, "ritorno": o.ritorno or "",
            "compagnia": o.compagnia.replace(",", " "), "fonte": o.fonte,
        })

    # ---------- offerte recenti ----------
    def aggiorna(self, rid: str, fonte: str, compito: str, offerte: list[Offerta],
                 ora: datetime) -> None:
        voci = self.cache.setdefault(rid, {})
        for chiave in [k for k, v in voci.items()
                       if v["fonte"] == fonte and v["compito"] == compito]:
            del voci[chiave]
        for o in offerte:
            voci[f"{fonte}|{o.chiave}"] = {
                "ts": iso(ora), "fonte": fonte, "compito": compito, "offerta": o.to_dict()}

    def offerte(self, r: Ricerca, ora: datetime) -> list[Offerta]:
        oggi = ora.astimezone(ROMA).date().isoformat()
        migliori: dict[str, Offerta] = {}
        for voce in self.cache.get(r.id, {}).values():
            if ora - da_iso(voce["ts"]) > FRESCHEZZA.get(voce["fonte"], timedelta(hours=6)):
                continue
            o = Offerta.from_dict(voce["offerta"])
            if o.andata[:10] < oggi or o.destinazione in r.escludi:
                continue
            attuale = migliori.get(o.chiave)
            if attuale is None or o.prezzo < attuale.prezzo:
                migliori[o.chiave] = o
        elenco = sorted(migliori.values(), key=lambda o: (o.prezzo, o.andata))
        if r.tipo == "ovunque":
            viste, unica = set(), []
            for o in elenco:
                if o.destinazione not in viste:
                    viste.add(o.destinazione)
                    unica.append(o)
            elenco = unica
        return elenco

    # ---------- copertura di Google ----------
    def segna_visto(self, rid: str, compito: str, ora: datetime) -> None:
        self.stato.setdefault("google_visti", {}).setdefault(rid, {})[compito] = iso(ora)

    def copertura(self, rid: str, chiavi: list[str], ora: datetime) -> tuple[int, int]:
        visti = self.stato.get("google_visti", {}).get(rid, {})
        limite = ora - FRESCHEZZA["google"]
        fatti = sum(1 for k in chiavi if k in visti and da_iso(visti[k]) >= limite)
        return fatti, len(chiavi)

    # ---------- pulizia e salvataggio ----------
    def pulisci(self, ids_validi: set[str], ora: datetime) -> None:
        for rid in list(self.cache):
            if rid not in ids_validi:
                del self.cache[rid]
                continue
            for k in [k for k, v in self.cache[rid].items()
                      if ora - da_iso(v["ts"]) > timedelta(days=3)]:
                del self.cache[rid][k]
        for sezione in ("google_visti", "cursori_google", "avvisi"):
            blocco = self.stato.get(sezione, {})
            for rid in [r for r in blocco if r not in ids_validi]:
                del blocco[rid]
        limite = ora - FRESCHEZZA["google"]
        for visti in self.stato.get("google_visti", {}).values():
            for k in [k for k, t in visti.items() if da_iso(t) < limite]:
                del visti[k]

    def salva(self, dashboard: dict | None = None) -> None:
        if self._nuove:
            nuovo_file = not self.p_storico.exists()
            with self.p_storico.open("a", encoding="utf-8", newline="") as f:
                scrittore = csv.DictWriter(f, fieldnames=CAMPI_STORICO)
                if nuovo_file:
                    scrittore.writeheader()
                scrittore.writerows(self._nuove)
            self._nuove = []
        _scrivi_json(self.p_stato, self.stato)
        _scrivi_json(self.p_cache, self.cache, compatto=True)
        if dashboard is not None:
            _scrivi_json(self.p_dashboard, dashboard)
