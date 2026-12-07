# PostgreSQL 16 with pgBackRest (S-05-T02). The official Debian image already trusts the PGDG
# apt repository, which ships pgbackrest. Used by the production Compose file (S-02-T06 /
# T-05-T03) instead of the plain alpine image of the local staging host.
FROM postgres:16.15-bookworm

RUN apt-get update \
    && apt-get install -y --no-install-recommends pgbackrest ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && mkdir -p /var/log/pgbackrest /var/lib/postgresql/pgbackrest-spool /etc/pgbackrest \
    && chown -R postgres:postgres /var/log/pgbackrest /var/lib/postgresql/pgbackrest-spool

COPY pgbackrest/pgbackrest.conf /etc/pgbackrest/pgbackrest.conf
COPY postgres/backup.conf /etc/postgresql/backup.conf
