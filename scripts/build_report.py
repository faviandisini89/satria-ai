"""Regenerate data/analysis_results.json and the clean flagged CSV from the raw panel file."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.config import load_settings  # noqa: E402
from app.pipeline import run  # noqa: E402

if __name__ == "__main__":
    settings = load_settings()
    out = ROOT / "data"
    run(str(settings.data_path), str(out))
    print(f"Wrote {out / 'analysis_results.json'} and {out / 'Data_Lomba_3_clean_flagged.csv'}")
