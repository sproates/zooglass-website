"""Recovery accepts bounded bearer credentials without weakening HTTP boundaries."""
import unittest
from unittest.mock import Mock, patch

import deployment_origin as origin


class OriginTransportTests(unittest.TestCase):
    def test_workflow_and_personal_bearer_formats_reach_the_fixed_api(self):
        for token in ('fixture_personal_token', 'fixture.header-payload.signature', 'fixture+/~=='):
            with self.subTest(token=token):
                response = Mock(status=200)
                response.read.return_value = b'{"id":17}'
                connection = Mock()
                connection.getresponse.return_value = response
                with patch.dict('os.environ', {'GH_TOKEN': token}), patch.object(
                        origin.http.client, 'HTTPSConnection', return_value=connection) as connect:
                    self.assertEqual(origin.api('/repos/sproates/fixture/actions/runs/17'), {'id': 17})
                connect.assert_called_once_with('api.github.com', timeout=30)
                self.assertEqual(connection.request.call_args.kwargs['headers']['Authorization'], 'Bearer ' + token)
                connection.close.assert_called_once_with()

    def test_missing_oversized_or_header_injecting_credentials_never_connect(self):
        for token in ('', 'x' * 8193, 'fixture token', 'fixture\r\nInjected: value', 'fixture:token'):
            with self.subTest(size=len(token)), patch.dict('os.environ', {'GH_TOKEN': token}), patch.object(
                    origin.http.client, 'HTTPSConnection') as connect:
                with self.assertRaisesRegex(ValueError, 'repository read token'):
                    origin.api('/repos/sproates/fixture/actions/runs/17')
                connect.assert_not_called()


if __name__ == '__main__':
    unittest.main()
