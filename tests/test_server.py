import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import server

WALLET="11111111111111111111111111111111"
class ServerTests(unittest.TestCase):
    def setUp(self): self.client=server.app.test_client()
    def test_health_contract(self):
        response=self.client.get('/api/health')
        self.assertEqual(response.status_code,200)
        body=response.get_json()
        self.assertTrue(body['ok']);self.assertEqual(body['service'],'realexit');self.assertEqual(body['version'],server.VERSION)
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

    def test_validation_page_is_served(self):
        response=self.client.get('/validation')
        self.assertEqual(response.status_code,200)
        self.assertIn(b'measurement',response.data)

    def test_validation_api_returns_the_published_run(self):
        evidence={'kind':'realexit-calibration','as_of':'2026-12-06T00:00:00Z','wallet':WALLET,
                  'rows':[{'symbol':'dSOL'}],'summary':{'dSOL':{'quotes':1}}}
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'calibration.json'
            path.write_text(json.dumps(evidence),encoding='utf-8')
            with patch.object(server,'CALIBRATION_PATH',path):
                response=self.client.get('/api/validation')
        self.assertEqual(response.status_code,200)
        self.assertEqual(response.get_json()['evidence']['rows'][0]['symbol'],'dSOL')

    def test_validation_api_says_so_when_nothing_is_published(self):
        with patch.object(server,'CALIBRATION_PATH',Path('/nonexistent/calibration.json')):
            response=self.client.get('/api/validation')
        self.assertEqual(response.status_code,404)
        self.assertEqual(response.get_json()['error']['code'],'no_calibration')

if __name__ == '__main__': unittest.main()
