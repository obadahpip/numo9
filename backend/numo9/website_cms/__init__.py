"""Website CMS (Q-03): the headless content store of the public Numo9 website.

Platform-level (not organisation-owned): pages with typed blocks in two locales, append-only
revisions, blog posts, FAQ items and a media library, edited by the Platform Owner and Content
Editors in the Django admin and read by the website (Next.js ISR) through the public content API.
The content model is described in ``docs/architecture/website-cms.md``; the block schemas live in
``schemas/`` (JSON Schema 2020-12, one file per block type).
"""
