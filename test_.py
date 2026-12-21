import io
import json
import os
import pathlib
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest.mock import MagicMock, mock_open, patch

import requests

import aggregate_stats
import steam_groups

STEAM_API_URL = 'https://api.steampowered.com/IPlayerService/GetOwnedGames/v1/'
DEFAULT_LIMITS = {'max_num_queries': 150, 'cooldown': 310}


def make_mock_response(payload, status_code=200):
    mock_response = MagicMock()
    mock_response.status_code = status_code
    mock_response.json.return_value = payload
    if status_code >= 400:
        mock_response.raise_for_status.side_effect = requests.exceptions.HTTPError(
            f'{status_code} Error', response=mock_response
        )
    else:
        mock_response.raise_for_status.return_value = None
    return mock_response


def make_stats(num_players_forever=0, playtime_forever=0, num_players_2weeks=0, playtime_2weeks=0):
    return {
        'num_players_forever': num_players_forever,
        'playtime_forever': playtime_forever,
        'num_players_2weeks': num_players_2weeks,
        'playtime_2weeks': playtime_2weeks,
    }


class TestSteamGroupsMethods(unittest.TestCase):
    def test_download_user_data_downloads_and_caches(self):
        steam_id = 76561198028705366
        mock_response = make_mock_response({'response': {'games': []}})

        with patch('requests.get', return_value=mock_response), patch(
            'steam_groups.load_api_key', return_value='fake_key'
        ), patch('steam_groups.load_rate_limits', return_value=DEFAULT_LIMITS):
            with tempfile.TemporaryDirectory() as tmpdir:
                library_data, query_count = steam_groups.download_user_data(steam_id, tmpdir, STEAM_API_URL)
                cache_file = pathlib.Path(tmpdir) / f'{steam_id}.json'
                self.assertTrue(cache_file.exists())
                with open(cache_file) as f:
                    self.assertEqual(json.load(f), {'response': {'games': []}})

        self.assertEqual(query_count, 1)
        self.assertEqual(library_data, {'response': {'games': []}})

    def test_download_user_data_loads_from_cache(self):
        steam_id = 76561198028705366
        cached_data = {'response': {'games': [{'appid': 123, 'playtime_forever': 100}]}}

        with tempfile.TemporaryDirectory() as tmpdir:
            cache_file = pathlib.Path(tmpdir) / f'{steam_id}.json'
            with open(cache_file, 'w') as f:
                json.dump(cached_data, f)

            with patch('requests.get') as mock_get:
                library_data, query_count = steam_groups.download_user_data(
                    steam_id,
                    tmpdir,
                    STEAM_API_URL,
                    query_count=5,
                )

        mock_get.assert_not_called()
        self.assertEqual(query_count, 5)
        self.assertEqual(library_data, cached_data)

    def test_download_user_data_does_not_retry_client_error(self):
        steam_id = 76561198028705366
        mock_response = make_mock_response({}, status_code=403)

        with patch('requests.get', return_value=mock_response) as mock_get, patch(
            'steam_groups.load_api_key', return_value='fake_key'
        ), patch('steam_groups.load_rate_limits', return_value=DEFAULT_LIMITS), patch('steam_groups.time.sleep'):
            with tempfile.TemporaryDirectory() as tmpdir:
                with self.assertRaises(requests.exceptions.HTTPError):
                    steam_groups.download_user_data(steam_id, tmpdir, STEAM_API_URL, max_retries=3)

        self.assertEqual(mock_get.call_count, 1)

    def test_download_user_data_retries_server_error(self):
        steam_id = 76561198028705366
        responses = [
            make_mock_response({}, status_code=500),
            make_mock_response({}, status_code=503),
            make_mock_response({'response': {'games': []}}),
        ]

        with patch('requests.get', side_effect=responses) as mock_get, patch(
            'steam_groups.load_api_key', return_value='fake_key'
        ), patch('steam_groups.load_rate_limits', return_value=DEFAULT_LIMITS), patch(
            'steam_groups.time.sleep'
        ) as mock_sleep:
            with tempfile.TemporaryDirectory() as tmpdir:
                library_data, query_count = steam_groups.download_user_data(
                    steam_id, tmpdir, STEAM_API_URL, max_retries=3
                )

        self.assertEqual(mock_get.call_count, 3)
        self.assertEqual(mock_sleep.call_count, 2)
        self.assertEqual(query_count, 1)
        self.assertEqual(library_data, {'response': {'games': []}})

    def test_download_user_data_gives_up_after_max_retries(self):
        steam_id = 76561198028705366
        mock_response = make_mock_response({}, status_code=500)

        with patch('requests.get', return_value=mock_response) as mock_get, patch(
            'steam_groups.load_api_key', return_value='fake_key'
        ), patch('steam_groups.load_rate_limits', return_value=DEFAULT_LIMITS), patch('steam_groups.time.sleep'):
            with tempfile.TemporaryDirectory() as tmpdir:
                with self.assertRaises(requests.exceptions.HTTPError):
                    steam_groups.download_user_data(steam_id, tmpdir, STEAM_API_URL, max_retries=2)

        self.assertEqual(mock_get.call_count, 2)

    def test_download_user_data_retries_connection_error(self):
        steam_id = 76561198028705366
        responses = [
            requests.exceptions.ConnectionError('boom'),
            make_mock_response({'response': {'games': []}}),
        ]

        with patch('requests.get', side_effect=responses) as mock_get, patch(
            'steam_groups.load_api_key', return_value='fake_key'
        ), patch('steam_groups.load_rate_limits', return_value=DEFAULT_LIMITS), patch('steam_groups.time.sleep'):
            with tempfile.TemporaryDirectory() as tmpdir:
                library_data, query_count = steam_groups.download_user_data(steam_id, tmpdir, STEAM_API_URL)

        self.assertEqual(mock_get.call_count, 2)
        self.assertEqual(query_count, 1)
        self.assertEqual(library_data, {'response': {'games': []}})

    def test_download_user_data_does_not_cache_empty_response(self):
        steam_id = 76561198028705366
        mock_response = make_mock_response({})

        with patch('requests.get', return_value=mock_response), patch(
            'steam_groups.load_api_key', return_value='fake_key'
        ), patch('steam_groups.load_rate_limits', return_value=DEFAULT_LIMITS):
            with tempfile.TemporaryDirectory() as tmpdir:
                library_data, query_count = steam_groups.download_user_data(steam_id, tmpdir, STEAM_API_URL)
                cache_file = pathlib.Path(tmpdir) / f'{steam_id}.json'
                self.assertFalse(cache_file.exists())

        self.assertEqual(query_count, 1)
        self.assertEqual(library_data, {})

    def test_download_user_data_rejects_invalid_max_retries(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            with self.assertRaises(ValueError):
                steam_groups.download_user_data(123, tmpdir, STEAM_API_URL, max_retries=0)

    def test_download_user_data_applies_cooldown(self):
        steam_id = 76561198028705366
        mock_response = make_mock_response({'response': {'games': []}})

        with patch('requests.get', return_value=mock_response), patch(
            'steam_groups.load_api_key', return_value='fake_key'
        ), patch(
            'steam_groups.load_rate_limits', return_value={'max_num_queries': 1, 'cooldown': 310}
        ), patch('steam_groups.time.sleep') as mock_sleep:
            with tempfile.TemporaryDirectory() as tmpdir:
                _, query_count = steam_groups.download_user_data(
                    steam_id, tmpdir, STEAM_API_URL, query_count=1
                )

        mock_sleep.assert_called_once_with(310)
        self.assertEqual(query_count, 1)

    def test_download_user_data_uses_provided_rate_limits(self):
        steam_id = 76561198028705366
        mock_response = make_mock_response({'response': {'games': []}})

        with patch('requests.get', return_value=mock_response), patch(
            'steam_groups.load_api_key', return_value='fake_key'
        ), patch('steam_groups.load_rate_limits') as mock_load_limits, patch('steam_groups.time.sleep'):
            with tempfile.TemporaryDirectory() as tmpdir:
                steam_groups.download_user_data(
                    steam_id,
                    tmpdir,
                    STEAM_API_URL,
                    rate_limits={'max_num_queries': 150, 'cooldown': 310},
                )

        mock_load_limits.assert_not_called()

    def test_download_user_library_delegates_to_download_user_data(self):
        with patch('steam_groups.get_library_folder', return_value=pathlib.Path('tmp')), patch(
            'steam_groups.download_user_data', return_value=({'response': {'games': []}}, 7)
        ) as mock_download:
            library_data, query_count = steam_groups.download_user_library(123, query_count=5)

        self.assertEqual(library_data, {'response': {'games': []}})
        self.assertEqual(query_count, 7)
        self.assertEqual(mock_download.call_args[0][0], 123)
        self.assertEqual(mock_download.call_args[0][3], 5)

    def test_batch_download_continues_after_failure(self):
        with patch('steam_groups.load_member_list', return_value=[1, 2, 3]), patch(
            'steam_groups.load_rate_limits', return_value=DEFAULT_LIMITS
        ), patch('steam_groups.download_user_library') as mock_download:
            mock_download.side_effect = [
                requests.exceptions.ConnectionError('boom'),
                ({'response': {'games': []}}, 1),
                ({'response': {'games': []}}, 2),
            ]
            steam_groups.batch_download()

        self.assertEqual(mock_download.call_count, 3)

    def test_load_api_key_from_env(self):
        with patch.dict(os.environ, {'API_KEY': 'test_key_123'}), patch(
            'builtins.open', side_effect=FileNotFoundError
        ):
            api_key = steam_groups.load_api_key()
        self.assertEqual(api_key, 'test_key_123')

    def test_load_api_key_missing(self):
        with patch.dict(os.environ, {}, clear=True), patch('builtins.open', side_effect=FileNotFoundError):
            api_key = steam_groups.load_api_key()
        self.assertIsNone(api_key)

    def test_load_api_key_empty_file(self):
        with patch('builtins.open', mock_open(read_data='')):
            api_key = steam_groups.load_api_key()
        self.assertIsNone(api_key)

    def test_load_member_list_skips_blank_lines(self):
        with patch('builtins.open', mock_open(read_data='123\n\n   \n456\n')):
            member_list = steam_groups.load_member_list()
        self.assertEqual(member_list, [123, 456])

    def test_load_rate_limits_default(self):
        with patch('builtins.open', side_effect=FileNotFoundError):
            limits = steam_groups.load_rate_limits()
        self.assertEqual(limits['max_num_queries'], 150)
        self.assertEqual(limits['cooldown'], 310)

    def test_load_rate_limits_returns_copy_of_defaults(self):
        with patch('builtins.open', side_effect=FileNotFoundError):
            limits = steam_groups.load_rate_limits()
        limits['max_num_queries'] = 999
        self.assertEqual(steam_groups.DEFAULT_RATE_LIMITS['max_num_queries'], 150)

    def test_load_rate_limits_from_config(self):
        config = {'max_num_queries': 200, 'cooldown': 600}
        with patch('builtins.open', mock_open(read_data=json.dumps(config))):
            limits = steam_groups.load_rate_limits()
        self.assertEqual(limits['max_num_queries'], 200)
        self.assertEqual(limits['cooldown'], 600)

    def test_get_library_folder_creates_directory(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            with patch('steam_groups.get_data_folder', return_value=pathlib.Path(tmpdir)):
                folder = steam_groups.get_library_folder(include_free_games=True)
                self.assertTrue(os.path.isdir(folder))
                self.assertEqual(folder, pathlib.Path(tmpdir) / 'library_with_f2p')

                folder = steam_groups.get_library_folder(include_free_games=False)
                self.assertEqual(folder, pathlib.Path(tmpdir) / 'library')


class TestAggregateStatsMethods(unittest.TestCase):
    def test_load_user_data_missing_file(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            data = aggregate_stats.load_user_data(123, tmpdir)
        self.assertEqual(data, {})

    def test_load_user_data_reads_file(self):
        payload = {'response': {'games': [{'appid': 123, 'playtime_forever': 100}]}}
        with tempfile.TemporaryDirectory() as tmpdir:
            with open(pathlib.Path(tmpdir) / '123.json', 'w') as f:
                json.dump(payload, f)
            data = aggregate_stats.load_user_data(123, tmpdir)
        self.assertEqual(data, payload)

    def test_batch_load_user_data_empty(self):
        with patch('aggregate_stats.load_member_list', return_value=[]):
            data = aggregate_stats.batch_load_user_data()
        self.assertEqual(data, {})

    def test_batch_load_user_data_aggregates(self):
        user1 = {
            'response': {
                'games': [
                    {'appid': 10, 'playtime_forever': 100, 'playtime_2weeks': 5},
                    {'appid': 20, 'playtime_forever': 50},
                ]
            }
        }
        user2 = {'response': {'games': [{'appid': 10, 'playtime_forever': 200, 'playtime_2weeks': 7}]}}
        user3 = {'response': {}}

        with tempfile.TemporaryDirectory() as tmpdir:
            for steam_id, payload in [(1, user1), (2, user2), (3, user3)]:
                with open(pathlib.Path(tmpdir) / f'{steam_id}.json', 'w') as f:
                    json.dump(payload, f)

            with patch('aggregate_stats.load_member_list', return_value=[1, 2, 3, 4]):
                data = aggregate_stats.batch_load_user_data(data_folder=tmpdir)

        self.assertEqual(set(data.keys()), {10, 20})
        self.assertEqual(data[10]['num_players_forever'], 2)
        self.assertEqual(data[10]['playtime_forever'], 300)
        self.assertEqual(data[10]['num_players_2weeks'], 2)
        self.assertEqual(data[10]['playtime_2weeks'], 12)
        self.assertEqual(data[20]['num_players_forever'], 1)
        self.assertEqual(data[20]['playtime_forever'], 50)
        self.assertEqual(data[20]['num_players_2weeks'], 0)
        self.assertEqual(data[20]['playtime_2weeks'], 0)

    def test_compute_ranking(self):
        data = {
            1: make_stats(num_players_forever=10, playtime_forever=100),
            2: make_stats(num_players_forever=20, playtime_forever=200),
            3: make_stats(num_players_forever=5, playtime_forever=50),
        }
        ranking = aggregate_stats.compute_ranking(data, 'num_players_forever')
        self.assertEqual(ranking, [2, 1, 3])

    def test_compute_ranking_default_criterion(self):
        data = {
            1: make_stats(num_players_forever=10),
            2: make_stats(num_players_forever=20),
        }
        ranking = aggregate_stats.compute_ranking(data)
        self.assertEqual(ranking, [2, 1])

    def test_compute_ranking_invalid_criterion(self):
        with self.assertRaises(ValueError):
            aggregate_stats.compute_ranking({}, 'bogus')

    def test_export_to_json(self):
        data = {440: make_stats(num_players_forever=10, playtime_forever=500, num_players_2weeks=3, playtime_2weeks=60)}
        with tempfile.TemporaryDirectory() as tmpdir:
            filename = pathlib.Path(tmpdir) / 'stats.json'
            aggregate_stats.export_to_json(data, filename)
            with open(filename) as f:
                loaded = json.load(f)
            self.assertEqual(
                loaded,
                {
                    '440': {
                        'num_players_forever': 10,
                        'playtime_forever': 500,
                        'num_players_2weeks': 3,
                        'playtime_2weeks': 60,
                    }
                },
            )

    def test_export_to_csv(self):
        data = {440: make_stats(num_players_forever=10, playtime_forever=500, num_players_2weeks=3, playtime_2weeks=60)}
        with tempfile.TemporaryDirectory() as tmpdir:
            filename = pathlib.Path(tmpdir) / 'stats.csv'
            aggregate_stats.export_to_csv(data, filename)
            with open(filename) as f:
                content = f.read()
            self.assertIn('appid', content)
            self.assertIn('440', content)

    def test_export_to_csv_empty(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            filename = pathlib.Path(tmpdir) / 'stats.csv'
            aggregate_stats.export_to_csv({}, filename)
            self.assertFalse(os.path.exists(filename))

    def test_print_ranking(self):
        data = {
            1: make_stats(num_players_forever=10),
            2: make_stats(num_players_forever=20),
        }
        steamspy_data = {'1': {'name': 'Game One'}, '2': {'name': 'Game Two'}}

        out = io.StringIO()
        with redirect_stdout(out):
            aggregate_stats.print_ranking([2, 1], data, 'num_players_forever', steamspy_data=steamspy_data)

        output = out.getvalue()
        self.assertIn('The games with the highest number of owners', output)
        self.assertIn('[Game Two](https://store.steampowered.com/app/2)', output)
        self.assertIn('(num_players_forever=20)', output)
        self.assertLess(output.index('Game Two'), output.index('Game One'))

    def test_print_ranking_unknown_app_falls_back_to_steamdb(self):
        data = {99: make_stats(num_players_forever=1)}

        out = io.StringIO()
        with redirect_stdout(out):
            aggregate_stats.print_ranking([99], data, 'num_players_forever', steamspy_data={})

        output = out.getvalue()
        self.assertIn('redacted', output)
        self.assertIn('https://steamdb.info/app/99', output)

    def test_print_ranking_respects_max_ranking_length(self):
        data = {app_id: make_stats(num_players_forever=app_id) for app_id in range(1, 6)}

        out = io.StringIO()
        with redirect_stdout(out):
            aggregate_stats.print_ranking([5, 4, 3, 2, 1], data, 'num_players_forever', max_ranking_length=2, steamspy_data={})

        ranking_lines = [line for line in out.getvalue().splitlines() if '](' in line]
        self.assertEqual(len(ranking_lines), 2)

    def test_print_ranking_invalid_criterion(self):
        with self.assertRaises(ValueError):
            aggregate_stats.print_ranking([], {}, 'bogus', steamspy_data={})

    def test_print_every_ranking_loads_steamspy_once(self):
        data = {1: make_stats(num_players_forever=10, playtime_forever=100, num_players_2weeks=5, playtime_2weeks=50)}

        with patch('aggregate_stats.batch_load_user_data', return_value=data), patch(
            'aggregate_stats.steamspypi.load', return_value={'1': {'name': 'Game One'}}
        ) as mock_load:
            out = io.StringIO()
            with redirect_stdout(out):
                aggregate_stats.print_every_ranking(export=False)

        self.assertEqual(mock_load.call_count, 1)
        output = out.getvalue()
        self.assertIn('The most played games ever', output)
        self.assertIn('The most played games during the last two weeks', output)
        self.assertIn('Game One', output)

    def test_print_every_ranking_export(self):
        data = {1: make_stats(num_players_forever=10)}

        with patch('aggregate_stats.batch_load_user_data', return_value=data), patch(
            'aggregate_stats.steamspypi.load', return_value={}
        ), patch('aggregate_stats.export_to_json') as mock_export_json, patch(
            'aggregate_stats.export_to_csv'
        ) as mock_export_csv:
            with redirect_stdout(io.StringIO()):
                aggregate_stats.print_every_ranking(export=True)

        mock_export_json.assert_called_once_with(data)
        mock_export_csv.assert_called_once_with(data)


if __name__ == '__main__':
    unittest.main()
