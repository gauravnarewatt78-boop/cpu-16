# Installing and running CPU-16

## 1. Prerequisites

| Tool | Version | Check with |
|---|---|---|
| Python | 3.11 or newer | `python3 --version` |
| Node.js (includes npm) | 20 or newer | `node --version` |

Node.js is only needed to build the user interface. Once it is built (`frontend/dist`),
running the simulator needs Python alone.

### macOS
- **Python:** download the installer from https://www.python.org/downloads/, or use Homebrew: `brew install python`.
- **Node.js:** download the LTS installer from https://nodejs.org/, or `brew install node`.

### Windows
- Install Python from https://www.python.org/downloads/ and tick **"Add python.exe to PATH"**.
- Install the Node.js LTS from https://nodejs.org/.
- Use the manual steps below (the `run.sh` script needs a Unix shell such as Git Bash or WSL).

### Linux
- `sudo apt install python3 python3-venv` (Debian/Ubuntu) or your distribution's equivalent.
- Node.js 20+ from https://nodejs.org/ or your package manager.

## 2. The easy way (macOS / Linux)

From the project folder:

```bash
bash run.sh
```

This creates `backend/.venv`, installs the Python packages, installs and builds the
frontend, starts the server and opens http://localhost:8000. Press **Ctrl+C** to stop.

- A different port: `PORT=8080 bash run.sh`
- Don't open a browser: `NO_BROWSER=1 bash run.sh`
- Development mode with hot reload: `bash run.sh --dev` (UI on http://localhost:5173)
- Run all tests: `bash run.sh --test`


## 3. Manual setup (any platform)

### Backend

macOS / Linux:

```bash
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
```

Windows (PowerShell):

```powershell
cd backend
py -m venv .venv
.venv\Scripts\pip install -r requirements-dev.txt
```

`requirements.txt` holds what the server needs (FastAPI, Uvicorn);
`requirements-dev.txt` adds the test tools.

### Frontend

```bash
cd frontend
npm ci
npm run build
```

### Start the server

macOS / Linux:

```bash
cd backend && .venv/bin/python -m api
```

Windows:

```powershell
cd backend; .venv\Scripts\python -m api
```

Open http://localhost:8000. Options: `--port 8080`, `--host 0.0.0.0` (allow other
computers on your network), `--reload` (restart when Python files change).

### Development mode (two terminals)

```bash
cd backend && .venv/bin/python -m api --reload
```

```bash
cd frontend && npm run dev
```

Open http://localhost:5173. The UI reloads instantly on save and forwards `/api` calls to port 8000.

## 4. Running the tests

```bash
cd backend && .venv/bin/python -m pytest
```

```bash
cd frontend && npm run typecheck && npm test
```

Coverage report: `cd backend && .venv/bin/python -m pytest --cov=cpu16 --cov=api`.

## 5. Using PyCharm

1. **File → Open…** and choose the project folder.
2. **Settings → Project → Python Interpreter → Add Interpreter → Add Local Interpreter → Existing**,
   and pick `backend/.venv/bin/python` (create it first with `bash run.sh` or the manual steps above).
3. Right-click the `backend` folder → **Mark Directory as → Sources Root**, so imports like `cpu16` resolve.
4. To run the server: **Run → Edit Configurations → + → Python**, set *Module name* to `api`,
   *Parameters* to `--reload`, and *Working directory* to the `backend` folder.
5. To run tests: right-click `backend/tests` → **Run 'pytest in tests'**.

PyCharm Professional also understands the TypeScript frontend; with Community Edition,
run the `npm` commands in its built-in terminal.

## 6. Troubleshooting

| Problem | Fix |
|---|---|
| "Cannot reach the emulator server" banner in the UI | The Python server isn't running, or is on a different port. Start it with `bash run.sh` or `python -m api`. |
| `Address already in use` | Something else is on port 8000. Use `PORT=8080 bash run.sh` or `python -m api --port 8080`. (In dev mode the UI expects the API on 8000.) |
| `ModuleNotFoundError: No module named 'cpu16'` | Run Python from inside the `backend` folder, or mark it as a Sources Root in PyCharm. |
| `python3: command not found` / wrong version | Install Python 3.11+ (step 1). On Windows use `py` instead of `python3`. |
| The page at :8000 says `{"detail":"Not Found"}` | The UI hasn't been built. Run `npm ci && npm run build` in `frontend`, or just `bash run.sh`. |
| Changes to the UI don't appear at :8000 | Port 8000 serves the last build. Use `bash run.sh` (it rebuilds when sources changed) or dev mode. |
