"""The API routes, one module per area."""

from goldfish.server.routes import decks, simulations, status

ROUTERS = (status.router, decks.router, simulations.router)
