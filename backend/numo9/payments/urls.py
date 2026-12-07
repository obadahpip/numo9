"""Online-payments routes (P-01), under /api/v1/."""

from django.urls import path

from . import (
    api,
    invoice_api,
    mandate_api,
    portal_api,
    practice_api,
    preferences_api,
    refunds_api,
)

ORG = "o/<uuid:org>/"

urlpatterns = [
    path(f"{ORG}payments/gateway", api.GatewayView.as_view(), name="payments-gateway"),
    path(f"{ORG}payments/health", api.HealthView.as_view(), name="payments-health"),
    path(f"{ORG}payments/gateway/connect", api.ConnectView.as_view(), name="payments-connect"),
    path(
        f"{ORG}payments/gateway/connect-standard",
        api.ConnectStandardView.as_view(),
        name="payments-connect-standard",
    ),
    path(
        f"{ORG}payments/gateway/onboarding-link",
        api.OnboardingLinkView.as_view(),
        name="payments-onboarding-link",
    ),
    path(f"{ORG}payments/gateway/refresh", api.RefreshView.as_view(), name="payments-refresh"),
    path(
        f"{ORG}payments/gateway/dashboard", api.DashboardView.as_view(), name="payments-dashboard"
    ),
    path(f"{ORG}payments/gateway/methods", api.MethodsView.as_view(), name="payments-methods"),
    path(f"{ORG}payments/gateway/mapping", api.MappingView.as_view(), name="payments-mapping"),
    path(
        f"{ORG}payments/gateway/disconnect",
        api.DisconnectView.as_view(),
        name="payments-disconnect",
    ),
    # Online payments and pay links of an invoice (P-02-T15).
    path(
        f"{ORG}invoices/<uuid:public_id>/online-payments",
        invoice_api.OnlinePaymentsView.as_view(),
        name="invoice-online-payments",
    ),
    path(
        f"{ORG}invoices/<uuid:public_id>/online-payments/links",
        invoice_api.PayLinksView.as_view(),
        name="invoice-pay-links",
    ),
    path(
        f"{ORG}invoices/<uuid:public_id>/online-payments/links/chain",
        invoice_api.ChainLinkView.as_view(),
        name="invoice-chain-link",
    ),
    path(
        f"{ORG}invoices/<uuid:invoice_public_id>/online-payments/links/<uuid:public_id>/<str:action>",
        invoice_api.PayLinkActionView.as_view(),
        name="invoice-pay-link-action",
    ),
    # Refunds & disputes (P-05-T07).
    path(f"{ORG}payments/refunds", refunds_api.RefundsView.as_view(), name="payments-refunds"),
    path(
        f"{ORG}payments/refunds/preview",
        refunds_api.RefundPreviewView.as_view(),
        name="payments-refund-preview",
    ),
    path(f"{ORG}payments/disputes", refunds_api.DisputesView.as_view(), name="payments-disputes"),
    path(
        f"{ORG}payments/disputes/<uuid:public_id>",
        refunds_api.DisputeView.as_view(),
        name="payments-dispute",
    ),
    path(
        f"{ORG}payments/disputes/<uuid:public_id>/files",
        refunds_api.DisputeFileView.as_view(),
        name="payments-dispute-files",
    ),
    path(
        f"{ORG}payments/disputes/<uuid:public_id>/submit",
        refunds_api.DisputeSubmitView.as_view(),
        name="payments-dispute-submit",
    ),
    # The portal's services shop (P-03-T08).
    path(f"{ORG}portal/services", portal_api.ShopView.as_view(), name="portal-services"),
    path(
        f"{ORG}portal/services/purchases",
        portal_api.PurchasesView.as_view(),
        name="portal-service-purchases",
    ),
    path(
        f"{ORG}portal/services/purchases/<uuid:public_id>",
        portal_api.PurchaseView.as_view(),
        name="portal-service-purchase",
    ),
    path(
        f"{ORG}portal/services/<uuid:public_id>",
        portal_api.ShopServiceView.as_view(),
        name="portal-service",
    ),
    path(
        f"{ORG}portal/services/<uuid:public_id>/buy",
        portal_api.ShopBuyView.as_view(),
        name="portal-service-buy",
    ),
    # Pay-link settings (D-08-T06): organisation default, contact override, invoice toggle.
    path(
        f"{ORG}payments/pay-link-setting",
        preferences_api.OrgPayLinkSettingView.as_view(),
        name="payments-pay-link-setting",
    ),
    path(
        f"{ORG}contacts/<uuid:public_id>/pay-link-setting",
        preferences_api.ContactPayLinkSettingView.as_view(),
        name="contact-pay-link-setting",
    ),
    path(
        f"{ORG}invoices/<uuid:public_id>/pay-link-setting",
        preferences_api.InvoicePayLinkSettingView.as_view(),
        name="invoice-pay-link-setting",
    ),
    # Automatic collection (P-04-T06): organisation, contact, recurring invoice, invoice.
    path(
        f"{ORG}payments/auto-collect-setting",
        preferences_api.OrgAutoCollectView.as_view(),
        name="payments-auto-collect-setting",
    ),
    path(
        f"{ORG}contacts/<uuid:public_id>/auto-collect-setting",
        preferences_api.ContactAutoCollectView.as_view(),
        name="contact-auto-collect-setting",
    ),
    path(
        f"{ORG}recurring-invoices/<uuid:public_id>/auto-collect-setting",
        preferences_api.TemplateAutoCollectView.as_view(),
        name="recurring-auto-collect-setting",
    ),
    path(
        f"{ORG}invoices/<uuid:public_id>/auto-collect-setting",
        preferences_api.InvoiceAutoCollectView.as_view(),
        name="invoice-auto-collect-setting",
    ),
    # The contact's payment method on file (P-04-T10).
    path(
        f"{ORG}contacts/<uuid:public_id>/payment-methods",
        mandate_api.PaymentMethodsView.as_view(),
        name="contact-payment-methods",
    ),
    path(
        f"{ORG}contacts/<uuid:public_id>/payment-methods/setup-link",
        mandate_api.SetupLinkView.as_view(),
        name="contact-payment-method-setup-link",
    ),
    path(
        f"{ORG}contacts/<uuid:public_id>/payment-methods/<uuid:mandate_id>/remove",
        mandate_api.RemoveMandateView.as_view(),
        name="contact-payment-method-remove",
    ),
    # A practice's own Stripe account (P-01-T17), for P-03 service sales.
    path(
        "practice/payments/gateway",
        practice_api.PracticeGatewayView.as_view(),
        name="practice-payments-gateway",
    ),
    path(
        "practice/payments/gateway/connect",
        practice_api.PracticeConnectView.as_view(),
        name="practice-payments-connect",
    ),
    path(
        "practice/payments/gateway/onboarding-link",
        practice_api.PracticeOnboardingLinkView.as_view(),
        name="practice-payments-onboarding-link",
    ),
    path(
        "practice/service-sales",
        practice_api.PracticeServiceSalesView.as_view(),
        name="practice-service-sales",
    ),
    path(
        "practice/payments/gateway/refresh",
        practice_api.PracticeRefreshView.as_view(),
        name="practice-payments-refresh",
    ),
]
