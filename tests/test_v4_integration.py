"""Network boundary tests exercise the real policy and page parsing with inert replies."""
import unittest
from unittest.mock import patch

from v4 import Client, Probe


class Transport(unittest.TestCase):
    row = dict(website='https://demo.example/', domain='demo.example',
               lei='A'*18+'00', namekey='demo gmbh', postcode='12345', reg_no='')

    def test_request_timeout_one_retry_per_resource(self):
        replies = [(408, '', b''), (404, '', b''), (408, '', b''),
                   (200, '', b'<p>Demo GmbH 12345</p>')]
        with patch.object(Client, '_request', side_effect=replies) as request:
            result = Probe({}).evaluate(self.row)
        self.assertEqual(result['verdict'], 'verified')
        self.assertEqual([x['status'] for x in result['trace']], [408, 404, 408, 200])
        self.assertEqual(request.call_count, 4)

    def test_terminal_policy_responses(self):
        for status, attempts in [(401, 1), (403, 1), (408, 2), (429, 1), (503, 1)]:
            with self.subTest(status=status), patch.object(
                    Client, '_request', return_value=(status, '', b'')) as request:
                result = Probe({}).evaluate(self.row)
                self.assertEqual(result['verdict'], 'error')
                self.assertEqual(request.call_count, attempts)
                self.assertTrue(all(c.args[0].path == '/robots.txt' for c in request.call_args_list))
