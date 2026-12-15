# Contributing

Thank you for helping. For now we take **issues only**, not pull requests, so that every change to how results are measured goes through our calibration set first.

- **A result looks wrong?** Open an issue with the "Result looks wrong" form. Please give the file formats, the output of `omnimetric --version`, and the reproducibility fingerprint (`OMF-…`) from the report. If you can share the two files, attach them or link to them; if you cannot, the fingerprint and `report.json` already help a lot.
- **A file format you need?** Use the "File format request" form.
- **Security problems:** see [SECURITY.md](SECURITY.md) — email, not a public issue.

We aim to reply within 5 business days. When a report turns out to be wrong, we reproduce it, check it against the calibration set, answer in the issue and, if needed, release a fixed version (listed in [CHANGELOG.md](CHANGELOG.md)).
