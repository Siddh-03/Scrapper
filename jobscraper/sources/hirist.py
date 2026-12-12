"""hirist.tech: tech jobs in India (public search API of the site)."""

from ._gladiator import GladiatorSource


class Hirist(GladiatorSource):
    name = "hirist"
    label = "Hirist"
    home = "https://www.hirist.tech"
    api = "https://gladiator.hirist.com"
    note = "Tech jobs only"
