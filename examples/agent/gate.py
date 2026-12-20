"""Exit gate for an AI agent or a CI step: compare original and converted file,
print the short verdict JSON (schema/verdict.schema.json) and exit 0 only on pass.
  python examples/agent/gate.py original.step converted.glb [--allow-review]
Same as the built-in command `omnimetric gate` (0.2.2+), kept for older scripts.
Exit codes: 0 = pass (or review with --allow-review) · 1 = review or fail · 2 = could not measure (bad arguments, unreadable file)."""
import sys
from omnimetric.gate import main

if __name__ == '__main__':
    if len([a for a in sys.argv[1:] if not a.startswith('--')]) != 2:
        print(__doc__.strip(), file=sys.stderr); sys.exit(2)
    sys.exit(main(sys.argv[1:]))
