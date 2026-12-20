import os
import sys
from datetime import datetime, timezone
from pathlib import Path

from .radar import esegui


def main() -> None:
    radice = Path(os.environ.get("RADAR_CARTELLA", "."))
    modalita = (os.environ.get("MODALITA") or "normale").strip().lower()
    sys.exit(esegui(radice, datetime.now(timezone.utc), modalita))


if __name__ == "__main__":
    main()
