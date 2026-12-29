# Spacetime — Render v1.2

Multiplayer browser game. Create a room, configure players and turn timer, and share the invite link. Includes room chat, scoring, teams and end-game reveal.

## Deploy
1. Upload the **contents** of this folder to the root of a GitHub repository (including `render.yaml` and `.gitignore`).
2. In Render, choose **New > Blueprint**, connect the repository and review the configuration before deploying. The blueprint requests a free web service; availability and limits depend on Render.
3. Alternatively choose **New > Web Service**, connect the repository, select Python, build command `python -m py_compile server.py`, and start command `python server.py`. Use one instance.
4. Open the public URL provided by Render. Create a room and share the invite link with players.

No third-party Python packages are required. The server reads Render's `PORT` environment variable and binds to `0.0.0.0`.

## Local testing
Run `python server.py` and open http://localhost:8000.

## Limitations
Rooms, chat and games are stored in memory. Restarts, redeploys and service sleep may interrupt or erase games. Free services may spin down when idle. Run one instance only; multiple instances do not share room state. This prototype is intended for small groups, not unrestricted public traffic.
