# Spacetime — Render edition

Upload the contents of this folder to the root of your GitHub repository.

## Deploy on Render
1. In the Render dashboard choose New > Web Service and connect the GitHub repo.
2. Choose Python 3, build command `python -m py_compile server.py`, start command `python server.py`. Choose a plan and deploy. Alternatively use New > Blueprint with render.yaml (review the plan before applying).
3. Open the public onrender.com URL shown in the dashboard. Create a room, copy the invite link and share it. Each player enters a name and joins.

The server binds to 0.0.0.0 and reads PORT from the environment. No pip packages are needed. Run locally with `python server.py` (default port 8000).

Rooms, chat and game state are held in memory. A restart, redeploy or free-tier sleep can clear games. Use one instance only; do not scale horizontally without shared storage. Free services may sleep when idle. This is a small prototype, not a hardened public service; add abuse controls and persistent storage before opening to a large audience.
