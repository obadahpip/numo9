from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class AssetsConfig(AppConfig):
    """Fixed assets & CCA (I-01…I-05). I-01 adds the asset register: the Schedule II capital cost
    allowance classes (platform data, ``CCAClass``), the organisation's asset types tied to its
    chart of accounts (``AssetType``) and the fixed assets themselves (``FixedAsset``) with their
    accounting-book and tax-book settings."""

    name = "numo9.assets"
    label = "assets"
    verbose_name = _("Fixed assets")
