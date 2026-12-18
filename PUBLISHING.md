# Publishing checklist for OpenPyCR macOS support

1. Fork https://github.com/silpol/OpenPyCR on GitHub.
2. Clone the fork, replace `openpycr.py`, `openpcrlib.py`, and
   `PCRCompiler.py` with the modified versions in this folder.
3. Add the AGPL v3 full text as `LICENSE`
   (https://www.gnu.org/licenses/agpl-3.0.txt).
4. Merge `README-macOS.md` into the top of `README.md`, keeping the original
   author credit: "by Cathal Garvey, copyright 2013, licensed under the GNU
   Affero GPL v3 or later."
5. Fill in the tested environment: macOS version, Python version, and whether
   sending/monitoring was confirmed on a real OpenPCR.
6. Commit with a message such as "Add macOS support".
7. Push, then optionally open a pull request to silpol/OpenPyCR.
