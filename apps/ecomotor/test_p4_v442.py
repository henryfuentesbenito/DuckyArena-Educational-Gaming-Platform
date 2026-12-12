"""Physical freeze guards on the actual default database, without SQLite fixtures."""
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.utils import timezone
from .models import TargetCatalogVersion, TargetEpoch, TargetLevelThreshold


class PortableFreezeTests(TestCase):
    def setUp(self):
        self.parent = TargetCatalogVersion.objects.create(catalog_id='portable', version='1')
        self.other = TargetCatalogVersion.objects.create(catalog_id='portable', version='2')
        self.level = TargetLevelThreshold.objects.create(catalog=self.parent, level=1, minimum_xp=0)
        self.epoch = TargetEpoch.objects.create(catalog=self.parent, code='ONE', name='One', ordinal=1, minimum_xp=0)
        TargetCatalogVersion.objects.filter(pk=self.parent.pk).update(frozen_at=timezone.now())

    def reject(self, action):
        with self.assertRaisesRegex(IntegrityError, 'Frozen catalog'), transaction.atomic():
            action()

    def test_parent_guards(self):
        self.reject(lambda: TargetCatalogVersion.objects.create(catalog_id='new', version='1', frozen_at=timezone.now()))
        self.reject(lambda: TargetCatalogVersion.objects.filter(pk=self.parent.pk).update(frozen_at=None))
        self.reject(lambda: TargetCatalogVersion.objects.filter(pk=self.other.pk).update(version='3', frozen_at=timezone.now()))
        empty = TargetCatalogVersion.objects.create(catalog_id='empty', version='1')
        TargetCatalogVersion.objects.filter(pk=empty.pk).update(frozen_at=timezone.now())
        self.reject(lambda: empty.delete())

    def test_child_guards(self):
        for model, row, fields in [(TargetLevelThreshold, self.level, {'level':2}), (TargetEpoch, self.epoch, {'ordinal':2,'code':'TWO','name':'Two'})]:
            self.reject(lambda: model.objects.create(catalog=self.parent, minimum_xp=100, **fields))
            self.reject(lambda: model.objects.filter(pk=row.pk).update(minimum_xp=100))
            self.reject(lambda: model.objects.filter(pk=row.pk).update(catalog=self.other))
            self.reject(lambda: model.objects.filter(pk=row.pk).delete())
            editable = model.objects.create(catalog=self.other, minimum_xp=100, **fields)
            self.reject(lambda: model.objects.filter(pk=editable.pk).update(catalog=self.parent))
            model.objects.filter(pk=editable.pk).update(minimum_xp=200)
            editable.delete()
