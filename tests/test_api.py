import unittest
from decimal import Decimal
from unittest.mock import AsyncMock, patch

import httpx

from app.main import app
from app.services.rates import RateUnavailable
from app.services import rates as rate_service


class ApiTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test')

    async def asyncTearDown(self):
        await self.client.aclose()

    async def test_health_and_docs(self):
        self.assertEqual((await self.client.get('/api/v1/health')).status_code, 200)
        self.assertEqual((await self.client.get('/openapi.json')).status_code, 200)
        page = await self.client.get('/')
        self.assertEqual(page.status_code, 200)
        self.assertIn('CryptoPeg', page.text)

    @patch('app.api.routes.conversion_rate', new_callable=AsyncMock)
    async def test_convert_response_uses_decimal(self, quote):
        quote.return_value = {'rate': Decimal('0.0125'), 'source':'test provider', 'updated':'2026-01-01', 'status':'updated'}
        response = await self.client.post('/api/v1/convert', json={'from_currency':'INR','to_currency':'USD','amount':'10000'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['converted_amount'], '125.0000')
        self.assertEqual(response.json()['rate_source'], 'test provider')

    async def test_invalid_amount_rejected(self):
        response = await self.client.post('/api/v1/convert', json={'from_currency':'INR','to_currency':'USD','amount':'-2'})
        self.assertEqual(response.status_code, 422)

    @patch('app.api.routes.conversion_rate', new_callable=AsyncMock)
    async def test_provider_failure_is_503(self, quote):
        quote.side_effect = RateUnavailable('provider unavailable')
        response = await self.client.post('/api/v1/convert', json={'from_currency':'BTC','to_currency':'INR','amount':'1'})
        self.assertEqual(response.status_code, 503)

    @patch('app.api.routes.currencies', new_callable=AsyncMock)
    async def test_currency_endpoint(self, currency_list):
        currency_list.return_value = [{'code':'EINR','name':'Digital Rupee'}]
        self.assertEqual((await self.client.get('/api/v1/currencies')).json()['currencies'][0]['code'], 'EINR')

    @patch('app.services.rates.currencies', new_callable=AsyncMock)
    @patch('app.services.rates._fiat_rates', new_callable=AsyncMock)
    async def test_fiat_and_digital_rupee_cross_rate(self, fiat, currency_list):
        currency_list.return_value = [{'code':'INR'}, {'code':'USD'}, {'code':'EINR'}]
        fiat.return_value = {'rates':{'USD':Decimal('0.0125'),'INR':Decimal('1')},'updated':'2026-12-04','source':'Frankfurter','status':'updated'}
        quote = await rate_service.conversion_rate('INR','USD')
        self.assertEqual(quote['rate'], Decimal('0.0125'))
        digital = await rate_service.conversion_rate('INR','EINR')
        self.assertEqual(digital['rate'], Decimal('1'))

    @patch('app.services.rates.currencies', new_callable=AsyncMock)
    @patch('app.services.rates._fiat_rates', new_callable=AsyncMock)
    @patch('app.services.rates._crypto_prices', new_callable=AsyncMock)
    async def test_crypto_fiat_reference_conversions(self, crypto, fiat, currency_list):
        currency_list.return_value = [{'code':code} for code in ('BTC','ETH','INR','USD')]
        fiat.return_value = {'rates':{'USD':Decimal('1'),'INR':Decimal('80')},'updated':'2026-12-04','source':'Frankfurter','status':'updated'}
        crypto.return_value = {'data':{'bitcoin':{'usd':Decimal('50000')},'ethereum':{'usd':Decimal('2500')}},'updated':'2026-12-05T00:00:00+00:00','source':'CoinGecko','status':'updated'}
        btc_inr = await rate_service.conversion_rate('BTC','INR')
        inr_btc = await rate_service.conversion_rate('INR','BTC')
        eth_usd = await rate_service.conversion_rate('ETH','USD')
        self.assertEqual(btc_inr['rate'], Decimal('4000000'))
        self.assertEqual(inr_btc['rate'], Decimal('0.00000025'))
        self.assertEqual(eth_usd['rate'], Decimal('2500'))


if __name__ == '__main__':
    unittest.main()
