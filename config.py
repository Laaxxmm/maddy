import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).parent


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "combined-tool-secret-change-in-production")

    # Default database (users/auth)
    SQLALCHEMY_DATABASE_URI = f"sqlite:///{BASE_DIR / 'instance' / 'users.db'}"

    # Per-app databases
    SQLALCHEMY_BINDS = {
        "litigation": f"sqlite:///{BASE_DIR / 'instance' / 'litigation.db'}",
        "vcfo": f"sqlite:///{BASE_DIR / 'instance' / 'vcfo.db'}",
        "nobrokerhood": f"sqlite:///{BASE_DIR / 'instance' / 'nobrokerhood.db'}",
    }

    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # Upload / file limits
    UPLOAD_FOLDER = str(BASE_DIR / "data" / "uploads")
    MAX_CONTENT_LENGTH = 50 * 1024 * 1024  # 50 MB

    # ── Litigation-specific config ──
    CLIENTS_DIR = BASE_DIR / "data" / "clients"
    ENCRYPTION_DIR = BASE_DIR / "data" / "encryption"
    PLAYWRIGHT_PROFILES_DIR = BASE_DIR / "data" / "playwright_profiles"
    LOGS_DIR = BASE_DIR / "data" / "logs"
    PROMPTS_DIR = BASE_DIR / "litigation" / "services" / "prompts"
    VIDUR_PROMPTS_DIR = BASE_DIR / "litigation" / "services" / "vidur_prompts"

    # AI Provider: "gemini" or "claude"
    AI_PROVIDER = os.getenv("AI_PROVIDER", "gemini").lower()

    # Anthropic (Claude)
    ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
    CLAUDE_MODEL = "claude-sonnet-4-6"

    # Google Gemini
    GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
    GEMINI_MODEL = "gemini-2.5-flash"

    # NoBrokerHood uploads
    NBH_UPLOAD_DIR = str(BASE_DIR / "data" / "nbh_uploads")

    # Fernet key file
    MASTER_KEY_PATH = BASE_DIR / "data" / "encryption" / "master.key"

    # IndianKanoon
    INDIANKANOON_BASE_URL = "https://indiankanoon.org"

    # Tesseract
    TESSERACT_CMD = r"C:\Program Files\Tesseract-OCR\tesseract.exe"


# Ensure critical directories exist
for _d in [Config.CLIENTS_DIR, Config.ENCRYPTION_DIR, Config.PLAYWRIGHT_PROFILES_DIR,
           Config.LOGS_DIR, Path(Config.UPLOAD_FOLDER), Path(Config.NBH_UPLOAD_DIR)]:
    _d.mkdir(parents=True, exist_ok=True)

Path(BASE_DIR / "instance").mkdir(parents=True, exist_ok=True)


def current_ay() -> str:
    """Return the current assessment year string e.g. 'AY_2024-25'."""
    import datetime
    now = datetime.date.today()
    if now.month >= 4:
        return f"AY_{now.year}-{str(now.year + 1)[-2:]}"
    return f"AY_{now.year - 1}-{str(now.year)[-2:]}"
