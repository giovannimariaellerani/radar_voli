"""Invio dei messaggi su Telegram."""

from __future__ import annotations

import os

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
