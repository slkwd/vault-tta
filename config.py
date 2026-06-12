# /opt/vault-tta/config.py

import os
import sys
from dotenv import load_dotenv

# --------------------------------------------------
# Paths
# --------------------------------------------------
if getattr(sys, "frozen", False):
    # eseguibile PyInstaller: il default .env è impacchettato dentro il binario
    BASE_DIR = sys._MEIPASS
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ENV_PATH = os.path.join(BASE_DIR, "config", ".env")

# override utente (utile per la app distribuita, dove ENV_PATH è in sola lettura)
USER_ENV_PATH = os.path.expanduser("~/Library/Application Support/Vault-TTA/.env")

# --------------------------------------------------
# Internal state
# --------------------------------------------------
_loaded = False

# --------------------------------------------------
# Loader
# --------------------------------------------------
def load():
    global _loaded

    if os.path.exists(ENV_PATH):
        load_dotenv(ENV_PATH, override=True)

    if os.path.exists(USER_ENV_PATH):
        load_dotenv(USER_ENV_PATH, override=True)

    _loaded = True
    _apply()


def reload():
    load()


# --------------------------------------------------
# Apply values (with defaults)
# --------------------------------------------------
def _apply():
    global TTA_API_URL
    global TTA_RESPONSE_URL
    global TTA_SEARCH_MAX_RESULTS
    global TTA_SEARCH_SORT
    global TTA_AUTO_CONNECT
    global TTA_RECONNECT

    # --- Core ---
    TTA_API_URL = os.getenv(
        "TTA_API_URL",
        "https://ttadev.org/w/api.php"
    )

    TTA_RESPONSE_URL = os.getenv(
        "TTA_RESPONSE_URL",
        "http://127.0.0.1:3003"
    )

    # --- Search defaults ---
    TTA_SEARCH_MAX_RESULTS = int(
        os.getenv("TTA_SEARCH_MAX_RESULTS", "20")
    )

    TTA_SEARCH_SORT = os.getenv(
        "TTA_SEARCH_SORT",
        "RELEVANCE"
    )

    # --- Session ---
    TTA_AUTO_CONNECT = bool(
        int(os.getenv("TTA_AUTO_CONNECT", "1"))
    )

    TTA_RECONNECT = bool(
        int(os.getenv("TTA_RECONNECT", "1"))
    )


# --------------------------------------------------
# Auto-load on import
# --------------------------------------------------
if not _loaded:
    load()
