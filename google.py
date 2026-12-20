"""Fonte Google Voli, letta con la libreria open source fast-flights.

Copre tutte le compagnie (easyJet, Wizz, Volotea, ITA...), ma ogni
richiesta riguarda una sola combinazione di aeroporti e date. Per le
ricerche con date flessibili il radar controlla qualche combinazione a
ogni giro e le copre tutte nel corso di uno o due giorni.
"""

from __future__ import annotations

from datetime import date, timedelta

from ..config import Ricerca
from ..model import Compito, Offerta
from ..util import date_tra, link_google, nome_aeroporto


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
            return []  # la ricerca "ovunque" la fa solo Ryanair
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
