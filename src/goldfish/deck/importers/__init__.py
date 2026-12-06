"""Import decklists from deck building sites.

Every importer turns a site's public export into the plain text format that
goldfish.deck.decklist reads, so an imported deck and a pasted deck go through
exactly the same parsing and card matching:

    Commander
    1 Grand Arbiter Augustin IV
    Deck
    1 Sol Ring
    Maybeboard
    1 Rest in Peace

Sites without a public endpoint we may use return PasteNeeded, with the steps
to copy the deck's text export by hand. Status of each site, checked on
6 December 2026, is in the README (Importing from deck sites).

Only the hosts listed in SITES are ever contacted, so a hosted version of the
app cannot be used to fetch arbitrary URLs.

    sites.py      which sites import from a link, and import_url()
    http.py       fetching pages, and the results an importer returns
    archidekt.py  Archidekt's public JSON API
    tappedout.py  TappedOut's embed widget
    deckstats.py  Deckstats' text export"""

from goldfish.deck.importers.archidekt import parse_archidekt
from goldfish.deck.importers.deckstats import parse_deckstats
from goldfish.deck.importers.http import Imported, ImportFailed, PasteNeeded
from goldfish.deck.importers.sites import import_url, looks_like_url, site_table
from goldfish.deck.importers.tappedout import parse_tappedout

__all__ = ["ImportFailed", "Imported", "PasteNeeded", "import_url", "looks_like_url", "parse_archidekt", "parse_deckstats",
           "parse_tappedout", "site_table"]
