"""Prova: Google Voli con un browser automatico (Chromium).

Compila il modulo di Google Voli come farebbe una persona, preme Cerca e
legge i prezzi. Stampa cosa succede, senza salvare niente.
"""
import re
import sys
import time

from playwright.sync_api import sync_playwright

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/143.0.0.0 Safari/537.36")
RICERCHE = [("VCE", "BCN", "30/04/2027", "03/05/2027"),
            ("TSF", "BCN", "18/03/2027", "21/03/2027")]


def cerca(pagina, da, a, andata, ritorno):
    risposte = []

    def ascolta(r):
        if "GetShoppingResults" in r.url:
            try:
                risposte.append(r.text())
            except Exception as e:  # noqa: BLE001
                risposte.append(f"(illeggibile: {e})")

    pagina.on("response", ascolta)
    t0 = time.time()
    pagina.goto("https://www.google.com/travel/flights?hl=it&curr=EUR",
                wait_until="domcontentloaded", timeout=60000)
    if "consent." in pagina.url or "/sorry/" in pagina.url:
        print("   pagina di blocco o consenso:", pagina.url[:120])
        for testo in ("Rifiuta tutto", "Accetta tutto"):
            pulsante = pagina.locator("button:visible", has_text=testo)
            if pulsante.count():
                pulsante.first.click()
                pagina.wait_for_load_state("domcontentloaded")
                break

    def aeroporto(segnaposto, codice):
        pagina.locator(f'input[aria-label*="{segnaposto}"]').first.click()
        pagina.keyboard.press("Control+A")
        pagina.keyboard.type(codice, delay=50)
        opzione = pagina.locator(f'li[role="option"][data-code="{codice}"]').first
        opzione.wait_for(timeout=10000)
        opzione.click()
        pagina.wait_for_timeout(400)

    def data(etichetta, valore):
        campo = pagina.locator(f'[role="dialog"] input[aria-label="{etichetta}"]').first
        campo.click()
        pagina.keyboard.press("Control+A")
        pagina.keyboard.type(valore, delay=40)
        pagina.keyboard.press("Enter")
        pagina.wait_for_timeout(600)

    aeroporto("partire", da)
    aeroporto("andare", a)
    pagina.locator('input[aria-label="Partenza"]').first.click()
    pagina.wait_for_timeout(1000)
    data("Partenza", andata)
    data("Ritorno", ritorno)
    pagina.locator("button:visible", has_text=re.compile(r"^\s*Fine\s*$")).last.click(timeout=5000)
    pagina.wait_for_timeout(600)
    pagina.locator("button:visible", has_text=re.compile(r"^\s*Cerca\s*$")).first.click(timeout=5000)
    try:
        pagina.wait_for_function(
            "() => [...document.querySelectorAll('[aria-label]')]"
            ".some(e => /euro/i.test(e.getAttribute('aria-label')))", timeout=30000)
    except Exception:  # noqa: BLE001
        pass
    etichette = pagina.eval_on_selector_all(
        "[aria-label]", "els => els.map(e => e.getAttribute('aria-label'))"
        ".filter(a => /euro/i.test(a))")
    print(f"   {da}→{a} {andata}-{ritorno}: {len(etichette)} prezzi in "
          f"{time.time() - t0:.0f} s · {pagina.url[:70]}")
    for e in etichette[:3]:
        print("     ·", e[:260])
    for r in risposte[:2]:
        esito = "ERRORE di Google" if "ErrorResponse" in r else "dati"
        print(f"   risposta GetShoppingResults: {len(r)} caratteri ({esito})")
    pagina.remove_listener("response", ascolta)
    return len(etichette)


def main():
    trovati = 0
    with sync_playwright() as p:
        browser = p.chromium.launch()
        contesto = browser.new_context(user_agent=UA, locale="it-IT",
                                       timezone_id="Europe/Rome",
                                       viewport={"width": 1280, "height": 900})
        pagina = contesto.new_page()
        for ricerca in RICERCHE:
            try:
                trovati += cerca(pagina, *ricerca)
            except Exception as e:  # noqa: BLE001
                print("   errore:", str(e).splitlines()[0][:200])
                pagina.screenshot(path="errore.png")
        browser.close()
    print("ESITO:", "Google Voli risponde con i prezzi" if trovati else "nessun prezzo")
    return 0 if trovati else 1


if __name__ == "__main__":
    sys.exit(main())
