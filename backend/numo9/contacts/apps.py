from typing import Any

from django.apps import AppConfig
from django.db.models.signals import post_save


class ContactsConfig(AppConfig):
    """Contacts: contact model, people, addresses, duplicate detection, payment terms (B-01)."""

    name = "numo9.contacts"
    label = "contacts"
    verbose_name = "Contacts"

    def ready(self) -> None:
        from numo9.imports.fields import register_entity
        from numo9.tenancy.models import Organisation

        from .importing import CONTACT, PERSON
        from .supplier_statements import SUPPLIER_STATEMENT_LINE

        # What a contacts file can map to (B-03-T03).
        register_entity(CONTACT)
        register_entity(PERSON)

        # Import runs (B-03-T07): the contacts importer behind the dry run and the apply job.
        from numo9.imports.runs import register_runner

        from .import_engine import import_contacts

        register_runner(CONTACT.key, import_contacts)

        from .import_people import import_people

        register_runner(PERSON.key, import_people)
        # Supplier statement lines (B-02-T07).
        register_entity(SUPPLIER_STATEMENT_LINE)

        # Activity timeline (B-02-T02): statements sent appear on the contact.
        from .activity import connect as connect_activity

        connect_activity()

        # Tenant sweep (A-01-T09): the contacts API needs a contact (B-01-T11).
        from numo9.tenancy.sweep import SWEEP_FACTORIES

        SWEEP_FACTORIES["contacts.Contact"] = _sweep_contact
        SWEEP_FACTORIES["contacts.StatementRun"] = _sweep_statement_run  # D-07-T09
        SWEEP_FACTORIES["contacts.PaymentTerm"] = _sweep_payment_term  # FN-04-T13

        # Every new organisation starts with the default payment terms (B-01-T05).
        post_save.connect(
            _seed_new_organisation, sender=Organisation, dispatch_uid="contacts_seed_terms"
        )


def _seed_new_organisation(sender: Any, instance: Any, created: bool, **kwargs: Any) -> None:
    if created and not kwargs.get("raw"):
        from .models import seed_payment_terms

        seed_payment_terms(instance)


def _sweep_payment_term(organisation: Any) -> Any:
    """A payment term of the organisation (the seeded defaults, else a new Net 30)."""
    from numo9.tenancy.context import org_context

    from .models import PaymentTerm

    with org_context(organisation):
        found = PaymentTerm._base_manager.filter(organisation=organisation).first()
        if found is not None:
            return found
        term = PaymentTerm(organisation=organisation, name_i18n={"en-ca": "Sweep net 30"})
        term.save()
        return term


def _sweep_contact(organisation: Any) -> Any:
    from numo9.tenancy.context import org_context

    from .models import Contact

    with org_context(organisation):
        found = Contact._base_manager.filter(organisation=organisation, number="SWEEP-1").first()
        if found is not None:
            return found
        contact = Contact(
            organisation=organisation,
            number="SWEEP-1",
            display_name="Sweep Supply Ltd.",
            roles=["customer"],
        )
        contact.save()
        return contact


def _sweep_statement_run(organisation: Any) -> Any:
    import datetime as dt

    from numo9.tenancy.context import org_context

    from .models import StatementRun

    with org_context(organisation):
        run = StatementRun(
            organisation=organisation, kind="outstanding", as_at=dt.date(2026, 6, 30)
        )
        run.save()
        return run
