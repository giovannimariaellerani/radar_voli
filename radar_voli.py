"""Radar Voli: controlla ogni ora i prezzi dei voli, salva lo storico e avvisa su Telegram.

Tutto il radar sta in questo file. Le ricerche si scrivono in config.yaml.
Si avvia con:  python -I radar_voli.py
"""

from __future__ import annotations

import copy
import csv
import hashlib
import html
import json
import os
import random
import re
import sys
import time
import unicodedata
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote_plus
from zoneinfo import ZoneInfo

import yaml


# ======================================================================
# Aeroporti, date, prezzi e link
# ======================================================================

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

# Paesi scrivibili in "destinazione" -> codice ISO usato da Ryanair.
PAESI = {
    "italia": "it", "spagna": "es", "portogallo": "pt", "francia": "fr",
    "regno unito": "gb", "inghilterra": "gb", "scozia": "gb", "irlanda": "ie",
    "germania": "de", "belgio": "be", "paesi bassi": "nl", "olanda": "nl",
    "lussemburgo": "lu", "svizzera": "ch", "austria": "at", "grecia": "gr",
    "cipro": "cy", "malta": "mt", "croazia": "hr", "slovenia": "si",
    "polonia": "pl", "ungheria": "hu", "repubblica ceca": "cz", "cechia": "cz",
    "slovacchia": "sk", "romania": "ro", "bulgaria": "bg", "albania": "al",
    "montenegro": "me", "serbia": "rs", "bosnia": "ba", "macedonia del nord": "mk",
    "danimarca": "dk", "svezia": "se", "norvegia": "no", "finlandia": "fi",
    "estonia": "ee", "lettonia": "lv", "lituania": "lt", "marocco": "ma",
    "tunisia": "tn", "egitto": "eg", "giordania": "jo", "israele": "il",
    "turchia": "tr",
}
NOMI_PAESI = {}
for _nome, _codice in PAESI.items():
    NOMI_PAESI.setdefault(_codice, _nome.title())


def codice_paese(testo) -> str | None:
    """'Spagna' -> 'es'; None se non è un paese conosciuto."""
    chiave = unicodedata.normalize("NFKD", str(testo)).encode("ascii", "ignore").decode()
    return PAESI.get(" ".join(chiave.lower().split()))


def lunedi(d: date) -> date:
    """Il lunedì della settimana di d."""
    return d - timedelta(days=d.weekday())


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


def id_ricerca(nome: str) -> str:
    """L'id dipende solo dal nome (maiuscole e spazi doppi non contano):
    cambiando date, mete o notti lo storico resta; cambiando nome riparte."""
    return f"{slug(nome)}-{impronta(' '.join(nome.lower().split()))}"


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


def link_wizzair(origine: str, destinazione: str, andata: str, ritorno: str | None,
                 adulti: int) -> str:
    return (f"https://www.wizzair.com/it-it/booking/select-flight/{origine}/{destinazione}/"
            f"{andata[:10]}/{ritorno[:10] if ritorno else 'null'}/{adulti}/0/0/null")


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


# ======================================================================
# Lettura e controllo di config.yaml
# ======================================================================

FONTI_NOTE = ("ryanair", "wizzair", "google")
PAROLE_OVUNQUE = {"", "ovunque", "*", "qualsiasi", "tutte"}


class ConfigError(Exception):
    """Errore nel file di configurazione, con spiegazione in italiano."""


@dataclass
class Impostazioni:
    ora_riepilogo: int = 8
    sotto_media_percento: float = 25.0
    controlli_minimi: int = 24
    giorni_media: int = 30
    fonti: tuple = FONTI_NOTE
    google_max_per_controllo: int = 15


@dataclass
class Ricerca:
    id: str
    nome: str
    partenze: list[str]
    destinazioni: list[str] | None          # None = ovunque
    destinazione_testo: str
    andata_dal: date
    andata_al: date
    notti: tuple[int, int] | None            # None = solo andata
    giorni_partenza: list[int] | None        # 0 = lunedì
    budget: float
    passeggeri: int = 1
    solo_diretti: bool = True
    escludi: set[str] = field(default_factory=set)
    attiva: bool = True
    paesi: list[str] = field(default_factory=list)   # codici ISO, es. ["es", "pt"]
    # Fasce orarie ("05:00", "15:00"): orario di partenza del volo di andata e di ritorno
    orari_andata: tuple[str, str] | None = None
    orari_ritorno: tuple[str, str] | None = None
    # Impronta di partenze, mete, date, notti...: se cambia, le offerte salvate
    # della ricerca si azzerano (lo storico invece resta, perché l'id dipende dal nome).
    firma: str = ""

    @property
    def tipo(self) -> str:
        if self.destinazioni is None:
            return "ovunque"
        if self.paesi:
            return "paesi"
        if self.andata_dal == self.andata_al and (
            self.notti is None or self.notti[0] == self.notti[1]
        ):
            return "esatta"
        return "flessibile"

    @property
    def per_meta(self) -> bool:
        """Ricerche con tante mete possibili: avvisi e confronti meta per meta."""
        return self.tipo in ("ovunque", "paesi")

    @property
    def andata_ritorno(self) -> bool:
        return self.notti is not None

    def descrizione(self) -> str:
        dest = "ovunque" if self.destinazioni is None else self.destinazione_testo
        parti = [f"{', '.join(self.partenze)} → {dest}"]
        if self.tipo == "esatta":
            parti.append(f"partenza {fmt_intervallo(self.andata_dal, self.andata_al)}")
            if self.notti:
                parti.append(f"{self.notti[0]} notti")
        else:
            parti.append(f"partenza {fmt_intervallo(self.andata_dal, self.andata_al)}")
            if self.notti:
                a, b = self.notti
                parti.append(f"{a} notti" if a == b else f"{a}–{b} notti")
        if not self.notti:
            parti.append("solo andata")
        if self.giorni_partenza:
            parti.append(", ".join(GIORNI_IT[g] for g in self.giorni_partenza))
        if self.orari_andata:
            parti.append(f"andata {fmt_fascia(self.orari_andata)}")
        if self.orari_ritorno:
            parti.append(f"ritorno {fmt_fascia(self.orari_ritorno)}")
        parti.append("1 persona" if self.passeggeri == 1 else f"{self.passeggeri} persone")
        if self.solo_diretti:
            parti.append("solo diretti")
        return " · ".join(parti)


def _data(valore, campo: str, nome: str, errori: list[str]) -> date | None:
    if valore is None:
        return None
    if isinstance(valore, datetime):
        return valore.date()
    if isinstance(valore, date):
        return valore
    testo = str(valore).strip()
    for formato in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(testo, formato).date()
        except ValueError:
            pass
    errori.append(f"«{nome}»: la data in «{campo}» ({testo}) non è valida. "
                  "Scrivila come 2027-03-15.")
    return None


def _codici(valore, campo: str, nome: str, errori: list[str],
            paesi: list[str] | None = None) -> list[str]:
    """Codici aeroporto (le città si espandono). Se `paesi` è una lista,
    accetta anche nomi di paesi e li aggiunge lì."""
    elementi = valore if isinstance(valore, list) else [valore]
    codici = []
    for el in elementi:
        if paesi is not None and codice_paese(el):
            paesi.append(codice_paese(el))
            continue
        codice = str(el).strip().upper()
        if not re.fullmatch(r"[A-Z]{3}", codice):
            esempio = "VCE, BCN, LON" + (" oppure un paese come Spagna" if paesi is not None else "")
            errori.append(f"«{nome}»: in «{campo}» «{el}» non è un codice di 3 lettere "
                          f"({esempio}).")
            continue
        codici.extend(CITTA_AEROPORTI.get(codice, [codice]))
    # senza doppioni, nell'ordine scritto
    return list(dict.fromkeys(codici))


def _giorni(valore, nome: str, errori: list[str]) -> list[int] | None:
    if not valore:
        return None
    elementi = valore if isinstance(valore, list) else [valore]
    giorni = []
    for el in elementi:
        chiave = str(el).strip().lower()[:3]
        if chiave not in GIORNI_IT:
            errori.append(f"«{nome}»: «{el}» in «giorni_partenza» non è un giorno valido "
                          "(usa lun, mar, mer, gio, ven, sab, dom).")
            continue
        giorni.append(GIORNI_IT.index(chiave))
    return sorted(set(giorni)) or None


def _fascia(valore, campo: str, nome: str, errori: list[str]) -> tuple[str, str] | None:
    """'5-15' (anche '5:30-15', '05:00-15:00' o [5, 15]) -> ('05:00', '15:00'); 24 = mezzanotte."""
    if valore is None or valore == "":
        return None
    parti = (valore if isinstance(valore, list)
             else re.split(r"\s*[-–]\s*", str(valore).strip()))
    orari = []
    for parte in parti if len(parti) == 2 else []:
        m = re.fullmatch(r"(\d{1,2})(?:[:.](\d{2}))?", str(parte).strip())
        if not m:
            break
        ore, minuti = int(m.group(1)), int(m.group(2) or 0)
        if ore == 24 and minuti == 0:
            orari.append("23:59")
        elif ore < 24 and minuti < 60:
            orari.append(f"{ore:02d}:{minuti:02d}")
        else:
            break
    if len(orari) != 2 or orari[0] >= orari[1]:
        errori.append(f"«{nome}»: «{campo}» deve essere una fascia di ore come 5-15 "
                      "(dalle 5 alle 15; 24 = mezzanotte).")
        return None
    return orari[0], orari[1]


def fmt_fascia(fascia: tuple[str, str]) -> str:
    """('05:00', '15:00') -> '5–15'; ('05:30', '23:59') -> '5:30–24'."""
    def ora(x: str) -> str:
        if x == "23:59":
            return "24"
        h, m = x.split(":")
        return str(int(h)) + ("" if m == "00" else f":{m}")
    return f"{ora(fascia[0])}–{ora(fascia[1])}"


def nella_fascia(quando: str | None, fascia: tuple[str, str] | None) -> bool:
    """Vero se non c'è fascia o non si conosce l'orario ('2027-03-04' senza ora)."""
    if not fascia or not quando or len(quando) < 16:
        return True
    return fascia[0] <= quando[11:16] <= fascia[1]


def orari_ok(r: "Ricerca", o: "Offerta") -> bool:
    return nella_fascia(o.andata, r.orari_andata) and nella_fascia(o.ritorno, r.orari_ritorno)


def _ricerca(grezza: dict, indice: int, errori: list[str]) -> Ricerca | None:
    if not isinstance(grezza, dict):
        errori.append(f"La ricerca n. {indice} non è scritta bene: ogni ricerca inizia "
                      "con «- nome:».")
        return None
    nome = str(grezza.get("nome") or f"Ricerca {indice}").strip()
    n_errori = len(errori)

    partenze = _codici(grezza.get("partenze") or [], "partenze", nome, errori)
    if not partenze:
        errori.append(f"«{nome}»: manca «partenze» (es. [VCE, TSF]).")

    dest_grezza = grezza.get("destinazione")
    paesi: list[str] = []
    if dest_grezza is None or (isinstance(dest_grezza, str)
                               and dest_grezza.strip().lower() in PAROLE_OVUNQUE):
        destinazioni, dest_testo = None, "ovunque"
    else:
        destinazioni = _codici(dest_grezza, "destinazione", nome, errori, paesi)
        paesi = list(dict.fromkeys(paesi))
        dest_testo = ", ".join(
            (str(x).strip().title() if codice_paese(x) else str(x).strip().upper())
            for x in (dest_grezza if isinstance(dest_grezza, list) else [dest_grezza]))

    andata = _data(grezza.get("andata"), "andata", nome, errori)
    ritorno = _data(grezza.get("ritorno"), "ritorno", nome, errori)
    dal = _data(grezza.get("andata_dal"), "andata_dal", nome, errori)
    al = _data(grezza.get("andata_al"), "andata_al", nome, errori)

    notti = None
    if andata:
        dal = al = andata
        if ritorno:
            if ritorno <= andata:
                errori.append(f"«{nome}»: il ritorno deve essere dopo l'andata.")
            else:
                n = (ritorno - andata).days
                notti = (n, n)
    elif grezza.get("andata") is not None:
        pass   # data di andata scritta male: l'errore è già spiegato sopra
    else:
        if grezza.get("andata_dal") is None or grezza.get("andata_al") is None:
            errori.append(f"«{nome}»: indica «andata» (data precisa) oppure "
                          "«andata_dal» e «andata_al» (finestra di date).")
        elif dal and al and al < dal:
            errori.append(f"«{nome}»: «andata_al» viene prima di «andata_dal».")
        notti_grezze = grezza.get("notti")
        if notti_grezze is not None:
            valori = notti_grezze if isinstance(notti_grezze, list) else [notti_grezze]
            try:
                valori = [int(v) for v in valori]
                a, b = min(valori), max(valori)
                if a < 1 or b > 60:
                    raise ValueError
                notti = (a, b)
            except (TypeError, ValueError):
                errori.append(f"«{nome}»: «notti» deve essere un numero o una coppia "
                              "come [2, 4].")
        elif ritorno:
            errori.append(f"«{nome}»: «ritorno» va usato insieme ad «andata». "
                          "Con una finestra di date usa «notti».")

    try:
        budget = float(grezza.get("budget"))
        if budget <= 0:
            raise ValueError
    except (TypeError, ValueError):
        errori.append(f"«{nome}»: manca «budget» o non è un numero (es. budget: 60).")
        budget = 0

    try:
        passeggeri = int(grezza.get("passeggeri", 1))
        if not 1 <= passeggeri <= 9:
            raise ValueError
    except (TypeError, ValueError):
        errori.append(f"«{nome}»: «passeggeri» deve essere un numero da 1 a 9.")
        passeggeri = 1

    giorni = _giorni(grezza.get("giorni_partenza"), nome, errori)
    escludi = set(_codici(grezza.get("escludi") or [], "escludi", nome, errori)) \
        if grezza.get("escludi") else set()
    orari_andata = _fascia(grezza.get("orari_andata"), "orari_andata", nome, errori)
    orari_ritorno = _fascia(grezza.get("orari_ritorno"), "orari_ritorno", nome, errori)
    if orari_ritorno and not notti and len(errori) == n_errori:
        errori.append(f"«{nome}»: «orari_ritorno» serve solo se c'è il ritorno.")

    if len(errori) > n_errori:
        return None

    parametri = [partenze, destinazioni, dal, al, notti, giorni, passeggeri,
                 bool(grezza.get("solo_diretti", True))]
    if paesi:
        parametri.append(paesi)
    if orari_andata or orari_ritorno:   # solo se ci sono: le altre ricerche tengono la firma
        parametri.append(["orari", orari_andata, orari_ritorno])
    return Ricerca(
        id=id_ricerca(nome),
        firma=impronta(parametri),
        nome=nome,
        partenze=partenze,
        destinazioni=destinazioni,
        destinazione_testo=dest_testo,
        andata_dal=dal,
        andata_al=al,
        notti=notti,
        giorni_partenza=giorni,
        budget=budget,
        passeggeri=passeggeri,
        solo_diretti=bool(grezza.get("solo_diretti", True)),
        escludi=escludi,
        attiva=bool(grezza.get("attiva", True)),
        paesi=paesi,
        orari_andata=orari_andata,
        orari_ritorno=orari_ritorno,
    )


def _impostazioni(grezze, problemi: list[str]) -> Impostazioni:
    """Legge «impostazioni:». Un valore sbagliato non ferma il radar:
    si usa quello predefinito e lo si segnala in `problemi`."""
    imp = Impostazioni()
    if grezze is None:
        return imp
    if not isinstance(grezze, dict):
        problemi.append("«impostazioni:» non è scritta bene: uso i valori predefiniti.")
        return imp
    predefinite = Impostazioni()
    limiti = {"ora_riepilogo": (0, 23), "sotto_media_percento": (1, 90),
              "controlli_minimi": (1, 10000), "giorni_media": (1, 365),
              "google_max_per_controllo": (0, 60)}
    for campo, tipo in (("ora_riepilogo", int), ("sotto_media_percento", float),
                        ("controlli_minimi", int), ("giorni_media", int),
                        ("google_max_per_controllo", int)):
        if campo not in grezze:
            continue
        basso, alto = limiti[campo]
        try:
            valore = tipo(grezze[campo])
            if not basso <= valore <= alto:
                raise ValueError
            setattr(imp, campo, valore)
        except (TypeError, ValueError):
            problemi.append(f"Impostazioni: «{campo}» deve essere un numero da {basso} a {alto}: "
                            f"uso {getattr(predefinite, campo)}.")
    if "fonti" in grezze:
        elenco = grezze["fonti"] if isinstance(grezze["fonti"], list) else [grezze["fonti"]]
        fonti = [str(f).strip().lower() for f in elenco if f is not None]
        sconosciute = [f for f in fonti if f not in FONTI_NOTE]
        valide = tuple(dict.fromkeys(f for f in fonti if f in FONTI_NOTE))
        if sconosciute:
            problemi.append(f"Impostazioni: le fonti {', '.join(sconosciute)} non esistono "
                            f"(quelle disponibili sono {', '.join(FONTI_NOTE)}): le ignoro.")
        if not valide:
            problemi.append("Impostazioni: nessuna fonte valida in «fonti»: uso "
                            f"{', '.join(FONTI_NOTE)}.")
            valide = FONTI_NOTE
        imp.fonti = valide
    return imp


class _LettoreConfig(yaml.SafeLoader):
    """Come SafeLoader, ma le date restano testo: una data impossibile
    (es. 2027-02-30) diventa un errore spiegato invece di un crash."""


_LettoreConfig.add_constructor("tag:yaml.org,2002:timestamp",
                               lambda lettore, nodo: lettore.construct_scalar(nodo))


def carica_config(percorso: str | Path = "config.yaml",
                  problemi: list[str] | None = None) -> tuple[Impostazioni, list[Ricerca]]:
    """Legge config.yaml.

    Con `problemi` (una lista) il radar è tollerante: una ricerca scritta male
    viene saltata, un'impostazione sbagliata torna al valore predefinito, e le
    spiegazioni finiscono nella lista. Si ferma (ConfigError) solo se il file non
    si legge o non resta nessuna ricerca valida. Senza `problemi`, ogni errore
    è un ConfigError.
    """
    percorso = Path(percorso)
    if not percorso.exists():
        raise ConfigError(f"Non trovo il file {percorso.name}.")
    try:
        dati = yaml.load(percorso.read_text(encoding="utf-8"), Loader=_LettoreConfig) or {}
    except yaml.YAMLError as e:
        riga = getattr(getattr(e, "problem_mark", None), "line", None)
        dove = f" (vicino alla riga {riga + 1})" if riga is not None else ""
        raise ConfigError(f"config.yaml non si legge{dove}: controlla rientri e due punti. "
                          f"Dettaglio: {getattr(e, 'problem', e)}") from None
    if not isinstance(dati, dict):
        raise ConfigError("config.yaml deve avere le sezioni «impostazioni:» e «ricerche:» "
                          "scritte all'inizio della riga, senza spazi davanti.")

    trovati: list[str] = []
    imp = _impostazioni(dati.get("impostazioni"), trovati)

    grezze = dati.get("ricerche")
    if not grezze:
        raise ConfigError("\n".join(f"• {e}" for e in
                                    [*trovati, "Non c'è nessuna ricerca sotto «ricerche:»."]))
    if not isinstance(grezze, list):
        raise ConfigError("Sotto «ricerche:» ogni ricerca deve iniziare con «- nome:».")

    ricerche: list[Ricerca] = []
    for i, grezza in enumerate(grezze, start=1):
        errori_ricerca: list[str] = []
        r = _ricerca(grezza, i, errori_ricerca)
        if r and any(r.id == altra.id for altra in ricerche):
            errori_ricerca.append(f"«{r.nome}»: c'è già un'altra ricerca con questo nome. "
                                  "Dai a ognuna un nome diverso.")
            r = None
        if r:
            ricerche.append(r)
        else:
            trovati.extend(errori_ricerca)

    if not ricerche or (trovati and problemi is None):
        raise ConfigError("\n".join(f"• {e}" for e in trovati))
    if problemi is not None:
        problemi.extend(trovati)
    return imp, ricerche


# ======================================================================
# Struttura dati di un'offerta
# ======================================================================

@dataclass
class Offerta:
    origine: str
    destinazione: str
    destinazione_nome: str
    citta: str                 # per raggruppare le mete (es. "Londra")
    andata: str                # "YYYY-MM-DDTHH:MM" o "YYYY-MM-DD"
    ritorno: str | None
    prezzo: float              # a persona, andata e ritorno se A/R
    compagnia: str
    voli: str
    scali: int | None
    fonte: str
    link: str
    link_google: str
    valuta: str = "EUR"
    paese: str = ""                     # codice ISO della meta, se noto
    media_tratta: float | None = None   # media della stessa tratta per partenze vicine
    sconto: float | None = None         # % sotto (+) o sopra (−) la media della tratta
    giudizio: str | None = None         # "Ottimo prezzo", "Affare eccezionale"…
    nuova: bool = False                 # vista per la prima volta nelle ultime 24 ore

    @property
    def chiave(self) -> str:
        return f"{self.origine}|{self.destinazione}|{self.andata[:10]}|{(self.ritorno or '')[:10]}"

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, dati: dict) -> "Offerta":
        campi = cls.__dataclass_fields__
        return cls(**{k: v for k, v in dati.items() if k in campi})


@dataclass
class Compito:
    """Una singola richiesta a una fonte."""

    chiave: str
    origine: str
    destinazione: str | None   # None = ovunque (o un paese)
    andata: str | None = None  # solo per Google
    ritorno: str | None = None
    paese: str | None = None   # solo per Ryanair: tutto un paese
    dal: str | None = None     # Ryanair e Wizz Air: finestra di partenza
    al: str | None = None


# ======================================================================
# Archivio su file: storico, offerte recenti, stato
# ======================================================================

CAMPI_STORICO = ["ts", "ricerca", "prezzo", "origine", "destinazione",
                 "andata", "ritorno", "compagnia", "fonte"]

# Per quanto tempo un prezzo letto resta valido se la fonte non risponde.
FRESCHEZZA = {"ryanair": timedelta(hours=6), "wizzair": timedelta(hours=12),
              "google": timedelta(hours=48)}
CURSORI = ("cursori_google", "cursori_wizzair")   # rotazione delle richieste, per ricerca

# Media della tratta: partenze entro ±45 giorni, almeno 3 prezzi.
CAMPI_TRATTE = ["giorno", "origine", "destinazione", "tipo", "settimana", "prezzo"]
MEDIA_GIORNI_ATTORNO = 45
MEDIA_MINIMO_PREZZI = 3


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
        self.p_tratte = self.cartella / "tratte.csv"
        self.stato: dict = _leggi_json(self.p_stato)
        self.cache: dict = _leggi_json(self.p_cache)
        self._storico: dict[str, list[tuple[datetime, float]]] | None = None
        self._nuove: list[dict] = []
        self._tratte: dict[tuple, float] | None = None
        self._indice: dict[tuple, list] | None = None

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
        primi = {}
        for chiave in [k for k, v in voci.items()
                       if v["fonte"] == fonte and v["compito"] == compito]:
            primi[chiave] = voci[chiave].get("primo", voci[chiave]["ts"])
            del voci[chiave]
        for o in offerte:
            chiave = f"{fonte}|{o.chiave}"
            voci[chiave] = {"ts": iso(ora), "primo": primi.get(chiave, iso(ora)),
                            "fonte": fonte, "compito": compito, "offerta": o.to_dict()}

    def offerte(self, r: Ricerca, ora: datetime) -> list[Offerta]:
        oggi = ora.astimezone(ROMA).date().isoformat()
        migliori: dict[str, Offerta] = {}
        for voce in self.cache.get(r.id, {}).values():
            if ora - da_iso(voce["ts"]) > FRESCHEZZA.get(voce["fonte"], timedelta(hours=6)):
                continue
            o = Offerta.from_dict(voce["offerta"])
            if o.andata[:10] < oggi or o.destinazione in r.escludi or not orari_ok(r, o):
                continue
            o.nuova = ora - da_iso(voce.get("primo", voce["ts"])) <= timedelta(hours=24)
            attuale = migliori.get(o.chiave)
            if attuale is None or o.prezzo < attuale.prezzo:
                migliori[o.chiave] = o
        elenco = sorted(migliori.values(), key=lambda o: (o.prezzo, o.andata))
        if r.per_meta:
            viste, unica = set(), []
            for o in elenco:
                if o.destinazione not in viste:
                    viste.add(o.destinazione)
                    unica.append(o)
            elenco = unica
        return elenco

    # ---------- prezzi per tratta (anche fuori budget) ----------
    def _carica_tratte(self) -> None:
        self._tratte = {}
        if not self.p_tratte.exists():
            return
        with self.p_tratte.open(encoding="utf-8", newline="") as f:
            for riga in csv.DictReader(f):
                try:
                    chiave = (riga["giorno"], riga["origine"], riga["destinazione"],
                              riga["tipo"], riga["settimana"])
                    self._tratte[chiave] = float(riga["prezzo"])
                except (KeyError, ValueError):
                    continue

    def registra_tratta(self, o: Offerta, ora: datetime) -> None:
        """Tiene il prezzo più basso visto oggi per tratta e settimana di partenza."""
        if self._tratte is None:
            self._carica_tratte()
        partenza = datetime.strptime(o.andata[:10], "%Y-%m-%d").date()
        chiave = (ora.astimezone(ROMA).date().isoformat(), o.origine, o.destinazione,
                  "ar" if o.ritorno else "sa", lunedi(partenza).isoformat())
        attuale = self._tratte.get(chiave)
        if attuale is None or o.prezzo < attuale:
            self._tratte[chiave] = o.prezzo
            self._indice = None

    def media_tratta(self, o: Offerta, ora: datetime, giorni: int) -> tuple[float | None, int]:
        """Media dei prezzi della stessa tratta per partenze entro ±45 giorni,
        osservati negli ultimi `giorni` giorni."""
        if self._tratte is None:
            self._carica_tratte()
        partenza = datetime.strptime(o.andata[:10], "%Y-%m-%d").date()
        da_sett = lunedi(partenza - timedelta(days=MEDIA_GIORNI_ATTORNO)).isoformat()
        a_sett = lunedi(partenza + timedelta(days=MEDIA_GIORNI_ATTORNO)).isoformat()
        dal_giorno = (ora.astimezone(ROMA).date() - timedelta(days=giorni)).isoformat()
        if self._indice is None:
            self._indice = {}
            for (g, orig, dest, t, sett), p in self._tratte.items():
                self._indice.setdefault((orig, dest, t), []).append((g, sett, p))
        tipo = "ar" if o.ritorno else "sa"
        prezzi = [p for g, sett, p in self._indice.get((o.origine, o.destinazione, tipo), [])
                  if da_sett <= sett <= a_sett and g >= dal_giorno]
        if len(prezzi) < MEDIA_MINIMO_PREZZI:
            return None, len(prezzi)
        return sum(prezzi) / len(prezzi), len(prezzi)

    def pulisci_tratte(self, ora: datetime, giorni: int) -> None:
        if self._tratte is None:
            self._carica_tratte()
        limite = (ora.astimezone(ROMA).date() - timedelta(days=giorni)).isoformat()
        for chiave in [k for k in self._tratte if k[0] < limite]:
            del self._tratte[chiave]
        self._indice = None

    # ---------- copertura di Google ----------
    def segna_visto(self, rid: str, compito: str, ora: datetime) -> None:
        self.stato.setdefault("google_visti", {}).setdefault(rid, {})[compito] = iso(ora)

    def copertura(self, rid: str, chiavi: list[str], ora: datetime) -> tuple[int, int]:
        visti = self.stato.get("google_visti", {}).get(rid, {})
        limite = ora - FRESCHEZZA["google"]
        fatti = sum(1 for k in chiavi if k in visti and da_iso(visti[k]) >= limite)
        return fatti, len(chiavi)

    # ---------- ricerche modificate nel config ----------
    def allinea_firme(self, ricerche: list) -> list:
        """Se date, mete, partenze o notti di una ricerca sono cambiate, toglie le
        offerte salvate con i vecchi parametri. Storico e avvisi restano.
        Restituisce le ricerche modificate."""
        firme = self.stato.setdefault("firme", {})
        cambiate = []
        for r in ricerche:
            vecchia = firme.get(r.id)
            if vecchia is not None and vecchia != r.firma:
                self.cache.pop(r.id, None)
                self.stato.get("google_visti", {}).pop(r.id, None)
                for sezione in CURSORI:
                    self.stato.get(sezione, {}).pop(r.id, None)
                cambiate.append(r)
            firme[r.id] = r.firma
        return cambiate

    # ---------- pulizia e salvataggio ----------
    def pulisci(self, ids_validi: set[str], ora: datetime) -> None:
        for rid in list(self.cache):
            if rid not in ids_validi:
                del self.cache[rid]
                continue
            for k in [k for k, v in self.cache[rid].items()
                      if ora - da_iso(v["ts"]) > timedelta(days=3)]:
                del self.cache[rid][k]
        for sezione in ("google_visti", *CURSORI, "avvisi", "firme"):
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
        if self._tratte is not None:
            tmp = self.p_tratte.with_suffix(".csv.tmp")
            with tmp.open("w", encoding="utf-8", newline="") as f:
                scrittore = csv.writer(f)
                scrittore.writerow(CAMPI_TRATTE)
                for chiave in sorted(self._tratte):
                    scrittore.writerow([*chiave, f"{self._tratte[chiave]:.2f}"])
            os.replace(tmp, self.p_tratte)
        _scrivi_json(self.p_stato, self.stato)
        _scrivi_json(self.p_cache, self.cache, compatto=True)
        if dashboard is not None:
            _scrivi_json(self.p_dashboard, dashboard)


# ======================================================================
# Fonte Ryanair
# ======================================================================

BASE = "https://services-api.ryanair.com/farfnd/v4/"
TUTTO_IL_GIORNO = ("00:00", "23:59")
FINESTRA_GIORNI = 14   # il periodo si divide in blocchi: più date e più prezzi per la media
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

    def finestre(self, r: Ricerca, oggi: date) -> list[tuple[date, date]]:
        dal, fine = max(r.andata_dal, oggi), r.andata_al
        blocchi = []
        while dal <= fine:
            al = min(dal + timedelta(days=FINESTRA_GIORNI - 1), fine)
            blocchi.append((dal, al))
            dal = al + timedelta(days=1)
        return blocchi

    def compiti(self, r: Ricerca, oggi: date) -> list[Compito]:
        compiti = []
        for dal, al in self.finestre(r, oggi):
            d1, d2 = dal.isoformat(), al.isoformat()
            for o in r.partenze:
                if r.destinazioni is None:
                    compiti.append(Compito(chiave=f"{o}|*|{d1}", origine=o, destinazione=None,
                                           dal=d1, al=d2))
                    continue
                for d in r.destinazioni:
                    if d != o:
                        compiti.append(Compito(chiave=f"{o}|{d}|{d1}", origine=o, destinazione=d,
                                               dal=d1, al=d2))
                for paese in r.paesi:
                    compiti.append(Compito(chiave=f"{o}|paese:{paese}|{d1}", origine=o,
                                           destinazione=None, paese=paese, dal=d1, al=d2))
        return compiti

    def parametri(self, r: Ricerca, c: Compito, oggi: date) -> tuple[str, dict]:
        # Ryanair filtra da sé gli orari di partenza (verificato dal vivo il 30/12/2026)
        dal = date.fromisoformat(c.dal) if c.dal else max(r.andata_dal, oggi)
        al = date.fromisoformat(c.al) if c.al else r.andata_al
        p = {
            "departureAirportIataCode": c.origine,
            "outboundDepartureDateFrom": dal.isoformat(),
            "outboundDepartureDateTo": al.isoformat(),
            "outboundDepartureTimeFrom": (r.orari_andata or TUTTO_IL_GIORNO)[0],
            "outboundDepartureTimeTo": (r.orari_andata or TUTTO_IL_GIORNO)[1],
            "market": "it-it",
            "language": "it",
            "adultPaxCount": r.passeggeri,
            "currency": "EUR",
        }
        if c.destinazione:
            p["arrivalAirportIataCode"] = c.destinazione
        elif c.paese:
            p["arrivalCountryCode"] = c.paese
        if r.giorni_partenza:
            p["outboundDepartureDaysOfWeek"] = ",".join(GIORNI_EN[g] for g in r.giorni_partenza)
        if not r.notti:
            return "oneWayFares", p
        a, b = r.notti
        p.update({
            "inboundDepartureDateFrom": (dal + timedelta(days=a)).isoformat(),
            "inboundDepartureDateTo": (al + timedelta(days=b)).isoformat(),
            "inboundDepartureTimeFrom": (r.orari_ritorno or TUTTO_IL_GIORNO)[0],
            "inboundDepartureTimeTo": (r.orari_ritorno or TUTTO_IL_GIORNO)[1],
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
            citta = arrivo.get("city") or {}
            paese = (citta.get("countryCode") or "").lower()
            if r.destinazioni is not None and dest not in r.destinazioni \
                    and paese not in r.paesi:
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
            offerte.append(Offerta(
                origine=origine,
                destinazione=dest,
                destinazione_nome=arrivo.get("name") or dest,
                citta=citta.get("name") or arrivo.get("name") or dest,
                andata=andata,
                ritorno=ritorno,
                # Il fare finder dà il totale per tutti i passeggeri (verificato il
                # 20/12/2026: 46,28 € con 1 adulto, 92,56 € con 2): lo riporto a persona.
                prezzo=round(float(prezzo["value"]) / r.passeggeri, 2),
                compagnia="Ryanair",
                voli=voli.strip(),
                scali=0,
                fonte=self.nome,
                link=link_ryanair(origine, dest, andata, ritorno, r.passeggeri),
                link_google=link_google(origine, dest, andata, ritorno, r.passeggeri,
                                        r.solo_diretti),
                paese=paese,
            ))
        return offerte


# ======================================================================
# Fonte Google Voli
# ======================================================================

def _cerca_predefinito(c: Compito, r: Ricerca) -> list:
    from fast_flights import FlightQuery, FlightsNotFound, Passengers, create_query, get_flights

    voli = [FlightQuery(date=c.andata, from_airport=c.origine, to_airport=c.destinazione)]
    if c.ritorno:
        voli.append(FlightQuery(date=c.ritorno, from_airport=c.destinazione,
                                to_airport=c.origine))
    query = create_query(
        flights=voli,
        trip="round-trip" if c.ritorno else "one-way",
        passengers=Passengers(adults=r.passeggeri),
        language="it",
        currency="EUR",
        max_stops=0 if r.solo_diretti else None,
    )
    try:
        return list(get_flights(query))
    except FlightsNotFound:
        return []


class GoogleVoli:
    nome = "google"
    etichetta = "Google Voli"

    def __init__(self, cerca=None):
        self._cerca = cerca or _cerca_predefinito

    def compiti(self, r: Ricerca, oggi: date) -> list[Compito]:
        if r.destinazioni is None:
            return []  # la ricerca "ovunque" la fanno Ryanair e Wizz Air
        compiti = []
        notti = range(r.notti[0], r.notti[1] + 1) if r.notti else [None]
        for giorno in date_tra(max(r.andata_dal, oggi), r.andata_al):
            if r.giorni_partenza and giorno.weekday() not in r.giorni_partenza:
                continue
            for n in notti:
                ritorno = (giorno + timedelta(days=n)).isoformat() if n is not None else None
                for o in r.partenze:
                    for d in r.destinazioni:
                        if o == d:
                            continue
                        compiti.append(Compito(
                            chiave=f"{o}|{d}|{giorno.isoformat()}|{ritorno or ''}",
                            origine=o, destinazione=d,
                            andata=giorno.isoformat(), ritorno=ritorno,
                        ))
        return compiti

    def esegui(self, r: Ricerca, c: Compito, oggi: date) -> list[Offerta]:
        migliore = None
        for volo in self._cerca(c, r):
            prezzo = getattr(volo, "price", None)
            tratte = getattr(volo, "flights", None) or []
            if not prezzo or prezzo <= 0 or not tratte:
                continue
            # tratte dell'andata fino all'arrivo a destinazione
            scali = len(tratte) - 1
            for i, tratta in enumerate(tratte):
                if tratta.to_airport.code == c.destinazione:
                    scali = i
                    break
            if r.solo_diretti and scali > 0:
                continue
            if migliore is None or prezzo < migliore[0]:
                migliore = (prezzo, volo, scali)
        if migliore is None:
            return []

        prezzo, volo, scali = migliore
        partenza = volo.flights[0].departure
        y, m, d = partenza.date
        hh, mm = partenza.time
        # La data resta quella chiesta; l'orario si aggiunge solo se il volo parte quel giorno.
        andata = c.andata
        if f"{y:04d}-{m:02d}-{d:02d}" == c.andata:
            andata = f"{c.andata}T{hh:02d}:{mm:02d}"
        arrivo_nome = volo.flights[scali].to_airport.name or nome_aeroporto(c.destinazione)
        link = link_google(c.origine, c.destinazione, c.andata, c.ritorno,
                           r.passeggeri, r.solo_diretti)
        return [Offerta(
            origine=c.origine,
            destinazione=c.destinazione,
            destinazione_nome=arrivo_nome,
            citta=nome_aeroporto(c.destinazione),
            andata=andata,
            ritorno=c.ritorno,
            # Google Voli mostra il totale per tutti i passeggeri.
            prezzo=round(prezzo / r.passeggeri, 2),
            compagnia=" + ".join(volo.airlines) if volo.airlines else "",
            voli="",
            scali=scali,
            fonte=self.nome,
            link=link,
            link_google=link,
        )]


# ======================================================================
# Fonte Wizz Air
# ======================================================================
#
# Le stesse API pubbliche che usa il sito wizzair.com, senza iscrizione
# (verificate dal vivo il 20/12/2026 da un server di data center):
#  - la versione delle API si legge dalla pagina iniziale (be.wizzair.com/29.33.0);
#  - asset/map: tutte le rotte, con nome e paese di ogni aeroporto;
#  - search/timetable: per ogni giorno il prezzo più basso, a persona, in euro
#    (anche per i ritorni dai paesi senza euro), separato per andata e ritorno.
# La ricerca completa (search/search) è protetta da un anti-robot e non si usa.

WIZZ_SITO = "https://www.wizzair.com/it-it"
WIZZ_VERSIONE = "29.33.0"   # usata solo se la pagina iniziale non dice quella attuale
WIZZ_FINESTRA = 42          # giorni al massimo per andata e per ritorno in una richiesta
WIZZ_MAX_PER_GIRO = 40      # richieste a Wizz Air per giro orario (le altre a rotazione)
WIZZ_INTESTAZIONI = {"Accept": "application/json, text/plain, */*",
                     "Origin": "https://www.wizzair.com", "Referer": "https://www.wizzair.com/it-it"}


def _http_wizz_predefinito():
    """Restituisce chiedi(metodo, url, corpo) -> (stato HTTP, testo), imitando un browser."""
    try:
        import primp

        client = primp.Client(impersonate="chrome_145", impersonate_os="windows",
                              follow_redirects=True, timeout=40)

        def chiedi(metodo: str, url: str, corpo: dict | None = None) -> tuple[int, str]:
            if metodo == "POST":
                risposta = client.post(url, json=corpo, headers={
                    **WIZZ_INTESTAZIONI, "Content-Type": "application/json"})
            else:
                risposta = client.get(url, headers=WIZZ_INTESTAZIONI)
            return risposta.status_code, risposta.text

        return chiedi
    except ImportError:
        import requests

        sessione = requests.Session()
        sessione.headers.update({
            "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                           "(KHTML, like Gecko) Chrome/145.0 Safari/537.36"),
            **WIZZ_INTESTAZIONI,
        })

        def chiedi(metodo: str, url: str, corpo: dict | None = None) -> tuple[int, str]:
            risposta = sessione.request(metodo, url, json=corpo, timeout=40)
            return risposta.status_code, risposta.text

        return chiedi


class WizzAir:
    nome = "wizzair"
    etichetta = "Wizz Air"

    def __init__(self, chiedi=None):
        self._chiedi = chiedi
        self._base: str | None = None
        self._aeroporti: dict | None = None   # codice -> {"nome", "paese"}
        self._rotte: dict | None = None       # partenza -> mete con volo diretto

    # ---------- versione delle API e rotte (una volta per giro) ----------
    def _http(self, metodo: str, url: str, corpo: dict | None = None) -> tuple[int, str]:
        if self._chiedi is None:
            self._chiedi = _http_wizz_predefinito()
        return self._chiedi(metodo, url, corpo)

    def base(self) -> str:
        if self._base is None:
            versione = WIZZ_VERSIONE
            try:
                stato, testo = self._http("GET", WIZZ_SITO)
                trovata = re.search(r"be\.wizzair\.com/(\d+\.\d+\.\d+)", testo or "")
                if stato == 200 and trovata:
                    versione = trovata.group(1)
            except Exception:
                pass   # si prova con la versione nota
            self._base = f"https://be.wizzair.com/{versione}/Api"
        return self._base

    def carica_rotte(self) -> None:
        if self._rotte is not None:
            return
        stato, testo = self._http("GET", self.base() + "/asset/map?languageCode=it-it")
        if stato != 200:
            raise FonteErrore(f"mappa delle rotte: HTTP {stato}")
        try:
            citta = json.loads(testo).get("cities") or []
        except (ValueError, AttributeError):
            raise FonteErrore("mappa delle rotte non valida") from None
        finti = {c.get("iata") for c in citta if c.get("isFakeStation")}
        self._aeroporti = {c["iata"]: {"nome": c.get("shortName") or c["iata"],
                                       "paese": (c.get("countryCode") or "").lower()}
                           for c in citta if c.get("iata")}
        self._rotte = {
            c["iata"]: sorted({x["iata"] for x in c.get("connections") or []
                               if x.get("iata") and x["iata"] not in finti
                               and x.get("isDirectFlight", True) and not x.get("isConnected")})
            for c in citta if c.get("iata")}

    def mete(self, r: Ricerca, origine: str) -> list[str]:
        """Le mete della ricerca che Wizz Air vola da `origine`."""
        self.carica_rotte()
        servite = self._rotte.get(origine, [])
        if r.destinazioni is None:
            scelte = list(servite)
        else:
            scelte = [d for d in servite if d in r.destinazioni
                      or self._aeroporti.get(d, {}).get("paese") in r.paesi]
        return [d for d in scelte if d != origine and d not in r.escludi]

    # ---------- richieste ----------
    def finestre(self, r: Ricerca, oggi: date) -> list[tuple[date, date]]:
        """Blocchi di date di partenza: andata e ritorno devono stare in 42 giorni."""
        larghezza = WIZZ_FINESTRA - ((r.notti[1] - r.notti[0]) if r.notti else 0)
        larghezza = max(1, larghezza)
        dal, fine = max(r.andata_dal, oggi), r.andata_al
        blocchi = []
        while dal <= fine:
            al = min(dal + timedelta(days=larghezza - 1), fine)
            blocchi.append((dal, al))
            dal = al + timedelta(days=1)
        return blocchi

    def compiti(self, r: Ricerca, oggi: date) -> list[Compito]:
        compiti = []
        for dal, al in self.finestre(r, oggi):
            d1, d2 = dal.isoformat(), al.isoformat()
            for o in r.partenze:
                for d in self.mete(r, o):
                    compiti.append(Compito(chiave=f"{o}|{d}|{d1}", origine=o, destinazione=d,
                                           dal=d1, al=d2))
        return compiti

    def esegui(self, r: Ricerca, c: Compito, oggi: date) -> list[Offerta]:
        dal, al = date.fromisoformat(c.dal), date.fromisoformat(c.al)
        voli = [{"departureStation": c.origine, "arrivalStation": c.destinazione,
                 "from": dal.isoformat(), "to": al.isoformat()}]
        if r.notti:
            a, b = r.notti
            voli.append({"departureStation": c.destinazione, "arrivalStation": c.origine,
                         "from": (dal + timedelta(days=a)).isoformat(),
                         "to": (al + timedelta(days=b)).isoformat()})
        corpo = {"flightList": voli, "priceType": "regular", "adultCount": r.passeggeri,
                 "childCount": 0, "infantCount": 0}
        stato, testo = self._http("POST", self.base() + "/search/timetable", corpo)
        if stato in (400, 404):
            return []   # tratta non servita in quelle date: nessun prezzo, non un guasto
        if stato >= 300:
            raise FonteErrore(f"HTTP {stato}")
        try:
            dati = json.loads(testo)
        except ValueError:
            raise FonteErrore(f"risposta non valida (HTTP {stato})") from None
        return self.interpreta(dati, r, c, oggi)

    @staticmethod
    def _giorni(elenco, fascia: tuple[str, str] | None = None) -> dict[str, tuple[float, str]]:
        """giorno -> (prezzo, quando). 'quando' ha l'orario se quel giorno c'è un solo volo.

        Il prezzo è il più basso del giorno e non si sa di quale volo sia: con una fascia
        oraria si tengono solo i giorni in cui tutti i voli partono dentro la fascia."""
        giorni = {}
        for v in elenco or []:
            prezzo = v.get("price") or {}
            giorno = (v.get("departureDate") or "")[:10]
            # "checkPrice" e "noData": nessun prezzo pubblicato per quel giorno
            if (v.get("priceType") != "price" or not prezzo.get("amount")
                    or prezzo.get("currencyCode") != "EUR" or len(giorno) != 10):
                continue
            orari = sorted(v.get("departureDates") or [])
            if fascia and not (orari and all(nella_fascia(x[:16], fascia) for x in orari)):
                continue
            quando = orari[0][:16] if len(orari) == 1 else giorno
            giorni[giorno] = (float(prezzo["amount"]), quando)
        return giorni

    def interpreta(self, dati: dict, r: Ricerca, c: Compito, oggi: date) -> list[Offerta]:
        """Unisce andate e ritorni secondo le notti della ricerca e tiene, per ogni
        settimana di partenza, la combinazione più economica (come fa Ryanair)."""
        andate = self._giorni(dati.get("outboundFlights"), r.orari_andata)
        ritorni = self._giorni(dati.get("returnFlights"), r.orari_ritorno)
        migliori: dict[date, tuple[float, str, str | None]] = {}
        for giorno, (p_andata, q_andata) in andate.items():
            d = date.fromisoformat(giorno)
            if d < max(r.andata_dal, oggi) or d > r.andata_al:
                continue
            if r.giorni_partenza and d.weekday() not in r.giorni_partenza:
                continue
            candidati = []
            if r.notti:
                for n in range(r.notti[0], r.notti[1] + 1):
                    rit = ritorni.get((d + timedelta(days=n)).isoformat())
                    if rit:
                        candidati.append((round(p_andata + rit[0], 2), q_andata, rit[1]))
            else:
                candidati.append((round(p_andata, 2), q_andata, None))
            for cand in candidati:
                settimana = lunedi(d)
                if settimana not in migliori or cand[0] < migliori[settimana][0]:
                    migliori[settimana] = cand
        if self._aeroporti is None:
            self._aeroporti = {}
        meta = self._aeroporti.get(c.destinazione, {})
        nome = meta.get("nome") or nome_aeroporto(c.destinazione)
        return [Offerta(
            origine=c.origine,
            destinazione=c.destinazione,
            destinazione_nome=nome,
            citta=nome,
            andata=andata,
            ritorno=ritorno,
            prezzo=prezzo,   # Wizz Air dà già il prezzo a persona (verificato con 1 e 2 adulti)
            compagnia="Wizz Air",
            voli="",
            scali=0,
            fonte=self.nome,
            link=link_wizzair(c.origine, c.destinazione, andata, ritorno, r.passeggeri),
            link_google=link_google(c.origine, c.destinazione, andata, ritorno, r.passeggeri,
                                    r.solo_diretti),
            paese=meta.get("paese", ""),
        ) for prezzo, andata, ritorno in (migliori[s] for s in sorted(migliori))]


# ======================================================================
# Regole degli avvisi e testi dei messaggi
# ======================================================================

ETICHETTE_FONTI = {"ryanair": "Ryanair", "wizzair": "Wizz Air", "google": "Google Voli"}
NOTA = ("<i>Prezzo del solo volo, a persona: bagaglio grande e servizi extra esclusi. "
        "Controlla sempre sul sito prima di prenotare.</i>")
MAX_SINGOLI = 3       # fino a 3 voli: un messaggio ciascuno; di più: un elenco
MAX_ELENCO = 5        # quanti voli mostrare nell'elenco
CALO_RIAVVISO = 0.10  # riavvisa lo stesso volo (o meta) se scende almeno del 10%
RICORDO_GIORNI = 14   # dopo 14 giorni un avviso si dimentica


@dataclass
class Statistiche:
    n: int                     # controlli totali con un prezzo
    n_recenti: int             # controlli nella finestra della media
    media: float | None
    minimo: float | None
    ultimo: float | None
    prezzo_24h: float | None   # prezzo di circa un giorno fa


def statistiche(storico: list[tuple[datetime, float]], ora: datetime,
                giorni_media: int) -> Statistiche:
    if not storico:
        return Statistiche(0, 0, None, None, None, None)
    limite = ora - timedelta(days=giorni_media)
    recenti = [p for t, p in storico if t >= limite]
    p24 = next((p for t, p in reversed(storico) if t <= ora - timedelta(hours=23)), None)
    return Statistiche(
        n=len(storico),
        n_recenti=len(recenti),
        media=sum(recenti) / len(recenti) if recenti else None,
        minimo=min(p for _, p in storico),
        ultimo=storico[-1][1],
        prezzo_24h=p24,
    )


# ---------- giudizio rispetto alla media della tratta ----------
def giudizio(sconto: float | None) -> str | None:
    if sconto is None:
        return None
    if sconto >= 35:
        return "Affare eccezionale"
    if sconto >= 20:
        return "Ottimo prezzo"
    if sconto >= 8:
        return "Sotto la media"
    if sconto > -8:
        return "Nella media"
    return "Sopra la media"


def riga_giudizio(o: Offerta) -> str:
    if o.sconto is None or o.media_tratta is None:
        return "📊 Media della tratta non ancora disponibile"
    if abs(o.sconto) < 1:
        return f"📊 In linea con la media della tratta ({fmt_prezzo(o.media_tratta)})"
    verso = "sotto" if o.sconto > 0 else "sopra"
    return (f"📊 {o.giudizio}: {abs(o.sconto):.0f}% {verso} la media della tratta "
            f"({fmt_prezzo(o.media_tratta)})")


def etichetta_breve(o: Offerta) -> str:
    """'Ottimo prezzo −28%' per elenchi e riepiloghi."""
    if o.sconto is None:
        return ""
    if abs(o.sconto) < 1:
        return o.giudizio or ""
    segno = "−" if o.sconto >= 0 else "+"
    return f"{o.giudizio} {segno}{abs(o.sconto):.0f}%"


# ---------- regole ----------
def _record(o: Offerta, st: Statistiche, imp: Impostazioni) -> bool:
    return (st.n >= imp.controlli_minimi and st.minimo is not None
            and o.prezzo < st.minimo - 0.5)


def interessante(r: Ricerca, o: Offerta, imp: Impostazioni) -> bool:
    """Sotto budget, oppure molto sotto la media della sua tratta."""
    return o.prezzo <= r.budget or (o.sconto is not None
                                    and o.sconto >= imp.sotto_media_percento)


def ragioni(r: Ricerca, o: Offerta, st: Statistiche, imp: Impostazioni,
            record: bool) -> list[str]:
    elenco = []
    if o.prezzo <= r.budget:
        elenco.append(f"✅ Sotto il tuo budget di {fmt_prezzo(r.budget)}")
    elenco.append(riga_giudizio(o))
    if record:
        elenco.append(f"🏆 Nuovo minimo storico per questa ricerca (prima {fmt_prezzo(st.minimo)})")
    return elenco


def valuta(r: Ricerca, offerte: list[Offerta], st: Statistiche, imp: Impostazioni,
           stato: dict, ora: datetime) -> list[str]:
    """Restituisce i messaggi da inviare per questa ricerca (anche nessuno).

    Ogni volo (o meta, nelle ricerche "ovunque" e per paese) viene segnalato
    una volta; poi solo se il prezzo scende almeno del 10%.
    """
    if not offerte:
        return []
    registro = stato.setdefault("avvisi", {}).setdefault(r.id, {})
    migliore = offerte[0]
    minimo_euro = 2.0 if r.per_meta else 1.0
    scelti = []
    for o in offerte:
        record = o is migliore and _record(o, st, imp)
        if not (interessante(r, o, imp) or record):
            continue
        chiave = o.destinazione if r.per_meta else o.chiave
        voce = registro.get(chiave)
        if voce is None or ora - da_iso(voce["ts"]) > timedelta(days=RICORDO_GIORNI):
            prima = None
        elif (o.prezzo <= voce["prezzo"] * (1 - CALO_RIAVVISO)
              and voce["prezzo"] - o.prezzo >= minimo_euro) \
                or (record and o.prezzo < voce["prezzo"] - 0.5):
            prima = voce["prezzo"]
        else:
            continue
        scelti.append((o, prima, record, chiave))
    if not scelti:
        return []
    for o, _, _, chiave in scelti:
        registro[chiave] = {"prezzo": o.prezzo, "ts": iso(ora)}
    scelti.sort(key=lambda x: (-(x[0].sconto if x[0].sconto is not None else -999),
                               x[0].prezzo))
    if len(scelti) <= MAX_SINGOLI:
        return [testo_offerta(r, o, prima, ragioni(r, o, st, imp, record))
                for o, prima, record, _ in scelti]
    return [testo_elenco(r, scelti, st)]


# ---------- testi ----------
def _date(o: Offerta) -> str:
    testo = fmt_quando(o.andata)
    if o.ritorno:
        n = notti_tra(o.andata, o.ritorno)
        testo += f" → {fmt_quando(o.ritorno)} · {n} {'notte' if n == 1 else 'notti'}"
    return testo


def _date_brevi(o: Offerta) -> str:
    """Date con l'orario, quando si conosce: 'sab 10 apr 20:10 → mar 13 apr 09:20'."""
    if not o.ritorno:
        return fmt_quando(o.andata)
    return f"{fmt_quando(o.andata)} → {fmt_quando(o.ritorno)}"


def _link(o: Offerta) -> str:
    if o.link == o.link_google:
        return f'<a href="{esc(o.link_google)}">Vedi su Google Voli</a>'
    return (f'<a href="{esc(o.link)}">Prenota su {esc(o.compagnia)}</a> · '
            f'<a href="{esc(o.link_google)}">Google Voli</a>')


def testo_offerta(r: Ricerca, o: Offerta, prima: float | None, righe_ragioni: list[str]) -> str:
    scali = "diretto" if o.scali == 0 else (f"{o.scali} scalo" if o.scali == 1
                                           else f"{o.scali} scali" if o.scali else "")
    dettagli = " · ".join(x for x in (o.compagnia, scali,
                                      f"fonte {ETICHETTE_FONTI.get(o.fonte, o.fonte)}") if x)
    if prima is None:
        testa = [f"✈️ <b>Affare trovato · {esc(r.nome)}</b>"]
    else:
        testa = [f"📉 <b>Prezzo sceso · {esc(r.nome)}</b>",
                 f"Era {fmt_prezzo(prima)}, ora {fmt_prezzo(o.prezzo)}"]
    righe = [
        *testa,
        "",
        f"<b>{fmt_prezzo(o.prezzo)}</b> a persona, "
        f"{'andata e ritorno' if o.ritorno else 'solo andata'}",
        f"🛫 {esc(nome_aeroporto(o.origine))} ({o.origine}) → "
        f"{esc(o.destinazione_nome)} ({o.destinazione})",
        f"📅 {_date(o)}",
        f"🏷 {esc(dettagli)}",
        *righe_ragioni,
        "",
        _link(o),
        NOTA,
    ]
    return "\n".join(righe)


def testo_elenco(r: Ricerca, scelti: list, st: Statistiche) -> str:
    cosa = "mete" if r.per_meta else "voli"
    righe = [f"🌍 <b>{esc(r.nome)}: {len(scelti)} {cosa} da segnalare</b>"]
    for o, _, record, _ in scelti:
        if record:
            righe.append(f"🏆 Nuovo minimo storico per questa ricerca: {fmt_prezzo(o.prezzo)} "
                         f"(prima {fmt_prezzo(st.minimo)})")
    righe += ["I migliori rispetto alla media della tratta:", ""]
    for o, prima, _, _ in scelti[:MAX_ELENCO]:
        dove = (f"<b>{esc(o.citta)}</b> ({o.destinazione}) da {o.origine}" if r.per_meta
                else f"{o.origine}→{o.destinazione}")
        extra = [x for x in (etichetta_breve(o),
                             f"era {fmt_prezzo(prima)}" if prima is not None else "") if x]
        link = o.link if o.link != o.link_google else o.link_google
        righe.append(f"• {dove} · <b>{fmt_prezzo(o.prezzo)}</b>"
                     + (f" ({', '.join(extra)})" if extra else "")
                     + f" · {_date_brevi(o)} · <a href=\"{esc(link)}\">prenota</a>")
    if len(scelti) > MAX_ELENCO:
        righe.append(f"…e altri {len(scelti) - MAX_ELENCO}: li trovi nella pagina dello storico.")
    righe += ["", NOTA]
    return "\n".join(righe)


def _tendenza(st: Statistiche, attuale: float) -> str:
    if st.prezzo_24h is None:
        return ""
    diff = attuale - st.prezzo_24h
    if abs(diff) < 0.5:
        return " · stabile da ieri"
    segno = "↘︎ −" if diff < 0 else "↗︎ +"
    return f" · {segno}{fmt_prezzo(abs(diff))} da ieri"


def testo_riepilogo(oggi: date, blocchi: list[dict], problemi: list[str],
                    url_pagina: str | None) -> str:
    righe = [f"☀️ <b>Radar Voli · riepilogo di {fmt_giorno(oggi)}</b>"]
    for b in blocchi:
        r: Ricerca = b["ricerca"]
        righe += ["", f"<b>{esc(r.nome)}</b>"]
        if b.get("scaduta"):
            righe.append("⏳ Le date sono passate: puoi togliere questa ricerca dal config.")
            continue
        offerte: list[Offerta] = b["offerte"]
        st: Statistiche = b["stat"]
        if not offerte:
            righe.append("Nessun prezzo disponibile al momento.")
            continue
        o = offerte[0]
        if r.per_meta:
            sotto = [x for x in offerte if x.prezzo <= r.budget]
            ottime = [x for x in offerte if x.sconto is not None and x.sconto >= 20]
            prime = ", ".join(f"{esc(x.citta)} {fmt_prezzo(x.prezzo)}" for x in offerte[:4])
            riga = f"{len(sotto)} mete sotto {fmt_prezzo(r.budget)}"
            if ottime:
                riga += f", {len(ottime)} molto sotto la media della loro tratta"
            righe.append(f"{riga}. Le più economiche: {prime}")
            continue
        bollino = " ✅" if o.prezzo <= r.budget else ""
        giud = f" · {etichetta_breve(o)}" if o.sconto is not None else ""
        righe.append(f"Ora <b>{fmt_prezzo(o.prezzo)}</b>{bollino}{giud} · "
                     f"{o.origine}→{o.destinazione} · {_date_brevi(o)}{_tendenza(st, o.prezzo)}")
        extra = [f"budget {fmt_prezzo(r.budget)}"]
        if st.minimo is not None:
            extra.append(f"minimo visto {fmt_prezzo(min(st.minimo, o.prezzo))}")
        righe.append(" · ".join(extra))
    if problemi:
        righe += ["", *problemi]
    if url_pagina:
        righe += ["", f'📊 <a href="{esc(url_pagina)}">Storico e grafici</a>']
    return "\n".join(righe)


def testo_fonte_ko(etichetta: str, n: int, errore: str) -> str:
    return (f"⚠️ <b>{esc(etichetta)} non risponde</b> da {n} controlli di fila "
            f"(ultimo errore: {esc(errore)}).\nIl radar continua con le altre fonti. "
            "Se dura più di qualche giorno, la fonte potrebbe aver cambiato qualcosa.")


def testo_fonte_ok(etichetta: str) -> str:
    return f"✅ {esc(etichetta)} risponde di nuovo."


def testo_errore_config(errore: str) -> str:
    return ("⚠️ <b>Radar Voli: c'è un errore in config.yaml</b>\n\n"
            f"{esc(errore)}\n\nFinché non lo correggi il radar resta fermo.")


def testo_problemi_config(problemi: str) -> str:
    return ("⚠️ <b>Radar Voli: in config.yaml c'è qualcosa da correggere</b>\n\n"
            f"{esc(problemi)}\n\nIntanto il radar continua con il resto: "
            "le ricerche scritte male vengono saltate finché non le correggi.")


def testo_prova(ora_riepilogo: int, n_ricerche: int) -> str:
    return ("✅ <b>Radar Voli è collegato!</b>\n"
            f"Sto seguendo {n_ricerche} {'ricerca' if n_ricerche == 1 else 'ricerche'}: "
            "controllo i voli ogni ora e ti scrivo qui quando trovo un affare. "
            f"Il riepilogo arriva ogni giorno alle {ora_riepilogo}.")


# ======================================================================
# Invio dei messaggi su Telegram
# ======================================================================

LIMITE = 3900  # Telegram accetta fino a 4096 caratteri per messaggio


def _dividi(testo: str) -> list[str]:
    if len(testo) <= LIMITE:
        return [testo]
    parti, corrente = [], ""
    for blocco in testo.split("\n\n"):
        candidato = f"{corrente}\n\n{blocco}" if corrente else blocco
        if len(candidato) <= LIMITE:
            corrente = candidato
            continue
        if corrente:
            parti.append(corrente)
        while len(blocco) > LIMITE:
            taglio = blocco.rfind("\n", 0, LIMITE)
            taglio = taglio if taglio > 0 else LIMITE
            parti.append(blocco[:taglio])
            blocco = blocco[taglio:].lstrip("\n")
        corrente = blocco
    if corrente:
        parti.append(corrente)
    return parti


class Telegram:
    def __init__(self, token: str | None, chat_id: str | None, invio=None):
        self.token = (token or "").strip()
        self.chat_id = (chat_id or "").strip()
        self._invio = invio
        self.inviati: list[str] = []

    @classmethod
    def da_ambiente(cls) -> "Telegram":
        return cls(os.environ.get("TELEGRAM_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID"))

    @property
    def configurato(self) -> bool:
        return bool(self.token and self.chat_id) or self._invio is not None

    def invia(self, testo: str) -> bool:
        ok = True
        for parte in _dividi(testo):
            self.inviati.append(parte)
            if self._invio is not None:
                self._invio(parte)
                continue
            if not (self.token and self.chat_id):
                print("— Messaggio (Telegram non configurato) —\n" + parte + "\n")
                continue
            ok = self._post(parte) and ok
        return ok

    def _post(self, testo: str) -> bool:
        import requests

        try:
            risposta = requests.post(
                f"https://api.telegram.org/bot{self.token}/sendMessage",
                json={"chat_id": self.chat_id, "text": testo, "parse_mode": "HTML",
                      "disable_web_page_preview": True},
                timeout=20,
            )
            dati = risposta.json()
        except Exception as e:  # rete o risposta non valida
            print(f"Telegram: invio non riuscito ({type(e).__name__}).")
            return False
        if not dati.get("ok"):
            # Mai stampare il token: solo il motivo restituito da Telegram.
            print(f"Telegram: invio rifiutato ({dati.get('description', 'motivo sconosciuto')}).")
            return False
        return True


# ======================================================================
# Un giro completo del radar
# ======================================================================

SOGLIA_GUASTO = 6                       # controlli falliti di fila prima di avvisare
# secondi di pausa tra una richiesta e l'altra
PAUSE = {"ryanair": (0.6, 1.5), "wizzair": (0.8, 1.8), "google": (2.0, 4.5)}
TENTATIVI = {"ryanair": 3, "wizzair": 2, "google": 2}  # tentativi per richiesta
CLASSI_FONTI = {"ryanair": Ryanair, "wizzair": WizzAir, "google": GoogleVoli}


def url_pagina() -> str | None:
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    if "/" not in repo:
        return None
    proprietario, nome = repo.split("/", 1)
    if nome.lower() == f"{proprietario.lower()}.github.io":
        return f"https://{proprietario.lower()}.github.io/"
    return f"https://{proprietario.lower()}.github.io/{nome}/"


def _da_ripetere(precedente: dict | None, testo: str, ora: datetime) -> bool:
    """Un avviso sul config si manda se è nuovo, o di nuovo dopo 24 ore se resta."""
    if not precedente:
        return True
    return (precedente.get("impronta") != impronta(testo)
            or ora - da_iso(precedente["ts"]) > timedelta(hours=24))


def pianifica_google(ricerche: list[Ricerca], fonte, stato: dict, massimo: int,
                     oggi: date) -> list:
    """Sceglie quali combinazioni chiedere a Google in questo giro."""
    return pianifica(ricerche, fonte, stato.setdefault("cursori_google", {}), massimo, oggi)


def pianifica(ricerche: list[Ricerca], fonte, cursori: dict, massimo: int, oggi: date) -> list:
    """Sceglie quali richieste fare a una fonte in questo giro (Google, Wizz Air).

    Le ricerche con poche richieste (fino a 4) vengono controllate sempre; le altre
    a rotazione, ripartendo ogni volta da dove si era rimasti (`cursori`).
    """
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
    archivio = Archivio(radice / "dati")
    stato = archivio.stato
    tg = telegram or Telegram.da_ambiente()
    pagina = os.environ.get("RADAR_URL_PAGINA") or url_pagina()

    # ---------- configurazione ----------
    problemi_config: list[str] = []
    try:
        imp, ricerche = carica_config(radice / "config.yaml", problemi_config)
    except ConfigError as e:
        errore = str(e)
        print("Errore in config.yaml:\n" + errore)
        if _da_ripetere(stato.get("errore_config"), errore, ora):
            tg.invia(testo_errore_config(errore))
            stato["errore_config"] = {"impronta": impronta(errore), "ts": iso(ora)}
        # la pagina mostra l'errore sopra gli ultimi dati salvati
        dashboard = _leggi_json(archivio.p_dashboard) or {
            "aggiornato": iso(ora), "repo": os.environ.get("GITHUB_REPOSITORY", ""),
            "fonti": {}, "ricerche": []}
        dashboard["errore_config"] = errore
        archivio.salva(dashboard)
        return 1
    messaggi: list[str] = []
    problemi_prima = copy.deepcopy(stato.get("problemi_config"))
    era_fermo = stato.pop("errore_config", None) is not None
    if era_fermo:
        messaggi.append("✅ Il radar è ripartito." if problemi_config
                        else "✅ config.yaml è di nuovo corretto: il radar è ripartito.")
    if problemi_config:
        testo = "\n".join(f"• {p}" for p in problemi_config)
        print("Problemi in config.yaml (il radar continua):\n" + testo)
        if era_fermo or _da_ripetere(stato.get("problemi_config"), testo, ora):
            messaggi.append(testo_problemi_config(testo))
            stato["problemi_config"] = {"impronta": impronta(testo), "ts": iso(ora)}
    elif stato.pop("problemi_config", None) and not era_fermo:
        messaggi.append("✅ config.yaml è di nuovo tutto corretto.")

    oggi = ora.astimezone(ROMA).date()
    if fonti is None:
        fonti = {n: CLASSI_FONTI[n]() for n in imp.fonti}
    attive = [r for r in ricerche if r.attiva and r.andata_al >= oggi]
    archivio.pulisci({r.id for r in ricerche}, ora)
    for r in archivio.allinea_firme(ricerche):
        print(f"  «{r.nome}» è stata modificata: tolte le offerte salvate con i vecchi "
              "parametri, lo storico resta.")
    archivio.pulisci_tratte(ora, imp.giorni_media)
    print(f"Radar Voli · {ora.astimezone(ROMA):%d/%m/%Y %H:%M} · "
          f"{len(attive)} ricerche attive · fonti: {', '.join(fonti) or 'nessuna'}")

    # ---------- lettura delle fonti ----------
    esiti = {n: {"ok": 0, "ko": 0, "errore": "", "saltate": 0} for n in fonti}

    def chiama(fonte, r: Ricerca, compito) -> None:
        es = esiti[fonte.nome]
        if es["ok"] == 0 and es["ko"] >= 3:
            # le prime 3 richieste sono fallite tutte: la fonte è giù, inutile insistere
            es["saltate"] += 1
            return
        tentativi = TENTATIVI.get(fonte.nome, 1)
        for tentativo in range(1, tentativi + 1):
            try:
                offerte = fonte.esegui(r, compito, oggi)
            except Exception as e:  # una fonte che sbaglia non deve fermare il giro
                errore = f"{type(e).__name__}: {e}"[:200]
                if tentativo < tentativi:
                    # "troppe richieste" (429): si aspetta di più prima di riprovare
                    if attesa:
                        time.sleep((5 if "429" in errore else 2) * tentativo)
                    continue
                esiti[fonte.nome]["ko"] += 1
                esiti[fonte.nome]["errore"] = errore
                print(f"  [{fonte.etichetta}] {r.nome} · {compito.chiave} → {errore}")
                break
            archivio.aggiorna(r.id, fonte.nome, compito.chiave, offerte, ora)
            for o in offerte:
                archivio.registra_tratta(o, ora)
            if fonte.nome == "google":
                archivio.segna_visto(r.id, compito.chiave, ora)
            esiti[fonte.nome]["ok"] += 1
            break
        if attesa:
            time.sleep(random.uniform(*PAUSE.get(fonte.nome, (1, 2))))

    if "ryanair" in fonti:
        for r in attive:
            for compito in fonti["ryanair"].compiti(r, oggi):
                chiama(fonti["ryanair"], r, compito)
    if "wizzair" in fonti:
        try:   # serve la mappa delle rotte: se non arriva, Wizz Air salta questo giro
            piano = pianifica(attive, fonti["wizzair"], stato.setdefault("cursori_wizzair", {}),
                              WIZZ_MAX_PER_GIRO, oggi)
        except Exception as e:
            piano = []
            esiti["wizzair"]["ko"] += 1
            esiti["wizzair"]["errore"] = f"{type(e).__name__}: {e}"[:200]
            print(f"  [Wizz Air] rotte non disponibili → {esiti['wizzair']['errore']}")
        for r, compito in piano:
            chiama(fonti["wizzair"], r, compito)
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
        print(f"  {etichetta}: {es['ok']} richieste riuscite, {es['ko']} fallite"
              + (f", {es['saltate']} saltate perché la fonte non risponde" if es["saltate"] else ""))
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
    if problemi_config:
        n = len(problemi_config)
        quante = "c'è 1 cosa" if n == 1 else f"ci sono {n} cose"
        problemi.append(f"⚠️ In config.yaml {quante} da correggere: "
                        "le ricerche scritte male vengono saltate.")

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
        for o in offerte:   # confronto con la media della stessa tratta
            media, _ = archivio.media_tratta(o, ora, imp.giorni_media)
            if media:
                o.media_tratta = round(media, 2)
                o.sconto = round((1 - o.prezzo / media) * 100, 1)
                o.giudizio = giudizio(o.sconto)
        st = statistiche(archivio.storico(r.id), ora, imp.giorni_media)
        messaggi.extend(valuta(r, offerte, st, imp, stato, ora))
        if offerte:
            archivio.aggiungi_storico(r.id, offerte[0], ora)
        blocchi.append({"ricerca": r, "offerte": offerte, "stat": st})

        dopo = statistiche(archivio.storico(r.id), ora, imp.giorni_media)
        scheda.update({
            "attuale": ({**offerte[0].to_dict(), "sotto_budget": offerte[0].prezzo <= r.budget}
                        if offerte else None),
            "offerte": [o.to_dict() for o in offerte[:15 if r.per_meta else 10]],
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
        if problemi_config and problemi_prima != stato.get("problemi_config"):
            if problemi_prima is None:
                stato.pop("problemi_config", None)
            else:
                stato["problemi_config"] = problemi_prima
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
        "problemi_config": problemi_config,   # righe di config.yaml ignorate (vedi index.html)
    }
    archivio.salva(dashboard)
    return 0


# ======================================================================
# Avvio
# ======================================================================

def main() -> None:
    radice = Path(os.environ.get("RADAR_CARTELLA", "."))
    modalita = (os.environ.get("MODALITA") or "normale").strip().lower()
    sys.exit(esegui(radice, datetime.now(timezone.utc), modalita))


if __name__ == "__main__":
    main()
