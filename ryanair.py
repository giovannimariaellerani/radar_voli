"""Fonte Ryanair: l'API pubblica delle tariffe usata dal sito ryanair.com.

Non è un'API ufficiale per sviluppatori: è gratuita ma può cambiare senza
preavviso. Una chiamata restituisce la tariffa più bassa per ogni meta
nella finestra di date richiesta, ordinate dalla più economica.
"""

from __future__ import annotations

from datetime import date, timedelta

from ..config import Ricerca
from ..model import Compito, Offerta
from ..util import link_google, link_ryanair

BASE = "https://services-api.ryanair.com/farfnd/v4/"
GIORNI_EN = ["MONDAY", "TUESDAY", "WEDNESDAY", "THURSDAY", "FRIDAY", "SATURDAY", "SUNDAY"]


class FonteErrore(Exception):
    pass


def _http_get_predefinito():
    """GET che imita un browser; restituisce il JSON della risposta."""
    try:
        import primp

        client = primp.Client(impersonate="chrome_145", impersonate_os="windows",
                              follow_redirects=True, timeout=30)

        def get(url: str, params: dict) -> dict:
            risposta = client.get(url, params={k: str(v) for k, v in params.items()},
                                  headers={"Accept": "application/json"})
            return _interpreta_risposta(risposta.status_code, risposta.text)

        return get
    except ImportError:
        import requests

        sessione = requests.Session()
        sessione.headers.update({
            "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                           "(KHTML, like Gecko) Chrome/145.0 Safari/537.36"),
            "Accept": "application/json",
        })

        def get(url: str, params: dict) -> dict:
            risposta = sessione.get(url, params=params, timeout=30)
            return _interpreta_risposta(risposta.status_code, risposta.text)

        return get


def _interpreta_risposta(stato: int, testo: str) -> dict:
    import json

    try:
        dati = json.loads(testo)
    except ValueError:
        raise FonteErrore(f"risposta non valida (HTTP {stato})") from None
    if stato in (400, 404):
        # Tratta non servita o parametro rifiutato: nessuna tariffa, non un guasto.
        return {"fares": [], "_avviso": f"HTTP {stato} {dati.get('code', '')}".strip()}
    if stato >= 300:
        raise FonteErrore(f"HTTP {stato}")
    return dati


class Ryanair:
    nome = "ryanair"
    etichetta = "Ryanair"

    def __init__(self, http_get=None):
        self._get = http_get

    def compiti(self, r: Ricerca, oggi: date) -> list[Compito]:
        if max(r.andata_dal, oggi) > r.andata_al:
            return []
        compiti = []
        for o in r.partenze:
            if r.destinazioni is None:
                compiti.append(Compito(chiave=f"{o}|*", origine=o, destinazione=None))
                continue
            for d in r.destinazioni:
                if d != o:
                    compiti.append(Compito(chiave=f"{o}|{d}", origine=o, destinazione=d))
        return compiti

    def parametri(self, r: Ricerca, c: Compito, oggi: date) -> tuple[str, dict]:
        dal, al = max(r.andata_dal, oggi), r.andata_al
        p = {
            "departureAirportIataCode": c.origine,
            "outboundDepartureDateFrom": dal.isoformat(),
            "outboundDepartureDateTo": al.isoformat(),
            "outboundDepartureTimeFrom": "00:00",
            "outboundDepartureTimeTo": "23:59",
            "market": "it-it",
            "adultPaxCount": r.passeggeri,
            "currency": "EUR",
        }
        if c.destinazione:
            p["arrivalAirportIataCode"] = c.destinazione
        if r.giorni_partenza:
            p["outboundDepartureDaysOfWeek"] = ",".join(GIORNI_EN[g] for g in r.giorni_partenza)
        if not r.notti:
            return "oneWayFares", p
        a, b = r.notti
        p.update({
            "inboundDepartureDateFrom": (dal + timedelta(days=a)).isoformat(),
            "inboundDepartureDateTo": (al + timedelta(days=b)).isoformat(),
            "inboundDepartureTimeFrom": "00:00",
            "inboundDepartureTimeTo": "23:59",
            "durationFrom": a,
            "durationTo": b,
        })
        return "roundTripFares", p

    def esegui(self, r: Ricerca, c: Compito, oggi: date) -> list[Offerta]:
        if self._get is None:
            self._get = _http_get_predefinito()
        endpoint, params = self.parametri(r, c, oggi)
        dati = self._get(BASE + endpoint, params)
        return self.interpreta(dati, r)

    def interpreta(self, dati: dict, r: Ricerca) -> list[Offerta]:
        offerte = []
        for tariffa in dati.get("fares") or []:
            andata_v = tariffa.get("outbound") or {}
            ritorno_v = tariffa.get("inbound")
            arrivo = andata_v.get("arrivalAirport") or {}
            dest = arrivo.get("iataCode")
            origine = (andata_v.get("departureAirport") or {}).get("iataCode")
            if not dest or not origine:
                continue
            if r.destinazioni is not None and dest not in r.destinazioni:
                continue
            if dest in r.escludi:
                continue

            prezzo = ((tariffa.get("summary") or {}).get("price")
                      or andata_v.get("price") or {})
            if prezzo.get("value") is None or prezzo.get("currencyCode", "EUR") != "EUR":
                continue

            andata = (andata_v.get("departureDate") or "")[:16]
            ritorno = (ritorno_v.get("departureDate") or "")[:16] if ritorno_v else None
            if not andata or (r.notti and not ritorno):
                continue
            if r.tipo == "esatta":
                if andata[:10] != r.andata_dal.isoformat():
                    continue
                if r.notti and ritorno[:10] != (r.andata_dal
                                                + timedelta(days=r.notti[0])).isoformat():
                    continue

            voli = andata_v.get("flightNumber", "")
            if ritorno_v:
                voli = f"{voli} / {ritorno_v.get('flightNumber', '')}"
            citta = arrivo.get("city") or {}
            offerte.append(Offerta(
                origine=origine,
                destinazione=dest,
                destinazione_nome=arrivo.get("name") or dest,
                citta=citta.get("name") or arrivo.get("name") or dest,
                andata=andata,
                ritorno=ritorno,
                # Il fare finder mostra il prezzo a persona.
                prezzo=round(float(prezzo["value"]), 2),
                compagnia="Ryanair",
                voli=voli.strip(),
                scali=0,
                fonte=self.nome,
                link=link_ryanair(origine, dest, andata, ritorno, r.passeggeri),
                link_google=link_google(origine, dest, andata, ritorno, r.passeggeri,
                                        r.solo_diretti),
            ))
        return offerte
