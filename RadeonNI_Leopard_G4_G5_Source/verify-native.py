#!/usr/bin/env python3
"""Read-only native driver audit; accepts the extracted native-artifacts directory."""
import argparse
import json
from pathlib import Path
from package import check_native

p = argparse.ArgumentParser(description=__doc__)
p.add_argument("native", type=Path)
a = p.parse_args()
print(json.dumps(check_native(a.native), indent=2))
print("Native input passes packaging preflight. This does not establish runtime compatibility or acceleration.")
