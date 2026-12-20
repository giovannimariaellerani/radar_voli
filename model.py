"""Struttura dati di un'offerta di volo."""

from __future__ import annotations

from dataclasses import asdict, dataclass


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
    destinazione: str | None   # None = ovunque
    andata: str | None = None  # solo per Google
    ritorno: str | None = None
