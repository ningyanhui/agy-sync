# Contributing to `agy-sync`

Contributions are welcome!

## Development Setup
1. Clone the repository:
   ```bash
   git clone https://github.com/ningyanhui/agy-sync.git
   cd agy-sync
   ```
2. `agy-sync` uses **zero external runtime dependencies** (pure Python 3 stdlib + Node.js built-ins).
3. Run the full test suite (uses isolated temporary directories and never modifies `~/.gemini`):
   ```bash
   python -m unittest discover -s tests -v
   ```
4. Check JavaScript syntax:
   ```bash
   node --check scripts/run-python.mjs
   node --check sidecars/sync-panel/main.mjs
   node --check sidecars/sync-panel/app.js
   ```
5. Install your local build into Antigravity:
   - Windows: `powershell -ExecutionPolicy Bypass -File .\install.ps1`
   - macOS / Linux: `bash ./install.sh`

## Guidelines
- Keep runtime dependencies at zero (`pyproject.toml` / `package.json` bloat is avoided so cross-OS installs stay instant).
- Never commit secrets, personal paths, or real user data in tests or examples.
- Ensure `.sh` scripts keep LF line endings (handled automatically by `.gitattributes`).
