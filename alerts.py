"""Quando scrivere e cosa scrivere: regole degli avvisi e testi dei messaggi."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta

from .config import Impostazioni, Ricerca
from .model import Offerta
from .store import da_iso, iso
from .util import esc, fmt_giorno, fmt_prezzo, fmt_quando, nome_aeroporto, notti_tra

ETICHETTE_FONTI = {"ryanair": "Ryanair", "google": "Google Voli"}
NOTA = ("<i>Prezzo del solo volo, a persona: bagaglio grande e servizi extra esclusi. "
        "Controlla sempre sul sito prima di prenotare.</i>")
MAX_METE = 8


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


# ---------- regole ----------
def _puo_avvisare(registro: dict, chiave: str, prezzo: float, ora: datetime,
                  calo: float = 0.05, minimo: float = 1.0) -> bool:
    """Evita di ripetere lo stesso avviso: dopo il primo serve un calo ulteriore
    (di default almeno 5%, minimo 1 €). Dopo 14 giorni il ricordo scade."""
    voce = registro.get(chiave)
    if voce is None or ora - da_iso(voce["ts"]) > timedelta(days=14):
        return True
    return prezzo <= voce["prezzo"] - max(minimo, voce["prezzo"] * calo)


def _registra(registro: dict, chiave: str, prezzo: float, ora: datetime) -> None:
    registro[chiave] = {"prezzo": prezzo, "ts": iso(ora)}


def motivi(r: Ricerca, o: Offerta, st: Statistiche, imp: Impostazioni) -> list[str]:
    elenco = []
    if o.prezzo <= r.budget:
        elenco.append(f"✅ Sotto il tuo budget di {fmt_prezzo(r.budget)}")
    if st.n_recenti >= imp.controlli_minimi and st.media:
        calo = (1 - o.prezzo / st.media) * 100
        if calo >= imp.sotto_media_percento:
            elenco.append(f"📉 −{calo:.0f}% rispetto alla media degli ultimi "
                          f"{imp.giorni_media} giorni ({fmt_prezzo(st.media)})")
    if st.n >= imp.controlli_minimi and st.minimo is not None and o.prezzo < st.minimo - 0.5:
        elenco.append(f"🏆 Nuovo minimo storico (prima {fmt_prezzo(st.minimo)})")
    return elenco


def valuta(r: Ricerca, offerte: list[Offerta], st: Statistiche, imp: Impostazioni,
           stato: dict, ora: datetime) -> str | None:
    """Restituisce il testo dell'avviso, oppure None se non c'è niente da dire."""
    if not offerte:
        return None
    registro = stato.setdefault("avvisi", {}).setdefault(r.id, {})
    migliore = offerte[0]

    if r.tipo != "ovunque":
        ragioni = motivi(r, migliore, st, imp)
        if not ragioni or not _puo_avvisare(registro, "migliore", migliore.prezzo, ora):
            return None
        _registra(registro, "migliore", migliore.prezzo, ora)
        altre = [o for o in offerte[1:] if o.prezzo <= r.budget][:3]
        return testo_offerta(r, migliore, ragioni, altre)

    # Con tante mete si riavvisa solo per cali più netti (10%, minimo 2 €).
    nuove = [o for o in offerte
             if o.prezzo <= r.budget
             and _puo_avvisare(registro, o.destinazione, o.prezzo, ora, calo=0.10, minimo=2.0)]
    speciali = [m for m in motivi(r, migliore, st, imp) if not m.startswith("✅")]
    speciale = bool(speciali) and _puo_avvisare(registro, "migliore", migliore.prezzo, ora)
    if not nuove and not speciale:
        return None
    for o in nuove:
        _registra(registro, o.destinazione, o.prezzo, ora)
    if speciale:
        _registra(registro, "migliore", migliore.prezzo, ora)
    return testo_ovunque(r, nuove, migliore if speciale else None, speciali)


# ---------- testi ----------
def _date(o: Offerta) -> str:
    testo = fmt_quando(o.andata)
    if o.ritorno:
        n = notti_tra(o.andata, o.ritorno)
        testo += f" → {fmt_quando(o.ritorno)} · {n} {'notte' if n == 1 else 'notti'}"
    return testo


def _date_brevi(o: Offerta) -> str:
    if not o.ritorno:
        return fmt_quando(o.andata[:10])
    return f"{fmt_quando(o.andata[:10])} → {fmt_quando(o.ritorno[:10])}"


def _link(o: Offerta) -> str:
    if o.link == o.link_google:
        return f'<a href="{esc(o.link_google)}">Vedi su Google Voli</a>'
    return (f'<a href="{esc(o.link)}">Prenota su {esc(o.compagnia)}</a> · '
            f'<a href="{esc(o.link_google)}">Google Voli</a>')


def testo_offerta(r: Ricerca, o: Offerta, ragioni: list[str], altre: list[Offerta]) -> str:
    scali = "diretto" if o.scali == 0 else (f"{o.scali} scalo" if o.scali == 1
                                           else f"{o.scali} scali" if o.scali else "")
    dettagli = " · ".join(x for x in (o.compagnia, scali,
                                      f"fonte {ETICHETTE_FONTI.get(o.fonte, o.fonte)}") if x)
    righe = [
        f"✈️ <b>Affare trovato · {esc(r.nome)}</b>",
        "",
        f"<b>{fmt_prezzo(o.prezzo)}</b> a persona, "
        f"{'andata e ritorno' if o.ritorno else 'solo andata'}",
        f"🛫 {esc(nome_aeroporto(o.origine))} ({o.origine}) → "
        f"{esc(o.destinazione_nome)} ({o.destinazione})",
        f"📅 {_date(o)}",
        f"🏷 {esc(dettagli)}",
        *ragioni,
    ]
    if altre:
        righe += ["", "Altre opzioni sotto budget:"]
        righe += [f"• {fmt_prezzo(a.prezzo)} · {_date_brevi(a)} · {a.origine}→{a.destinazione}"
                  for a in altre]
    righe += ["", _link(o), NOTA]
    return "\n".join(righe)


def testo_ovunque(r: Ricerca, nuove: list[Offerta], migliore: Offerta | None,
                  speciali: list[str]) -> str:
    righe = [f"🌍 <b>{esc(r.nome)}</b>"]
    if migliore:
        righe += ["", f"Il prezzo più basso ora è <b>{esc(migliore.citta)} "
                      f"{fmt_prezzo(migliore.prezzo)}</b> da {migliore.origine}", *speciali]
    if nuove:
        righe += ["", f"<b>Mete sotto {fmt_prezzo(r.budget)}</b>"]
        for o in nuove[:MAX_METE]:
            link = o.link if o.link != o.link_google else o.link_google
            righe.append(f"• <b>{esc(o.citta)}</b> ({o.destinazione}) da {o.origine} · "
                         f"<b>{fmt_prezzo(o.prezzo)}</b> · {_date_brevi(o)} · "
                         f'<a href="{esc(link)}">prenota</a>')
        if len(nuove) > MAX_METE:
            righe.append(f"…e altre {len(nuove) - MAX_METE} mete: le trovi nella pagina "
                         "dello storico.")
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
        if r.tipo == "ovunque":
            sotto = [x for x in offerte if x.prezzo <= r.budget]
            prime = ", ".join(f"{esc(x.citta)} {fmt_prezzo(x.prezzo)}" for x in offerte[:4])
            righe.append(f"{len(sotto)} mete sotto {fmt_prezzo(r.budget)}. "
                         f"Le più economiche: {prime}")
            continue
        bollino = " ✅" if o.prezzo <= r.budget else ""
        righe.append(f"Ora <b>{fmt_prezzo(o.prezzo)}</b>{bollino} · {o.origine}→{o.destinazione}"
                     f" · {_date_brevi(o)}{_tendenza(st, o.prezzo)}")
        extra = [f"budget {fmt_prezzo(r.budget)}"]
        if st.media:
            extra.append(f"media {fmt_prezzo(st.media)}")
        if st.minimo is not None:
            extra.append(f"minimo {fmt_prezzo(min(st.minimo, o.prezzo))}")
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


def testo_prova(ora_riepilogo: int, n_ricerche: int) -> str:
    return ("✅ <b>Radar Voli è collegato!</b>\n"
            f"Sto seguendo {n_ricerche} {'ricerca' if n_ricerche == 1 else 'ricerche'}: "
            "controllo i voli ogni ora e ti scrivo qui quando trovo un affare. "
            f"Il riepilogo arriva ogni giorno alle {ora_riepilogo}.")
