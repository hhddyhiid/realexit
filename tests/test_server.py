import unittest
from unittest.mock import patch
import server

WALLET="11111111111111111111111111111111"
class ServerTests(unittest.TestCase):
    def setUp(self): self.client=server.app.test_client()
    def test_health_contract(self):
        response=self.client.get('/api/health')
        self.assertEqual(response.status_code,200)
        body=response.get_json()
        self.assertTrue(body['ok']);self.assertEqual(body['service'],'realexit');self.assertEqual(body['version'],'0.4.0')
        self.assertIn('hits',body['cache'])
    def test_bad_wallet_is_contract_error(self):
        response=self.client.get('/api/report?wallet=not-a-wallet')
        self.assertEqual(response.status_code,400)
        self.assertEqual(response.get_json()['error']['code'],'bad_wallet')
    def test_report_happy_path_is_injectable(self):
        expected={'ok':True,'wallet':WALLET,'rows':[]}
        with patch.object(server,'build_report',return_value=expected) as build:
            response=self.client.get('/api/report?wallet='+WALLET)
        self.assertEqual(response.status_code,200);self.assertEqual(response.get_json(),expected)
        build.assert_called_once()
    def test_demo_lists_three_wallets(self):
        response=self.client.get('/api/demo')
        self.assertEqual(response.status_code,200)
        self.assertEqual(len(response.get_json()['wallets']),3)
    def test_homepage_serves_app(self):
        response=self.client.get('/')
        self.assertEqual(response.status_code,200)
        self.assertIn(b'Your wallet says one number',response.data)

if __name__ == '__main__': unittest.main()
