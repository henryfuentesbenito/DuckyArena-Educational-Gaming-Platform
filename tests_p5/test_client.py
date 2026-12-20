import unittest
from unittest.mock import patch
from apps.integrations.duckybank_client import BankClient, BankError, Uncertain

class ClientTests(unittest.TestCase):
    def setUp(self):
        self.c = BankClient('http://127.0.0.1:58080','arena','secret')
        self.p = dict(subject='s',kind='credit',amount=10,source='arena',reference='x',idempotency_key='k')
        self.receipt = dict(request=self.p,status='applied',amount=10,balance_after=10,currency='DC',operation_id='12345678-1234-1234-1234-123456789abc')

    @patch('time.sleep')
    def test_lost(self, _):
        with patch.object(self.c,'call',side_effect=[TimeoutError(),self.receipt]):
            self.assertEqual(self.c.submit(**self.p),self.receipt)

    @patch('time.sleep')
    def test_invalid(self, _):
        with patch.object(self.c,'call',return_value=dict(self.receipt,status='pending')):
            with self.assertRaises(Uncertain): self.c.submit(**self.p)

    @patch('time.sleep')
    def test_malformed(self, _):
        with patch.object(self.c,'call',return_value=None):
            with self.assertRaises(Uncertain): self.c.submit(**self.p)

    def test_renew(self):
        with patch.object(self.c,'_http',side_effect=[{'access_token':'a'},BankError(401),{'access_token':'b'},self.receipt]) as http:
            self.assertEqual(self.c.submit(**self.p),self.receipt)
            self.assertEqual(http.call_count,4)
