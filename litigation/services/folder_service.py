"""
Manages the client folder structure on the filesystem.

Structure:
  clients/
  └── [ClientName]_[PAN]/
      └── AY_YYYY-YY/
          ├── notices/
          ├── orders/
          ├── responses/
          └── references/
"""

import re
from pathlib import Path
from litigation import config


def _safe_name(name: str) -> str:
    """Remove characters unsafe for folder names."""
    return re.sub(r'[\\/:*?"<>|]', "_", name).strip()


def get_client_folder(name: str, pan: str) -> Path:
    folder_name = f"{_safe_name(name)}_{pan.upper()}"
    return config.CLIENTS_DIR / folder_name


def get_ay_folder(client_folder: Path, assessment_year: str) -> Path:
    return client_folder / assessment_year


def get_notice_folder(client_folder: Path, assessment_year: str) -> Path:
    return get_ay_folder(client_folder, assessment_year) / "notices"


def get_order_folder(client_folder: Path, assessment_year: str) -> Path:
    return get_ay_folder(client_folder, assessment_year) / "orders"


def get_response_folder(client_folder: Path, assessment_year: str) -> Path:
    return get_ay_folder(client_folder, assessment_year) / "responses"


def get_reference_folder(client_folder: Path, assessment_year: str) -> Path:
    return get_ay_folder(client_folder, assessment_year) / "references"


def create_client_folders(name: str, pan: str) -> Path:
    """Create the full folder tree for a new client. Returns the client root path."""
    client_folder = get_client_folder(name, pan)
    # Create base AY folder for current AY plus common subfolders
    for ay in [config.current_ay()]:
        for subfolder in ["notices", "orders", "responses", "references"]:
            (client_folder / ay / subfolder).mkdir(parents=True, exist_ok=True)
    return client_folder


def ensure_ay_folders(client_folder: Path, assessment_year: str) -> None:
    """Ensure all subfolders exist for a given AY (called when a new notice is downloaded)."""
    for subfolder in ["notices", "orders", "responses", "references"]:
        (client_folder / assessment_year / subfolder).mkdir(parents=True, exist_ok=True)


def list_assessment_years(client_folder: Path) -> list[str]:
    """Return sorted list of AY folder names for a client."""
    if not client_folder.exists():
        return []
    return sorted(
        [p.name for p in client_folder.iterdir() if p.is_dir() and p.name.startswith("AY_")],
        reverse=True,
    )
