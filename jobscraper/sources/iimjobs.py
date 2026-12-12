"""iimjobs.com: management and finance jobs in India (public search API of the site)."""

from ._gladiator import GladiatorSource


class IIMJobs(GladiatorSource):
    name = "iimjobs"
    label = "iimjobs"
    home = "https://www.iimjobs.com"
    api = "https://gladiator.iimjobs.com"
    note = "Management, finance, sales and consulting roles"
