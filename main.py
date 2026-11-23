"""Buildozer entry point; the Android package includes the shared desktop core."""
from pathlib import Path
import sys

APP_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(APP_ROOT / "src"))
sys.path.insert(0, str(APP_ROOT / "mobile"))

from mobile.main import GedeNazMobileApp


if __name__ == "__main__":
    GedeNazMobileApp().run()
