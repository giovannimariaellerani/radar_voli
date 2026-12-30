"""Prove offline di Radar Voli (nessuna connessione a Ryanair, Google o Telegram).

Avvio:  python -m pytest tests -q
Usano tests/config_esempio.yaml, non il config.yaml personale.
"""

import dataclasses
import json
import random
import shutil
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

PROGETTO = Path(__file__).resolve().parent.parent
ESEMPIO = Path(__file__).resolve().parent / "config_esempio.yaml"
sys.path.insert(0, str(PROGETTO))

from radar_voli import (Archivio, ConfigError, FonteErrore, GoogleVoli, Offerta,  # noqa: E402
                        Ryanair, Telegram, WizzAir, _dividi, _interpreta_risposta,
                        carica_config, esegui, giudizio, id_ricerca, pianifica_google,
                        statistiche)

OGGI = date(2026, 12, 20)


def aeroporto(codice, nome, citta, mac=None):
    c = {"code": citta.upper(), "countryCode": "xx", "name": citta}
    if mac:
        c["macCode"] = mac
    return {"countryName": "X", "iataCode": codice, "name": nome, "seoName": nome.lower(), "city": c}


def tariffa(o, d, nome_d, citta_d, andata, ritorno, p_out, p_in, mac=None):
    po = {"value": p_out, "currencyCode": "EUR", "currencySymbol": "€"}
    pi = {"value": p_in, "currencyCode": "EUR", "currencySymbol": "€"}
    return {
        "outbound": {"departureAirport": aeroporto(o, "Venezia M.Polo", "Venezia", "VEN"),
                     "arrivalAirport": aeroporto(d, nome_d, citta_d, mac),
                     "departureDate": andata, "arrivalDate": andata, "price": po,
                     "flightNumber": "FR525"},
        "inbound": {"departureAirport": aeroporto(d, nome_d, citta_d, mac),
                    "arrivalAirport": aeroporto(o, "Venezia M.Polo", "Venezia", "VEN"),
                    "departureDate": ritorno, "arrivalDate": ritorno, "price": pi,
                    "flightNumber": "FR524"},
        "summary": {"price": {"value": round(p_out + p_in, 2), "currencyCode": "EUR"},
                    "tripDurationDays": 2},
    }


# Ricostruita sulla risposta reale vista per VCE, marzo 2027
RISPOSTA_REALE = {"arrivalAirportCategories": None, "fares": [
    tariffa("VCE", "CAG", "Cagliari", "Cagliari", "2027-03-02T10:00:00", "2027-03-06T22:30:00", 24.99, 14.99),
    tariffa("VCE", "LTN", "Londra (Luton)", "Londra", "2027-03-04T19:35:00", "2027-03-06T11:00:00", 21.54, 22.35, "LON"),
    tariffa("VCE", "STN", "Londra (Stansted)", "Londra", "2027-03-02T14:40:00", "2027-03-04T17:15:00", 22.99, 24.99, "LON"),
], "nextPage": 1, "size": 3}


@pytest.fixture
def cartella(tmp_path):
    shutil.copy(ESEMPIO, tmp_path / "config.yaml")
    return tmp_path


# ---------------- configurazione ----------------
def test_config_di_esempio_valido():
    imp, ricerche = carica_config(ESEMPIO)
    assert [r.tipo for r in ricerche] == ["esatta", "flessibile", "ovunque"]
    bcn, lon, ovunque = ricerche
    assert bcn.notti == (3, 3) and bcn.andata_dal == date(2027, 4, 30)
    assert lon.destinazioni == ["STN", "LTN", "LGW", "LHR"]
    assert lon.giorni_partenza == [4, 5]
    assert ovunque.destinazioni is None and ovunque.escludi == {"CAG", "PMO"}
    assert imp.fonti == ("ryanair", "google")
    print("\n" + "\n".join(r.descrizione() for r in ricerche))


def test_config_errori_spiegati(tmp_path):
    (tmp_path / "config.yaml").write_text("""
ricerche:
  - nome: Prova
    partenze: [VCEE]
    destinazione: BCN
    andata_dal: 2027-03-10
    andata_al: 2027-03-01
    giorni_partenza: [venerdì, xyz]
""", encoding="utf-8")
    with pytest.raises(ConfigError) as e:
        carica_config(tmp_path / "config.yaml")
    testo = str(e.value)
    print("\n" + testo)
    assert "VCEE" in testo and "andata_al" in testo and "budget" in testo and "xyz" in testo


def test_config_yaml_rotto(tmp_path):
    (tmp_path / "config.yaml").write_text("ricerche:\n  - nome: A\n\tpartenze: [VCE]\n")
    with pytest.raises(ConfigError) as e:
        carica_config(tmp_path / "config.yaml")
    assert "riga" in str(e.value)


# ---------------- Ryanair ----------------
def test_ryanair_parametri_e_interpretazione():
    _, ricerche = carica_config(ESEMPIO)
    lon = ricerche[1]
    src = Ryanair(http_get=lambda url, p: RISPOSTA_REALE)
    compiti = src.compiti(lon, OGGI)
    # marzo diviso in 3 finestre (1-14, 15-28, 29-31) × 2 partenze × 4 aeroporti
    assert [c.chiave for c in compiti][:2] == ["VCE|STN|2027-03-01", "VCE|LTN|2027-03-01"]
    assert len(compiti) == 24 and compiti[-1].dal == "2027-03-29"
    endpoint, p = src.parametri(lon, compiti[1], OGGI)
    assert endpoint == "roundTripFares"
    assert p["outboundDepartureDaysOfWeek"] == "FRIDAY,SATURDAY"
    assert p["durationFrom"] == 2 and p["durationTo"] == 3
    assert p["outboundDepartureDateTo"] == "2027-03-14"
    assert p["inboundDepartureDateTo"] == "2027-03-17" and p["language"] == "it"
    offerte = src.esegui(lon, compiti[1], OGGI)
    assert {o.destinazione for o in offerte} == {"LTN", "STN"}   # Cagliari scartata
    ltn = next(o for o in offerte if o.destinazione == "LTN")
    assert ltn.prezzo == 43.89 and ltn.citta == "Londra" and ltn.ritorno == "2027-03-06T11:00"
    assert "originIata=VCE" in ltn.link and "google.com/travel/flights" in ltn.link_google


def test_ryanair_esatta_filtra_date_e_ovunque_esclude():
    _, ricerche = carica_config(ESEMPIO)
    bcn, _, ovunque = ricerche
    src = Ryanair(http_get=lambda url, p: RISPOSTA_REALE)
    assert src.esegui(bcn, src.compiti(bcn, OGGI)[0], OGGI) == []
    mete = {o.destinazione for o in src.esegui(ovunque, src.compiti(ovunque, OGGI)[0], OGGI)}
    assert mete == {"LTN", "STN"}   # CAG è tra le escluse


def test_ryanair_risposte_http():
    assert _interpreta_risposta(404, '{"code":"InvalidRoute"}')["fares"] == []
    with pytest.raises(Exception):
        _interpreta_risposta(403, "<html>blocked</html>")
    with pytest.raises(Exception):
        _interpreta_risposta(503, '{"x":1}')


# ---------------- Google ----------------
def volo_finto(prezzo, o, d, y=2027, m=3, g=5, scali=0, compagnie=("easyJet",)):
    tratte = []
    punti = [o] + [f"X{i}" for i in range(scali)] + [d]
    for a, b in zip(punti, punti[1:]):
        tratte.append(SimpleNamespace(
            from_airport=SimpleNamespace(code=a, name=a),
            to_airport=SimpleNamespace(code=b, name=f"Aeroporto {b}"),
            departure=SimpleNamespace(date=(y, m, g), time=(7, 5))))
    return SimpleNamespace(price=prezzo, airlines=list(compagnie), flights=tratte)


def test_google_compiti_e_offerta():
    _, ricerche = carica_config(ESEMPIO)
    bcn, lon, ovunque = ricerche
    g = GoogleVoli(cerca=lambda c, r: [volo_finto(120, c.origine, c.destinazione, m=4, g=30),
                                       volo_finto(80, c.origine, c.destinazione, m=4, g=30, scali=1),
                                       volo_finto(95, c.origine, c.destinazione, m=4, g=30)])
    assert g.compiti(ovunque, OGGI) == []
    assert len(g.compiti(bcn, OGGI)) == 2
    n_lon = len(g.compiti(lon, OGGI))
    assert n_lon == 8 * 2 * 2 * 4   # 8 ven/sab a marzo × 2 durate × 2 partenze × 4 aeroporti
    c = g.compiti(bcn, OGGI)[0]
    [o] = g.esegui(bcn, c, OGGI)
    assert o.prezzo == 95 and o.scali == 0 and o.andata == "2027-04-30T07:05"  # 80 € ha uno scalo
    assert o.link == o.link_google and "tfs=" in o.link


def test_pianificazione_google_a_rotazione():
    _, ricerche = carica_config(ESEMPIO)
    g = GoogleVoli(cerca=lambda c, r: [])
    stato = {}
    visti = set()
    for _ in range(12):
        piano = pianifica_google(ricerche, g, stato, 15, OGGI)
        assert len(piano) == 15
        assert sum(1 for r, _ in piano if r.tipo == "esatta") == 2   # le esatte sempre
        visti |= {c.chiave for r, c in piano if r.tipo == "flessibile"}
    assert len(visti) == 128   # tutte le combinazioni coperte in 12 giri


# ---------------- simulazione di 3 giorni ----------------
class RyanairFinta(Ryanair):
    """Usa il vero interprete su risposte generate."""

    def __init__(self, ora_rif):
        super().__init__(http_get=self._risposta)
        self.ora_rif = ora_rif

    def _risposta(self, url, p):
        h = self.ora_rif["h"]
        rnd = random.Random(hash((p["departureAirportIataCode"], p.get("arrivalAirportIataCode"), h)))
        if self.ora_rif.get("ryanair_ko"):
            raise RuntimeError("HTTP 403")
        arrivi = ([p["arrivalAirportIataCode"]] if "arrivalAirportIataCode" in p
                  else ["BUD", "KRK", "CAG", "STN", "BCN", "OPO"])
        if "arrivalAirportIataCode" in p and p["arrivalAirportIataCode"] in ("LHR", "LGW"):
            return {"fares": []}
        fares = []
        for i, d in enumerate(arrivi):
            base = 30 + 8 * i + 6 * ((h // 5) % 4) + rnd.uniform(-2, 2)
            if h == 50 and d in ("STN", "LTN"):
                base = 14   # crollo del prezzo per Londra al giro 50
            andata = p["outboundDepartureDateFrom"]
            if p.get("outboundDepartureDaysOfWeek"):
                andata = "2027-03-05"
            if "arrivalAirportIataCode" in p and p["arrivalAirportIataCode"] == "BCN":
                andata = "2027-04-30"
            dur = int(p.get("durationFrom", 2))
            rit = (date.fromisoformat(andata) + timedelta(days=dur)).isoformat()
            fares.append(tariffa(p["departureAirportIataCode"], d, f"Aeroporto {d}", f"Città {d}",
                                 andata + "T07:00:00", rit + "T20:00:00",
                                 round(base / 2, 2), round(base / 2, 2)))
        fares.sort(key=lambda f: f["summary"]["price"]["value"])
        return {"fares": fares}


def test_simulazione_tre_giorni(cartella, capsys):
    ricevuti = []
    tg = Telegram(None, None, invio=ricevuti.append)
    stato_sim = {"h": 0}

    def cerca_google(c, r):
        if 20 <= stato_sim["h"] < 30:
            raise AttributeError("'NoneType' object has no attribute 'text'")   # blocco
        return [volo_finto(110 + (stato_sim["h"] % 7), c.origine, c.destinazione)]

    fonti = {"ryanair": RyanairFinta(stato_sim), "google": GoogleVoli(cerca=cerca_google)}
    inizio = datetime(2026, 12, 20, 5, 17, tzinfo=timezone.utc)   # 06:17 a Roma
    per_ora = {}
    for h in range(72):
        stato_sim["h"] = h
        prima = len(ricevuti)
        codice = esegui(cartella, inizio + timedelta(hours=h), fonti=fonti, telegram=tg,
                        attesa=False)
        assert codice == 0
        per_ora[h] = ricevuti[prima:]

    riepiloghi = [h for h, msg in per_ora.items() for m in msg if "riepilogo" in m]
    assert riepiloghi == [2, 26, 50], riepiloghi            # ogni giorno alle 08:17 di Roma
    guasto = [h for h, msg in per_ora.items() for m in msg if "<b>Google Voli non risponde</b>" in m]
    assert guasto == [25], guasto                            # dopo 6 giri falliti
    ripresa = [h for h, msg in per_ora.items() for m in msg if "risponde di nuovo" in m]
    assert ripresa == [30], ripresa
    assert any("Londra" in m and "Nuovo minimo storico" in m for m in per_ora[50]), per_ora[50]
    assert any("Ovunque" in m for m in per_ora[0])            # mete sotto budget al primo giro

    # niente ripetizioni: lo stesso avviso non torna se il prezzo non scende
    affari = [h for h, msg in per_ora.items() for m in msg if "Barcellona" in m and "riepilogo" not in m]
    assert len(affari) <= 8, affari

    dati = cartella / "dati"
    dash = json.loads((dati / "dashboard.json").read_text())
    assert [r["stato"] for r in dash["ricerche"]] == ["attiva"] * 3
    lon = dash["ricerche"][1]
    assert lon["n"] == 72 and lon["minimo"] <= 14.01 and lon["copertura_google"][1] == 128
    righe = (dati / "storico.csv").read_text().strip().splitlines()
    assert len(righe) == 1 + 72 * 3
    print("\n\n=== Esempi di messaggi ===\n")
    for h in (0, 2, 25, 50):
        for m in per_ora[h]:
            print(f"[giro {h}]\n{m}\n")


def test_errore_config_avvisa_una_volta(cartella):
    ricevuti = []
    tg = Telegram(None, None, invio=ricevuti.append)
    (cartella / "config.yaml").write_text("ricerche:\n  - nome: X\n    partenze: [VCE]\n")
    ora = datetime(2026, 12, 20, 10, 17, tzinfo=timezone.utc)
    assert esegui(cartella, ora, fonti={}, telegram=tg, attesa=False) == 1
    assert esegui(cartella, ora + timedelta(hours=1), fonti={}, telegram=tg, attesa=False) == 1
    assert len(ricevuti) == 1 and "errore in config.yaml" in ricevuti[0]
    shutil.copy(ESEMPIO, cartella / "config.yaml")
    esegui(cartella, ora + timedelta(hours=2), fonti={}, telegram=tg, attesa=False)
    assert any("di nuovo corretto" in m for m in ricevuti)


def test_invio_fallito_ritenta(cartella):
    stato_sim = {"h": 0}
    fonti = {"ryanair": RyanairFinta(stato_sim)}
    falliti = Telegram(None, None)
    falliti._invio = None
    falliti.token, falliti.chat_id = "x", "y"
    falliti._post = lambda testo: False
    ora = datetime(2026, 12, 20, 10, 17, tzinfo=timezone.utc)
    esegui(cartella, ora, fonti=fonti, telegram=falliti, attesa=False)
    ok = []
    esegui(cartella, ora + timedelta(hours=1), fonti=fonti,
           telegram=Telegram(None, None, invio=ok.append), attesa=False)
    assert any("Affare trovato" in m or "Ovunque" in m for m in ok)
    assert any("riepilogo" in m for m in ok)


def test_modalita_prova(cartella):
    ricevuti = []
    fonti = {"ryanair": RyanairFinta({"h": 3})}
    ora = datetime(2026, 12, 20, 2, 17, tzinfo=timezone.utc)   # di notte: niente riepilogo normale
    esegui(cartella, ora, modalita="prova", fonti=fonti,
           telegram=Telegram(None, None, invio=ricevuti.append), attesa=False)
    assert "è collegato" in ricevuti[0] and any("riepilogo" in m for m in ricevuti)


def test_dividi_messaggi_lunghi():
    testo = "\n\n".join("riga " * 100 for _ in range(30))
    parti = _dividi(testo)
    assert all(len(p) <= 3900 for p in parti) and len(parti) > 1


def test_statistiche():
    t0 = datetime(2026, 12, 1, tzinfo=timezone.utc)
    st = statistiche([(t0 + timedelta(hours=i), 50 + i % 3) for i in range(48)],
                     t0 + timedelta(hours=48), 30)
    assert st.n == 48 and st.minimo == 50 and round(st.media, 1) == 51.0
    assert st.prezzo_24h is not None


# ---------------- novità prese da AIR ----------------
from radar_voli import Impostazioni, valuta  # noqa: E402


def scrivi_config(tmp_path, ricerche_yaml, impostazioni=""):
    (tmp_path / "config.yaml").write_text(
        "impostazioni:\n  sotto_media_percento: 20\n" + impostazioni + "ricerche:\n" + ricerche_yaml,
        encoding="utf-8")
    return carica_config(tmp_path / "config.yaml")


def test_config_paesi(tmp_path):
    _, [mix, solo] = scrivi_config(tmp_path, """
  - nome: Spagna o Londra
    partenze: [VCE]
    destinazione: [Spagna, portogallo, LON]
    andata_dal: 2027-03-01
    andata_al: 2027-03-31
    notti: [2, 4]
    budget: 60
  - nome: Solo Grecia
    partenze: [TSF]
    destinazione: Grecia
    andata_dal: 2027-05-01
    andata_al: 2027-05-31
    notti: [3, 5]
    budget: 80
""")
    assert mix.paesi == ["es", "pt"] and mix.destinazioni == ["STN", "LTN", "LGW", "LHR"]
    assert mix.tipo == "paesi" and mix.per_meta
    assert "Spagna, Portogallo, LON" in mix.descrizione()
    assert solo.paesi == ["gr"] and solo.destinazioni == [] and solo.tipo == "paesi"
    with pytest.raises(ConfigError) as e:
        scrivi_config(tmp_path, """
  - nome: X
    partenze: [VCE]
    destinazione: Spagnaa
    andata: 2027-03-01
    budget: 50
""")
    assert "oppure un paese come Spagna" in str(e.value)


RISPOSTA_SPAGNA = {"fares": [
    tariffa("TSF", "VLC", "Valencia", "Valencia", "2027-03-02T20:00:00", "2027-03-06T07:10:00", 24.99, 24.99),
    tariffa("TSF", "AGP", "Malaga", "Malaga", "2027-03-09T13:05:00", "2027-03-11T17:30:00", 34.23, 25.99),
]}
for _f in RISPOSTA_SPAGNA["fares"]:
    _f["outbound"]["arrivalAirport"]["city"]["countryCode"] = "es"


def test_ryanair_paese(tmp_path):
    _, [r] = scrivi_config(tmp_path, """
  - nome: Spagna
    partenze: [TSF]
    destinazione: Spagna
    andata_dal: 2027-03-01
    andata_al: 2027-03-20
    notti: [2, 5]
    budget: 60
""")
    chiamate = []
    src = Ryanair(http_get=lambda url, p: chiamate.append(p) or RISPOSTA_SPAGNA)
    compiti = src.compiti(r, OGGI)
    assert [c.chiave for c in compiti] == ["TSF|paese:es|2027-03-01", "TSF|paese:es|2027-03-15"]
    offerte = src.esegui(r, compiti[0], OGGI)
    assert chiamate[0]["arrivalCountryCode"] == "es" and "arrivalAirportIataCode" not in chiamate[0]
    assert {o.destinazione for o in offerte} == {"VLC", "AGP"} and offerte[0].paese == "es"
    assert GoogleVoli(cerca=lambda c, r: []).compiti(r, OGGI) == []   # Google non cerca per paese


def offerta(prezzo, andata="2027-03-05T07:00", ritorno="2027-03-07T20:00", dest="STN", orig="VCE"):
    return Offerta(origine=orig, destinazione=dest, destinazione_nome=dest, citta=dest,
                   andata=andata, ritorno=ritorno, prezzo=prezzo, compagnia="Ryanair",
                   voli="FR1", scali=0, fonte="ryanair", link="https://r", link_google="https://g")


def test_media_della_tratta_e_giudizio(tmp_path):
    arc = Archivio(tmp_path / "dati")
    t0 = datetime(2026, 12, 20, 10, tzinfo=timezone.utc)
    for giorni, prezzo, andata in [(0, 60, "2027-03-05"), (1, 70, "2027-03-19"),
                                   (2, 80, "2027-02-20"), (3, 999, "2027-06-30")]:
        arc.registra_tratta(offerta(prezzo, andata=andata + "T07:00"), t0 - timedelta(days=giorni))
    media, n = arc.media_tratta(offerta(42), t0, 30)
    assert n == 3 and media == 70      # giugno è fuori da ±45 giorni
    assert arc.media_tratta(offerta(42, dest="BCN"), t0, 30) == (None, 0)
    assert arc.media_tratta(offerta(42, ritorno=None), t0, 30)[0] is None   # solo andata a parte
    arc.registra_tratta(offerta(55), t0)           # stesso giorno e settimana: resta il minimo
    assert arc.media_tratta(offerta(42), t0, 30)[0] == pytest.approx((55 + 70 + 80) / 3)
    assert [giudizio(x) for x in (40, 25, 10, 0, -20, None)] == [
        "Affare eccezionale", "Ottimo prezzo", "Sotto la media", "Nella media", "Sopra la media", None]
    arc.salva()
    righe = (tmp_path / "dati" / "tratte.csv").read_text().splitlines()
    assert righe[0] == "giorno,origine,destinazione,tipo,settimana,prezzo" and len(righe) == 5
    arc2 = Archivio(tmp_path / "dati")
    arc2.pulisci_tratte(t0, 1)
    arc2.salva()
    assert len((tmp_path / "dati" / "tratte.csv").read_text().splitlines()) == 3


def test_prezzo_sceso_e_soglie(tmp_path):
    imp, [r] = scrivi_config(tmp_path, """
  - nome: Londra
    partenze: [VCE]
    destinazione: STN
    andata_dal: 2027-03-01
    andata_al: 2027-03-31
    notti: [2, 3]
    budget: 50
""")
    st = statistiche([], datetime(2026, 12, 20, tzinfo=timezone.utc), 30)
    stato, t = {}, datetime(2026, 12, 20, 10, tzinfo=timezone.utc)
    [m] = valuta(r, [offerta(45)], st, imp, stato, t)
    assert "Affare trovato · Londra" in m and "Media della tratta non ancora disponibile" in m
    assert valuta(r, [offerta(42.5)], st, imp, stato, t + timedelta(hours=1)) == []   # solo −5,6%
    [m] = valuta(r, [offerta(39)], st, imp, stato, t + timedelta(hours=2))
    assert "Prezzo sceso · Londra" in m and "Era 45 €, ora 39 €" in m
    # fuori budget ma molto sotto la media della tratta → avviso con giudizio
    caro = offerta(70, andata="2027-03-12T07:00", ritorno="2027-03-14T20:00")
    caro.media_tratta, caro.sconto, caro.giudizio = 100, 30.0, "Ottimo prezzo"
    [m] = valuta(r, [caro], st, imp, stato, t + timedelta(hours=3))
    assert "Ottimo prezzo: 30% sotto la media della tratta (100 €)" in m and "budget" not in m
    # fuori budget e nella media → niente
    medio = offerta(70, andata="2027-03-19T07:00", ritorno="2027-03-21T20:00")
    medio.media_tratta, medio.sconto, medio.giudizio = 72, 2.8, "Nella media"
    assert valuta(r, [medio], st, imp, stato, t + timedelta(hours=4)) == []


def test_piu_di_tre_voli_un_solo_elenco(tmp_path):
    imp, [r] = scrivi_config(tmp_path, """
  - nome: Londra
    partenze: [VCE]
    destinazione: STN
    andata_dal: 2027-03-01
    andata_al: 2027-03-31
    notti: [2, 3]
    budget: 50
""")
    offerte = [offerta(30 + i, andata=f"2027-03-{5 + i:02d}T07:00",
                       ritorno=f"2027-03-{7 + i:02d}T20:00") for i in range(7)]
    offerte[3].media_tratta, offerte[3].sconto, offerte[3].giudizio = 60, 45.0, "Affare eccezionale"
    st = statistiche([], datetime(2026, 12, 20, tzinfo=timezone.utc), 30)
    [m] = valuta(r, offerte, st, imp, {}, datetime(2026, 12, 20, 10, tzinfo=timezone.utc))
    assert "7 voli da segnalare" in m and "…e altri 2" in m
    assert m.index("Affare eccezionale −45%") < m.index("30 €")   # prima i più convenienti


class SourceCapricciosa(Ryanair):
    def __init__(self, errori):
        super().__init__(http_get=self._get)
        self.errori, self.chiamate = errori, 0

    def _get(self, url, p):
        self.chiamate += 1
        if self.chiamate <= self.errori:
            raise RuntimeError("HTTP 429")
        return RISPOSTA_REALE


def test_nuovi_tentativi(cartella):
    ora = datetime(2026, 12, 20, 10, 17, tzinfo=timezone.utc)
    src = SourceCapricciosa(errori=2)
    esegui(cartella, ora, fonti={"ryanair": src}, telegram=Telegram(None, None, invio=lambda m: None),
           attesa=False)
    dash = json.loads((cartella / "dati" / "dashboard.json").read_text())
    assert dash["fonti"]["ryanair"]["errori_consecutivi"] == 0   # riuscita al 3° tentativo
    src2 = SourceCapricciosa(errori=10 ** 6)
    esegui(cartella, ora + timedelta(hours=1), fonti={"ryanair": src2},
           telegram=Telegram(None, None, invio=lambda m: None), attesa=False)
    n_compiti = sum(len(Ryanair().compiti(r, OGGI)) for r in carica_config(cartella / "config.yaml")[1])
    assert n_compiti > 3 and src2.chiamate == 3 * 3   # dopo 3 richieste fallite salta le altre
    dash = json.loads((cartella / "dati" / "dashboard.json").read_text())
    assert dash["fonti"]["ryanair"]["errori_consecutivi"] == 1


def test_offerte_nuove_e_giudizio_in_pagina(cartella):
    stato_sim = {"h": 0}
    fonti = {"ryanair": RyanairFinta(stato_sim)}
    t0 = datetime(2026, 12, 20, 10, 17, tzinfo=timezone.utc)
    for h in range(30):
        stato_sim["h"] = 0   # prezzi identici a ogni giro
        esegui(cartella, t0 + timedelta(hours=h), fonti=fonti,
               telegram=Telegram(None, None, invio=lambda m: None), attesa=False)
        if h == 0:
            primo = json.loads((cartella / "dati" / "dashboard.json").read_text())
    dopo = json.loads((cartella / "dati" / "dashboard.json").read_text())
    assert all(o["nuova"] for o in primo["ricerche"][2]["offerte"])
    assert not any(o["nuova"] for o in dopo["ricerche"][2]["offerte"])
    assert all(o["giudizio"] for o in dopo["ricerche"][2]["offerte"])   # media disponibile


# ---------------- ricerche facili da modificare ----------------
CONFIG_DUE = """
impostazioni:
  fonti: [ryanair]
ricerche:
  - nome: Londra
    partenze: [VCE]
    destinazione: STN
    andata_dal: {dal}
    andata_al: 2027-03-31
    notti: [2, 3]
    budget: 50
{altra}"""

RICERCA_ROTTA = """  - nome: Rotta
    partenze: [VCE]
    destinazione: BCN
    andata: 2027-13-45
    budget: 50
"""


def test_storico_resta_se_cambi_date(cartella):
    cfg = cartella / "config.yaml"
    cfg.write_text(CONFIG_DUE.format(dal="2027-03-01", altra=""), encoding="utf-8")
    _, [prima] = carica_config(cfg)
    fonti = {"ryanair": RyanairFinta({"h": 0})}
    tg = Telegram(None, None, invio=lambda m: None)
    t0 = datetime(2026, 12, 20, 10, 17, tzinfo=timezone.utc)
    esegui(cartella, t0, fonti=fonti, telegram=tg, attesa=False)
    cache = json.loads((cartella / "dati" / "cache.json").read_text())
    assert any("2027-03-0" in k for k in cache[prima.id])

    # cambio la finestra di partenza: stesso id, stesso storico, offerte vecchie tolte
    cfg.write_text(CONFIG_DUE.format(dal="2027-03-15", altra=""), encoding="utf-8")
    _, [dopo] = carica_config(cfg)
    assert dopo.id == prima.id and dopo.firma != prima.firma
    arc = Archivio(cartella / "dati")
    assert [r.nome for r in arc.allinea_firme([dopo])] == ["Londra"]
    assert prima.id not in arc.cache
    esegui(cartella, t0 + timedelta(hours=1), fonti=fonti, telegram=tg, attesa=False)
    dash = json.loads((cartella / "dati" / "dashboard.json").read_text())
    assert dash["ricerche"][0]["n"] == 2
    assert all(o["andata"] >= "2027-03-15" for o in dash["ricerche"][0]["offerte"])

    # cambiando il nome (maiuscole e spazi a parte) lo storico riparte
    assert id_ricerca("Londra") == id_ricerca("  londra ") != id_ricerca("Londra marzo")


def test_ricerca_sbagliata_salta_solo_quella(cartella):
    cfg = cartella / "config.yaml"
    cfg.write_text(CONFIG_DUE.format(dal="2027-03-01", altra=RICERCA_ROTTA), encoding="utf-8")
    with pytest.raises(ConfigError):
        carica_config(cfg)            # senza lista dei problemi resta severo
    problemi = []
    _, ricerche = carica_config(cfg, problemi)
    assert [r.nome for r in ricerche] == ["Londra"] and "Rotta" in problemi[0]

    ricevuti = []
    tg = Telegram(None, None, invio=ricevuti.append)
    fonti = {"ryanair": RyanairFinta({"h": 0})}
    t0 = datetime(2026, 12, 20, 10, 17, tzinfo=timezone.utc)
    assert esegui(cartella, t0, fonti=fonti, telegram=tg, attesa=False) == 0
    avvisi = [m for m in ricevuti if "qualcosa da correggere" in m]
    assert len(avvisi) == 1 and "Rotta" in avvisi[0]
    assert any("Londra" in m for m in ricevuti if m not in avvisi)   # le altre continuano
    dash = json.loads((cartella / "dati" / "dashboard.json").read_text())
    assert "Rotta" in dash["problemi_config"][0]

    ricevuti.clear()
    esegui(cartella, t0 + timedelta(hours=1), fonti=fonti, telegram=tg, attesa=False)
    assert not any("qualcosa da correggere" in m for m in ricevuti)   # non lo ripete
    esegui(cartella, t0 + timedelta(hours=25), fonti=fonti, telegram=tg, attesa=False)
    assert any("qualcosa da correggere" in m for m in ricevuti)       # dopo 24 ore sì

    ricevuti.clear()
    cfg.write_text(CONFIG_DUE.format(dal="2027-03-01", altra=""), encoding="utf-8")
    esegui(cartella, t0 + timedelta(hours=26), fonti=fonti, telegram=tg, attesa=False)
    assert any("di nuovo tutto corretto" in m for m in ricevuti)
    dash = json.loads((cartella / "dati" / "dashboard.json").read_text())
    assert dash["problemi_config"] == []


def test_impostazioni_sbagliate_usano_i_predefiniti(tmp_path):
    (tmp_path / "config.yaml").write_text("""
impostazioni:
  ora_riepilogo: 31
  giorni_media: tanti
  fonti: [ryanair, gogle]
ricerche:
  - nome: A
    partenze: [VCE]
    destinazione: BCN
    andata: 2027-04-30
    budget: 50
  - nome: a
    partenze: [TSF]
    destinazione: BCN
    andata: 2027-04-30
    budget: 50
""", encoding="utf-8")
    problemi = []
    imp, ricerche = carica_config(tmp_path / "config.yaml", problemi)
    assert imp.ora_riepilogo == 8 and imp.giorni_media == 30 and imp.fonti == ("ryanair",)
    assert len(ricerche) == 1                       # «a» ha lo stesso nome di «A»
    testo = "\n".join(problemi)
    assert "ora_riepilogo" in testo and "giorni_media" in testo and "gogle" in testo
    assert "stesso nome" not in testo and "c'è già un'altra ricerca" in testo


def test_config_senza_sezioni_o_fermo_in_pagina(cartella):
    (cartella / "config.yaml").write_text("- nome: X\n", encoding="utf-8")
    with pytest.raises(ConfigError) as e:
        carica_config(cartella / "config.yaml", [])
    assert "ricerche:" in str(e.value)
    ora = datetime(2026, 12, 20, 10, 17, tzinfo=timezone.utc)
    assert esegui(cartella, ora, fonti={}, telegram=Telegram(None, None, invio=lambda m: None),
                  attesa=False) == 1
    dash = json.loads((cartella / "dati" / "dashboard.json").read_text())
    assert "ricerche:" in dash["errore_config"] and dash["ricerche"] == []


def test_ryanair_prezzo_a_persona(tmp_path):
    # Con 2 adulti il fare finder dà il totale (verificato dal vivo il 20/12/2026)
    _, [r] = scrivi_config(tmp_path, """
  - nome: Due persone
    partenze: [VCE]
    destinazione: LTN
    andata_dal: 2027-03-01
    andata_al: 2027-03-14
    notti: [2, 3]
    budget: 50
    passeggeri: 2
""")
    totale = {"fares": [tariffa("VCE", "LTN", "Londra (Luton)", "Londra", "2027-03-04T19:35:00",
                                "2027-03-06T11:00:00", 43.08, 44.70)]}
    [o] = Ryanair(http_get=lambda url, p: totale).interpreta(totale, r)
    assert o.prezzo == 43.89 and "adults=2" in o.link


# ---------------- Wizz Air ----------------
def stazione(iata, nome, paese, collegamenti=(), finta=False):
    return {"iata": iata, "shortName": nome, "countryCode": paese, "currencyCode": "EUR",
            "isFakeStation": finta,
            "connections": [{"iata": c, "isDirectFlight": c != "ZZZ", "isConnected": c == "ZZZ"}
                            for c in collegamenti]}


MAPPA_WIZZ = {"cities": [
    stazione("VCE", "Venezia", "IT", ["BCN", "BUD", "CAG", "LTN", "LON", "ZZZ"]),
    stazione("TSF", "Treviso", "IT", ["TIA"]),
    stazione("BCN", "Barcellona", "ES"), stazione("BUD", "Budapest", "HU"),
    stazione("CAG", "Cagliari", "IT"), stazione("LTN", "Londra Luton", "GB"),
    stazione("TIA", "Tirana", "AL"), stazione("LON", "Londra", "GB", finta=True),
    stazione("ZZZ", "Con scalo", "XX"),
]}


class WizzFinta:
    """Risponde come le API di Wizz Air: andata e ritorno separati, prezzo per giorno."""

    def __init__(self, mappa_ko=False, stato_orari=200):
        self.richieste = []
        self.mappa_ko = mappa_ko
        self.stato_orari = stato_orari

    def __call__(self, metodo, url, corpo=None):
        if metodo == "GET" and "asset/map" not in url:
            return 200, '<script src="https://be.wizzair.com/30.1.0/Api/x.js"></script>'
        if "asset/map" in url:
            assert "/30.1.0/" in url
            return (503, "") if self.mappa_ko else (200, json.dumps(MAPPA_WIZZ))
        self.richieste.append(corpo)
        if self.stato_orari != 200:
            return self.stato_orari, "{}"
        risposta = {}
        for chiave, tratta, base, mod in (("outboundFlights", corpo["flightList"][0], 20, 7),
                                          ("returnFlights", (corpo["flightList"] + [None])[1], 15, 5)):
            giorni = []
            if tratta:
                g = date.fromisoformat(tratta["from"])
                while g <= date.fromisoformat(tratta["to"]):
                    if g.weekday() in (0, 2, 4, 5):   # lun, mer, ven, sab
                        orari = [f"{g}T07:00:00"] + ([f"{g}T18:00:00"] if g.weekday() == 5 else [])
                        if chiave == "returnFlights":
                            orari = [f"{g}T21:00:00"]
                        prezzo = {"amount": base + g.day % mod, "currencyCode": "EUR"}
                        tipo = "price"
                        if chiave == "outboundFlights" and str(g) == "2027-03-05":
                            prezzo, tipo = {"amount": 0, "currencyCode": "EUR"}, "checkPrice"
                        if chiave == "outboundFlights" and str(g) == "2027-03-12":
                            prezzo = {"amount": 9000, "currencyCode": "HUF"}
                        giorni.append({"departureStation": tratta["departureStation"],
                                       "arrivalStation": tratta["arrivalStation"],
                                       "departureDate": f"{g}T00:00:00", "price": prezzo,
                                       "priceType": tipo, "departureDates": orari})
                    g += timedelta(days=1)
            risposta[chiave] = giorni
        return 200, json.dumps(risposta)


def test_wizzair_rotte_e_richieste():
    _, (bcn, lon, ovunque) = carica_config(ESEMPIO)
    finta = WizzFinta()
    w = WizzAir(chiedi=finta)
    assert w.base() == "https://be.wizzair.com/30.1.0/Api"     # versione letta dal sito
    # niente stazioni finte (LON), voli con scalo (ZZZ) o mete escluse (CAG)
    assert w.mete(ovunque, "VCE") == ["BCN", "BUD", "LTN"] and w.mete(ovunque, "TSF") == ["TIA"]
    assert w.mete(lon, "VCE") == ["LTN"] and w.mete(lon, "TSF") == []
    assert w.mete(dataclasses.replace(ovunque, destinazioni=[], paesi=["es"]), "VCE") == ["BCN"]
    assert [c.chiave for c in w.compiti(bcn, OGGI)] == ["VCE|BCN|2027-04-30"]
    compiti = w.compiti(ovunque, OGGI)
    assert len(w.finestre(ovunque, OGGI)) == 3 and len(compiti) == 3 * 4
    for c in compiti:   # andata e ritorno stanno sempre in 42 giorni
        w.esegui(ovunque, c, OGGI)
    for corpo in finta.richieste:
        assert corpo["adultCount"] == 1 and len(corpo["flightList"]) == 2
        for tratta in corpo["flightList"]:
            giorni = (date.fromisoformat(tratta["to"]) - date.fromisoformat(tratta["from"])).days + 1
            assert giorni <= 42


def test_wizzair_unisce_andata_e_ritorno():
    _, (bcn, lon, _) = carica_config(ESEMPIO)
    w = WizzAir(chiedi=WizzFinta())
    [c] = w.compiti(lon, OGGI)   # VCE→LTN, ven/sab di marzo, 2–3 notti
    offerte = w.esegui(lon, c, OGGI)
    # una combinazione per settimana di partenza, la più economica; il 5 marzo
    # (prezzo non pubblicato) e il 12 marzo (fiorini) non contano
    assert [(o.andata, o.ritorno, o.prezzo) for o in offerte] == [
        ("2027-03-06", "2027-03-08T21:00", 44.0),          # sabato: due voli, solo la data
        ("2027-03-13", "2027-03-15T21:00", 41.0),
        ("2027-03-19T07:00", "2027-03-22T21:00", 42.0),
        ("2027-03-26T07:00", "2027-03-29T21:00", 44.0)]
    o = offerte[0]
    assert o.compagnia == "Wizz Air" and o.fonte == "wizzair" and o.paese == "gb"
    assert o.citta == "Londra Luton" and o.scali == 0
    assert o.link == ("https://www.wizzair.com/it-it/booking/select-flight/"
                      "VCE/LTN/2027-03-06/2027-03-08/1/0/0/null")
    # data precisa: solo quella combinazione; prezzo già a persona con 2 adulti
    due = dataclasses.replace(bcn, passeggeri=2)
    [c] = w.compiti(due, OGGI)
    [o] = w.esegui(due, c, OGGI)
    assert (o.andata, o.ritorno, o.prezzo) == ("2027-04-30T07:00", "2027-05-03T21:00", 40.0)
    assert w._chiedi.richieste[-1]["adultCount"] == 2 and "/2/0/0/null" in o.link
    # tratta non servita (400) = nessun prezzo; troppe richieste (429) = guasto
    assert WizzAir(chiedi=WizzFinta(stato_orari=400)).esegui(lon, c, OGGI) == []
    with pytest.raises(FonteErrore):
        WizzAir(chiedi=WizzFinta(stato_orari=429)).esegui(lon, c, OGGI)


def test_wizzair_nel_giro(cartella, capsys):
    tg = Telegram(None, None, invio=lambda m: None)
    ora = datetime(2026, 12, 20, 10, 17, tzinfo=timezone.utc)
    assert esegui(cartella, ora, fonti={"wizzair": WizzAir(chiedi=WizzFinta())}, telegram=tg,
                  attesa=False) == 0
    assert "Wizz Air: 14 richieste riuscite, 0 fallite" in capsys.readouterr().out
    dash = json.loads((cartella / "dati" / "dashboard.json").read_text())
    assert dash["fonti"]["wizzair"]["errori_consecutivi"] == 0
    lon = dash["ricerche"][1]
    assert lon["attuale"]["prezzo"] == 41.0 and lon["attuale"]["fonte"] == "wizzair"
    # mappa delle rotte non disponibile: Wizz Air salta il giro, il radar continua
    assert esegui(cartella, ora + timedelta(hours=1),
                  fonti={"wizzair": WizzAir(chiedi=WizzFinta(mappa_ko=True))}, telegram=tg,
                  attesa=False) == 0
    assert "rotte non disponibili" in capsys.readouterr().out
    dash = json.loads((cartella / "dati" / "dashboard.json").read_text())
    assert dash["fonti"]["wizzair"]["errori_consecutivi"] == 1
    assert dash["ricerche"][1]["attuale"]["prezzo"] == 41.0   # i prezzi letti restano validi


# ---------------- fasce orarie ----------------
from radar_voli import _date_brevi, fmt_fascia, nella_fascia  # noqa: E402

FASCE = """
  - nome: Barcellona weekend
    partenze: [VCE]
    destinazione: BCN
    andata_dal: 2027-04-01
    andata_al: 2027-05-31
    notti: [2, 3]
    budget: 70
    orari_andata: {andata}
    orari_ritorno: {ritorno}
"""


def test_fasce_orarie_lettura(tmp_path):
    _, [r] = scrivi_config(tmp_path, FASCE.format(andata="5-15", ritorno="15-24"))
    assert r.orari_andata == ("05:00", "15:00") and r.orari_ritorno == ("15:00", "23:59")
    assert "andata 5–15 · ritorno 15–24" in r.descrizione()
    _, [r2] = scrivi_config(tmp_path, FASCE.format(andata='"5:30 - 15"', ritorno="[14, 24]"))
    assert r2.orari_andata == ("05:30", "15:00") and r2.orari_ritorno == ("14:00", "23:59")
    assert fmt_fascia(r2.orari_andata) == "5:30–15"
    # aggiungere le fasce cambia la firma (via le offerte salvate), non l'id (lo storico resta)
    _, [senza] = scrivi_config(tmp_path, FASCE.split("    orari_andata")[0])
    assert senza.id == r.id and senza.firma != r.firma and senza.orari_andata is None
    for sbagliata in ("15-5", "mattina", "25-26", "5"):
        with pytest.raises(ConfigError) as e:
            scrivi_config(tmp_path, FASCE.format(andata=sbagliata, ritorno="15-24"))
        assert "orari_andata" in str(e.value) and "5-15" in str(e.value)
    with pytest.raises(ConfigError) as e:
        scrivi_config(tmp_path, """
  - nome: Solo andata
    partenze: [VCE]
    destinazione: BCN
    andata: 2027-04-16
    budget: 50
    orari_ritorno: 15-24
""")
    assert "serve solo se c'è il ritorno" in str(e.value)


def test_fasce_orarie_ryanair_e_wizzair():
    _, (_, lon, _) = carica_config(ESEMPIO)
    src = Ryanair(http_get=lambda url, p: RISPOSTA_REALE)
    c = src.compiti(lon, OGGI)[0]
    _, p = src.parametri(lon, c, OGGI)
    assert (p["outboundDepartureTimeFrom"], p["outboundDepartureTimeTo"]) == ("00:00", "23:59")
    fasce = dataclasses.replace(lon, orari_andata=("05:00", "15:00"),
                                orari_ritorno=("15:00", "23:59"))
    _, p = src.parametri(fasce, c, OGGI)
    assert (p["outboundDepartureTimeFrom"], p["outboundDepartureTimeTo"],
            p["inboundDepartureTimeFrom"], p["inboundDepartureTimeTo"]) == \
        ("05:00", "15:00", "15:00", "23:59")
    # Wizz Air: il sabato ci sono voli alle 7 e alle 18 e il prezzo è il più basso
    # del giorno, senza sapere di quale volo: quei giorni si scartano
    w = WizzAir(chiedi=WizzFinta())
    [c] = w.compiti(fasce, OGGI)
    assert [(o.andata, o.ritorno, o.prezzo) for o in w.esegui(fasce, c, OGGI)] == [
        ("2027-03-19T07:00", "2027-03-22T21:00", 42.0),
        ("2027-03-26T07:00", "2027-03-29T21:00", 44.0)]
    mattina = dataclasses.replace(fasce, orari_ritorno=("05:00", "15:00"))
    assert w.esegui(mattina, c, OGGI) == []   # i ritorni partono tutti alle 21


def test_fasce_orarie_offerte_salvate_e_testi(tmp_path):
    _, [r] = scrivi_config(tmp_path, FASCE.format(andata="5-15", ritorno="15-24"))
    arc = Archivio(tmp_path / "dati")
    ora = datetime(2026, 12, 30, 18, 0, tzinfo=timezone.utc)
    sera = offerta(60.68, "2027-05-01T20:10", "2027-05-04T17:50", dest="BCN")
    mattina = offerta(65.98, "2027-04-08T06:15", "2027-04-10T22:40", dest="BCN")
    presto = offerta(50.0, "2027-04-15T06:15", "2027-04-18T09:20", dest="BCN")
    senza_ora = offerta(55.0, "2027-04-22", "2027-04-25T21:00", dest="BCN")
    arc.aggiorna(r.id, "ryanair", "c1", [sera, mattina, presto, senza_ora], ora)
    # fuori fascia: partenza alle 20:10, ritorno alle 9:20; senza orario si tiene
    assert [o.prezzo for o in arc.offerte(r, ora)] == [55.0, 65.98]
    assert nella_fascia("2027-04-22", ("05:00", "15:00"))
    assert not nella_fascia("2027-05-01T20:10", ("05:00", "15:00"))
    # negli elenchi e nel riepilogo ora si vede anche l'orario
    assert _date_brevi(mattina) == "gio 8 apr 06:15 → sab 10 apr 22:40"
    assert _date_brevi(senza_ora) == "gio 22 apr → dom 25 apr 21:00"
