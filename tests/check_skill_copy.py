"""skills/pm-omnimetric/SKILL.md (for skill directories that scan the repo) must match the packaged copy."""
import pathlib, sys
root = pathlib.Path(__file__).resolve().parents[1]
a = (root / "skills" / "pm-omnimetric" / "SKILL.md").read_bytes()
b = (root / "src" / "omnimetric" / "assets" / "SKILL.md").read_bytes()
print("SKILL.md copies match" if a == b else "SKILL.md copies differ: copy src/omnimetric/assets/SKILL.md to skills/pm-omnimetric/")
sys.exit(0 if a == b else 1)
