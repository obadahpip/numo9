"""Corporate income tax computation from the tax book (G-08).

Why a ``corptax`` app: the ``tax`` app is the sales-tax engine (GST/HST, QST, PST codes, returns);
the CCA claim lives with the asset register (``assets``). The corporate tax computation reads
both books (K-07), the CCA claim (I-03) and its loss carry-forward table, owns its own data —
effective-dated federal and provincial rates (platform data), the organisation's tax profile, the
computations and their immutable versions — and posts the provision journal to the accounting
book. One app per business area, as for ``budgets`` and ``finance``. Routes live under
``/api/v1/o/<org>/tax/corporate/`` beside the tax engine's.

K-08 (tax-purpose statements) reads the confirmed computation through ``numo9.corptax.feed``
(``confirmed_tax`` and ``is_stale``) — never the models.
"""
