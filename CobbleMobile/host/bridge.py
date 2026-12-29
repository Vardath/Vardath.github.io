"""CI import of the actual packaged Cobble mobile transport."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'DeepThorT-Triad'))
from deepthort_local.mobile_transport import *
