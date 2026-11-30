"""Items routes (H-01-T10…T13), under /api/v1/: items, categories, suppliers, price lists and
customer prices; units of measure and conversions (H-02-T10)."""

from django.urls import path

from . import api, bulk_api, catalog_api, import_api, pricing_api, units_api

ORG = "o/<uuid:org>/inventory/"

urlpatterns = [
    path(f"{ORG}items", api.ItemListView.as_view(), name="inventory-items"),
    path(
        f"{ORG}items/account-preview",
        api.ItemAccountPreviewView.as_view(),
        name="inventory-items-account-preview",
    ),
    path(f"{ORG}items/bulk", bulk_api.ItemBulkView.as_view(), name="inventory-items-bulk"),
    path(
        f"{ORG}items/bulk/<uuid:job_id>",
        bulk_api.ItemBulkDetailView.as_view(),
        name="inventory-items-bulk-detail",
    ),
    path(f"{ORG}items/import", import_api.ItemImportView.as_view(), name="inventory-items-import"),
    path(f"{ORG}items/export", import_api.ItemExportView.as_view(), name="inventory-items-export"),
    path(f"{ORG}items/<uuid:public_id>", api.ItemDetailView.as_view(), name="inventory-item"),
    path(
        f"{ORG}items/<uuid:public_id>/archive",
        api.ItemArchiveView.as_view(),
        name="inventory-item-archive",
    ),
    path(
        f"{ORG}items/<uuid:public_id>/image",
        api.ItemImageView.as_view(),
        name="inventory-item-image",
    ),
    path(
        f"{ORG}items/<uuid:public_id>/restore",
        api.ItemRestoreView.as_view(),
        name="inventory-item-restore",
    ),
]

CATEGORY = f"{ORG}categories/<uuid:public_id>"
SUPPLIERS = f"{ORG}items/<uuid:item_public_id>/suppliers"
LIST = f"{ORG}price-lists/<uuid:public_id>"
LIST_ITEMS = f"{ORG}price-lists/<uuid:price_list_public_id>/items"
CONTACT = "o/<uuid:org>/contacts/<uuid:contact_public_id>"

urlpatterns += [
    path(f"{ORG}prices/resolve", pricing_api.PriceResolveView.as_view(), name="inventory-prices"),
    path(f"{ORG}categories", catalog_api.CategoryListView.as_view(), name="inventory-categories"),
    path(CATEGORY, catalog_api.CategoryDetailView.as_view(), name="inventory-category"),
    path(SUPPLIERS, catalog_api.ItemSupplierListView.as_view(), name="inventory-item-suppliers"),
    path(
        f"{SUPPLIERS}/<uuid:public_id>",
        catalog_api.ItemSupplierDetailView.as_view(),
        name="inventory-item-supplier",
    ),
    path(
        f"{ORG}price-lists", catalog_api.PriceListListView.as_view(), name="inventory-price-lists"
    ),
    path(LIST, catalog_api.PriceListDetailView.as_view(), name="inventory-price-list"),
    path(LIST_ITEMS, catalog_api.PriceListItemsView.as_view(), name="inventory-price-list-items"),
    path(
        f"{LIST_ITEMS}/<uuid:public_id>",
        catalog_api.PriceListItemDetailView.as_view(),
        name="inventory-price-list-item",
    ),
    path(
        f"{ORG}price-lists/<uuid:price_list_public_id>/bulk-change",
        catalog_api.PriceListBulkChangeView.as_view(),
        name="inventory-price-list-bulk-change",
    ),
    path(f"{CONTACT}/prices", catalog_api.ContactPricesView.as_view(), name="contact-prices"),
    path(
        f"{CONTACT}/prices/<uuid:public_id>",
        catalog_api.ContactPriceDetailView.as_view(),
        name="contact-price",
    ),
    path(
        f"{CONTACT}/price-list",
        catalog_api.ContactPriceListView.as_view(),
        name="contact-price-list",
    ),
]

# Units of measure (H-02-T10).
urlpatterns += [
    path(f"{ORG}units", units_api.UnitListView.as_view(), name="inventory-units"),
    path(
        f"{ORG}units/convert", units_api.UnitConvertView.as_view(), name="inventory-units-convert"
    ),
    path(f"{ORG}units/<uuid:public_id>", units_api.UnitDetailView.as_view(), name="inventory-unit"),
    path(
        f"{ORG}conversions",
        units_api.ConversionListView.as_view(),
        name="inventory-conversions",
    ),
    path(
        f"{ORG}conversions/<uuid:public_id>",
        units_api.ConversionDetailView.as_view(),
        name="inventory-conversion",
    ),
]
