"""Mobile owner home (Y-02-T03) and Needs-you list (Y-02-T04).

A plain package (no models, no app config): views over the K-05 dashboard services, the C-04
approvals inbox and the G-09 / E-05 / sales read models. Mounted under ``/api/v1/mobile/`` from
``numo9.urls``; the organisation comes from the ``X-Numo9-Org`` header
(``TenantContextMiddleware``).
"""
