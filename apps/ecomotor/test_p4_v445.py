from unittest import skipUnless
from django.db import connection, transaction, DataError
from django.test import TestCase
from .models import EvolutionStage, TargetCatalogVersion


@skipUnless(connection.vendor == 'postgresql', 'PostgreSQL physical type guarantees')
class PostgreSQLTypeProtectionTests(TestCase):
    def test_catalog_length_rejected_and_transaction_recovers(self):
        with self.assertRaises(DataError), transaction.atomic():
            TargetCatalogVersion.objects.create(catalog_id='x'*65, version='v1')
        self.assertFalse(TargetCatalogVersion.objects.exists())

    def test_integer_text_rejected_and_transaction_recovers(self):
        with self.assertRaises(DataError), transaction.atomic(), connection.cursor() as cursor:
            cursor.execute('SELECT CAST(%s AS integer)', ['legacy-invalid'])
        self.assertIsInstance(EvolutionStage.objects.count(), int)
