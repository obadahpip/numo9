"""``makemessages`` that also extracts the project's gettext aliases (X-02-T38).

Several modules import ``gettext_lazy as _lazy`` (report and statement labels) or ``as _l``.
Django's xgettext call only knows the standard names, so their strings were never extracted and
the catalogues marked them obsolete (``#~``): French reports printed "Income taxes",
"Statement of retained earnings"... in English. The extra ``--keyword`` options fix extraction;
everything else is Django's command.
"""

from __future__ import annotations

from django.core.management.commands import makemessages

#: Aliases of ``gettext_lazy`` used in numo9 (``from django.utils.translation import gettext_lazy
#: as _lazy``).
ALIASES = ("_lazy", "_l")


class Command(makemessages.Command):
    xgettext_options = [
        *makemessages.Command.xgettext_options,
        *(f"--keyword={alias}" for alias in ALIASES),
    ]
