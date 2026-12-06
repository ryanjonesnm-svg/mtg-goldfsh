"""Local web app: a FastAPI server for the API and the built UI.

Start it with `goldfish serve`, or the `goldfish-app` launcher (no console
window). It binds to 127.0.0.1 and answers only requests addressed to
localhost, so a web page open in the same browser cannot reach it through DNS
tricks.

Nothing in the API runs user supplied code: Tier 3 card scripts are available
only through `goldfish serve --scripts DIR`, chosen by whoever starts the
server, and custom mulligan functions are not offered at all.

Long work (a deck check, a comparison, a card data refresh) runs as a job:
POST returns a job id, GET /api/jobs/<id> reports progress and the result.

    app.py      the app and its state
    routes/     the API, one module per area
    tasks.py    the bodies of long jobs
    jobs.py     the job queue
    loaders.py  card and combo data, loaded in the background
    builders.py decks and settings from requests
    schemas.py  request bodies
    pages.py    the built web page
    launch.py   starting the server and the browser"""

from goldfish.server.app import create_app
from goldfish.server.launch import launch, serve

__all__ = ["create_app", "launch", "serve"]
