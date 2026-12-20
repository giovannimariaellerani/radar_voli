"""Lettura e controllo di config.yaml."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

import yaml

from .util import CITTA_AEROPORTI, GIORNI_IT, fmt_intervallo, impronta, slug

FONTI_NOTE = ("ryanair", "google")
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

    @property
    def tipo(self) -> str:
        if self.destinazioni is None:
            return "ovunque"
        if self.andata_dal == self.andata_al and (
            self.notti is None or self.notti[0] == self.notti[1]
        ):
            return "esatta"
        return "flessibile"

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


def _codici(valore, campo: str, nome: str, errori: list[str]) -> list[str]:
    elementi = valore if isinstance(valore, list) else [valore]
    codici = []
    for el in elementi:
        codice = str(el).strip().upper()
        if not re.fullmatch(r"[A-Z]{3}", codice):
            errori.append(f"«{nome}»: in «{campo}» «{el}» non è un codice di 3 lettere "
                          "(es. VCE, BCN, LON).")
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
    if dest_grezza is None or (isinstance(dest_grezza, str)
                               and dest_grezza.strip().lower() in PAROLE_OVUNQUE):
        destinazioni, dest_testo = None, "ovunque"
    else:
        destinazioni = _codici(dest_grezza, "destinazione", nome, errori)
        dest_testo = ", ".join(str(x).upper() for x in
                               (dest_grezza if isinstance(dest_grezza, list) else [dest_grezza]))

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
    else:
        if not (dal and al):
            errori.append(f"«{nome}»: indica «andata» (data precisa) oppure "
                          "«andata_dal» e «andata_al» (finestra di date).")
        elif al < dal:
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

    if len(errori) > n_errori:
        return None

    parametri = [partenze, destinazioni, dal, al, notti, giorni, passeggeri,
                 bool(grezza.get("solo_diretti", True))]
    return Ricerca(
        id=f"{slug(nome)}-{impronta(parametri)}",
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
    )


def carica_config(percorso: str | Path = "config.yaml") -> tuple[Impostazioni, list[Ricerca]]:
    percorso = Path(percorso)
    if not percorso.exists():
        raise ConfigError(f"Non trovo il file {percorso.name}.")
    try:
        dati = yaml.safe_load(percorso.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as e:
        riga = getattr(getattr(e, "problem_mark", None), "line", None)
        dove = f" (vicino alla riga {riga + 1})" if riga is not None else ""
        raise ConfigError(f"config.yaml non si legge{dove}: controlla rientri e due punti. "
                          f"Dettaglio: {getattr(e, 'problem', e)}") from None

    errori: list[str] = []
    imp_grezze = dati.get("impostazioni") or {}
    imp = Impostazioni()
    for campo, tipo in (("ora_riepilogo", int), ("sotto_media_percento", float),
                        ("controlli_minimi", int), ("giorni_media", int),
                        ("google_max_per_controllo", int)):
        if campo in imp_grezze:
            try:
                setattr(imp, campo, tipo(imp_grezze[campo]))
            except (TypeError, ValueError):
                errori.append(f"Impostazioni: «{campo}» deve essere un numero.")
    if not 0 <= imp.ora_riepilogo <= 23:
        errori.append("Impostazioni: «ora_riepilogo» va da 0 a 23.")
    if "fonti" in imp_grezze:
        fonti = [str(f).strip().lower() for f in (imp_grezze["fonti"] or [])]
        sconosciute = [f for f in fonti if f not in FONTI_NOTE]
        if sconosciute:
            errori.append(f"Impostazioni: fonti sconosciute {sconosciute}. "
                          f"Quelle disponibili sono {list(FONTI_NOTE)}.")
        imp.fonti = tuple(f for f in fonti if f in FONTI_NOTE)

    ricerche = []
    for i, grezza in enumerate(dati.get("ricerche") or [], start=1):
        r = _ricerca(grezza, i, errori)
        if r:
            ricerche.append(r)
    if not dati.get("ricerche"):
        errori.append("Non c'è nessuna ricerca sotto «ricerche:».")

    nomi = [r.nome for r in ricerche]
    doppi = sorted({n for n in nomi if nomi.count(n) > 1})
    if doppi:
        errori.append(f"Ci sono ricerche con lo stesso nome: {', '.join(doppi)}. "
                      "Dai a ognuna un nome diverso.")

    if errori:
        raise ConfigError("\n".join(f"• {e}" for e in errori))
    return imp, ricerche
