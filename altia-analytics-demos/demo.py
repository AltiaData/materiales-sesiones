"""Entry point without installing the package; optional cloud drivers still required."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent/"src"))
from liquidity_demo.cli import main
if __name__=="__main__":sys.exit(main())
