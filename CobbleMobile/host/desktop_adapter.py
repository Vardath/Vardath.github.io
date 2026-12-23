"""Legacy import retained only for tests/tools; actual integration is in Cobble."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'DeepThorT-Triad'))
from deepthort_local.mobile_controller import setup as open_dialog
