"""One module per ticket's data fix (T-05H-T14): ``t<ticket>.py`` defining a ``DataFix``
registered with ``@register("<ticket>")`` (see ``numo9.support.datafix``). Fixes arrive on their
``fix/<ticket>-…`` branch with the reproduction test, are reviewed, run with
``manage.py data_fix <ticket> --org <id> --dry-run`` then ``--apply`` and stay here as the
record of what was changed."""
