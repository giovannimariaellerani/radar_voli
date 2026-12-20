"""Funzioni di servizio: aeroporti, date, prezzi e link."""

from __future__ import annotations

import hashlib
import html
import json
import re
import unicodedata
from datetime import date, datetime, timedelta
from urllib.parse import quote_plus
from zoneinfo import ZoneInfo

ROMA = ZoneInfo("Europe/Rome")

GIORNI_IT = ["lun", "mar", "mer", "gio", "ven", "sab", "dom"]
MESI_IT = ["gen", "feb", "mar", "apr", "mag", "giu", "lug", "ago", "set", "ott", "nov", "dic"]

# Codici città -> aeroporti. Scrivendo LON nel config si cercano tutti questi.
CITTA_AEROPORTI = {
    "LON": ["STN", "LTN", "LGW", "LHR"],
    "PAR": ["CDG", "ORY", "BVA"],
    "MIL": ["MXP", "LIN", "BGY"],
    "ROM": ["FCO", "CIA"],
    "BRU": ["BRU", "CRL"],
    "STO": ["ARN", "NYO"],
    "OSL": ["OSL", "TRF"],
    "BUH": ["OTP"],
    "NYC": ["JFK", "EWR"],
    "TYO": ["HND", "NRT"],
    "VEN": ["VCE", "TSF"],
}

NOMI_AEROPORTI = {
    "VCE": "Venezia", "TSF": "Treviso", "VRN": "Verona", "BLQ": "Bologna",
    "STN": "Londra Stansted", "LTN": "Londra Luton", "LGW": "Londra Gatwick",
    "LHR": "Londra Heathrow", "CDG": "Parigi CDG", "ORY": "Parigi Orly",
    "BVA": "Parigi Beauvais", "BCN": "Barcellona", "MAD": "Madrid",
    "LIS": "Lisbona", "OPO": "Porto", "AMS": "Amsterdam", "BER": "Berlino",
    "DUB": "Dublino", "EDI": "Edimburgo", "BUD": "Budapest", "PRG": "Praga",
    "VIE": "Vienna", "KRK": "Cracovia", "ATH": "Atene", "CPH": "Copenaghen",
    "JFK": "New York JFK", "EWR": "New York Newark", "MLA": "Malta",
}


def nome_aeroporto(codice: str) -> str:
    return NOMI_AEROPORTI.get(codice, codice)


def slug(testo: str, massimo: int = 40) -> str:
    testo = unicodedata.normalize("NFKD", testo).encode("ascii", "ignore").decode()
    testo = re.sub(r"[^a-zA-Z0-9]+", "-", testo).strip("-").lower()
    return (testo or "ricerca")[:massimo].strip("-")


def impronta(oggetto) -> str:
    dati = json.dumps(oggetto, sort_keys=True, default=str).encode()
    return hashlib.sha1(dati).hexdigest()[:6]


def esc(testo) -> str:
    """Escape per i messaggi Telegram in HTML."""
    return html.escape(str(testo), quote=True)


def fmt_prezzo(valore: float | None) -> str:
    if valore is None:
        return "–"
    if abs(valore - round(valore)) < 0.005:
        return f"{int(round(valore))} €"
    return f"{valore:.2f} €".replace(".", ",")


def parse_quando(testo: str | None) -> datetime | None:
    """Accetta 'YYYY-MM-DD' oppure 'YYYY-MM-DDTHH:MM'."""
    if not testo:
        return None
    if len(testo) == 10:
        return datetime.strptime(testo, "%Y-%m-%d")
    return datetime.strptime(testo[:16], "%Y-%m-%dT%H:%M")


def fmt_giorno(d: date | datetime) -> str:
    return f"{GIORNI_IT[d.weekday()]} {d.day} {MESI_IT[d.month - 1]}"


def fmt_quando(testo: str | None) -> str:
    """'2027-03-04T19:35' -> 'gio 4 mar 19:35'."""
    dt = parse_quando(testo)
    if dt is None:
        return ""
    base = fmt_giorno(dt)
    if len(testo) > 10:
        base += dt.strftime(" %H:%M")
    return base


def fmt_intervallo(dal: date, al: date) -> str:
    if dal == al:
        return f"{fmt_giorno(dal)} {dal.year}"
    if dal.year == al.year and dal.month == al.month:
        return f"{dal.day}–{al.day} {MESI_IT[al.month - 1]} {al.year}"
    if dal.year == al.year:
        return f"{dal.day} {MESI_IT[dal.month - 1]} – {al.day} {MESI_IT[al.month - 1]} {al.year}"
    return (f"{dal.day} {MESI_IT[dal.month - 1]} {dal.year} – "
            f"{al.day} {MESI_IT[al.month - 1]} {al.year}")


def notti_tra(andata: str, ritorno: str | None) -> int | None:
    if not ritorno:
        return None
    return (parse_quando(ritorno).date() - parse_quando(andata).date()).days


def date_tra(dal: date, al: date):
    giorno = dal
    while giorno <= al:
        yield giorno
        giorno += timedelta(days=1)


def link_ryanair(origine: str, destinazione: str, andata: str, ritorno: str | None,
                 adulti: int) -> str:
    d_out = andata[:10]
    d_in = ritorno[:10] if ritorno else ""
    return (
        "https://www.ryanair.com/it/it/trip/flights/select?"
        f"adults={adulti}&teens=0&children=0&infants=0&dateOut={d_out}&dateIn={d_in}"
        f"&isConnectedFlight=false&discount=0&isReturn={'true' if ritorno else 'false'}"
        f"&promoCode=&originIata={origine}&destinationIata={destinazione}"
    )


def link_google(origine: str, destinazione: str, andata: str, ritorno: str | None,
                adulti: int, solo_diretti: bool = False) -> str:
    """Link a una ricerca precisa su Google Voli (se la libreria è disponibile)."""
    try:
        from fast_flights import FlightQuery, Passengers, create_query

        voli = [FlightQuery(date=andata[:10], from_airport=origine, to_airport=destinazione)]
        if ritorno:
            voli.append(FlightQuery(date=ritorno[:10], from_airport=destinazione,
                                    to_airport=origine))
        query = create_query(
            flights=voli,
            trip="round-trip" if ritorno else "one-way",
            passengers=Passengers(adults=adulti),
            language="it",
            currency="EUR",
            max_stops=0 if solo_diretti else None,
        )
        return query.url()
    except Exception:
        testo = f"voli da {origine} a {destinazione} il {andata[:10]}"
        if ritorno:
            testo += f" ritorno {ritorno[:10]}"
        return "https://www.google.com/travel/flights?hl=it&curr=EUR&q=" + quote_plus(testo)
