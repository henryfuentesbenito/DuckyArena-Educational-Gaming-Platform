from django.apps import AppConfig


class EcomotorConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'apps.ecomotor'
    label = 'ecomotor'

    def ready(self):
        from django.conf import settings
        if getattr(settings, 'ECOMOTOR_OFFICIAL_CATALOG', False) and not getattr(settings, 'TEAM5_LOCAL_ISOLATED', False):
            from . import initialization_config as config
            from .official_catalog import INITIAL
            config.INITIAL_CONFIGURATION = config.InitializationConfiguration(**INITIAL)
