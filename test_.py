import json
import os
import tempfile
import unittest
from unittest.mock import MagicMock, mock_open, patch

import requests

import aggregate_stats
import steam_groups


class TestSteamGroupsMethods(unittest.TestCase):
    def test_download_user_library_with_mock(self):
        steam_id = 76561198028705366

        mock_response = MagicMock()
        mock_response.json.return_value = {'response': {'games': []}}
        mock_response.raise_for_status.return_value = None

        with patch('requests.get', return_value=mock_response), patch(
            'steam_groups.load_api_key', return_value='fake_key'
        ), patch('steam_groups.load_rate_limits', return_value={'max_num_queries': 150, 'cooldown': 310}):
            with tempfile.TemporaryDirectory() as tmpdir:
                library_data, query_count = steam_groups.download_user_data(
                    steam_id,
                    tmpdir + '/',
                    'https://api.steampowered.com/IPlayerService/GetOwnedGames/v1/',
                )

        assert query_count == 1
        assert library_data == {'response': {'games': []}}

    def test_download_user_data_loads_from_cache(self):
        steam_id = 76561198028705366
        cached_data = {'response': {'games': [{'appid': 123, 'playtime_forever': 100}]}}

        with tempfile.TemporaryDirectory() as tmpdir:
            cache_file = tmpdir + f'/{steam_id}.json'
            with open(cache_file, 'w') as f:
                json.dump(cached_data, f)

            library_data, query_count = steam_groups.download_user_data(
                steam_id,
                tmpdir + '/',
                'https://api.steampowered.com/IPlayerService/GetOwnedGames/v1/',
                query_count=5,
            )

        assert query_count == 5
        assert library_data == cached_data

    def test_download_user_data_handles_http_error(self):
        steam_id = 76561198028705366
        mock_response = MagicMock()
        mock_response.raise_for_status.side_effect = requests.exceptions.HTTPError('403 Forbidden')

        with patch('requests.get', return_value=mock_response), patch(
            'steam_groups.load_api_key', return_value='fake_key'
        ), patch('steam_groups.load_rate_limits', return_value={'max_num_queries': 150, 'cooldown': 310}):
            with tempfile.TemporaryDirectory() as tmpdir:
                with self.assertRaises(requests.exceptions.HTTPError):
                    steam_groups.download_user_data(
                        steam_id,
                        tmpdir + '/',
                        'https://api.steampowered.com/IPlayerService/GetOwnedGames/v1/',
                        max_retries=1,
                    )

    def test_load_api_key_from_env(self):
        with patch.dict(os.environ, {'API_KEY': 'test_key_123'}), patch(
            'builtins.open', side_effect=FileNotFoundError
        ):
            api_key = steam_groups.load_api_key()
        assert api_key == 'test_key_123'

    def test_load_api_key_missing(self):
        with patch.dict(os.environ, {}, clear=True), patch('builtins.open', side_effect=FileNotFoundError):
            api_key = steam_groups.load_api_key()
        assert api_key is None

    def test_load_api_key_empty_file(self):
        with patch('builtins.open', mock_open(read_data='')):
            api_key = steam_groups.load_api_key()
        assert api_key is None

    def test_load_rate_limits_default(self):
        with patch('builtins.open', side_effect=FileNotFoundError):
            limits = steam_groups.load_rate_limits()
        assert limits['max_num_queries'] == 150
        assert limits['cooldown'] == 310

    def test_load_rate_limits_from_config(self):
        config = {'max_num_queries': 200, 'cooldown': 600}
        with patch('builtins.open', mock_open(read_data=json.dumps(config))):
            limits = steam_groups.load_rate_limits()
        assert limits['max_num_queries'] == 200
        assert limits['cooldown'] == 600

    def test_get_library_folder_creates_directory(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            original = steam_groups.get_data_folder
            steam_groups.get_data_folder = lambda: tmpdir + '/'
            try:
                folder = steam_groups.get_library_folder(include_free_games=True)
                assert os.path.isdir(folder)
            finally:
                steam_groups.get_data_folder = original


class TestAggregateStatsMethods(unittest.TestCase):
    def test_batch_load_user_data_empty(self):
        with patch('aggregate_stats.load_member_list', return_value=[]):
            data = aggregate_stats.batch_load_user_data()
        assert data == {}

    def test_compute_ranking(self):
        data = {
            1: {'num_players_forever': 10, 'playtime_forever': 100, 'num_players_2weeks': 5, 'playtime_2weeks': 50},
            2: {'num_players_forever': 20, 'playtime_forever': 200, 'num_players_2weeks': 8, 'playtime_2weeks': 80},
            3: {'num_players_forever': 5, 'playtime_forever': 50, 'num_players_2weeks': 2, 'playtime_2weeks': 20},
        }
        ranking = aggregate_stats.compute_ranking(data, 'num_players_forever')
        assert ranking == [2, 1, 3]

    def test_export_to_json(self):
        data = {440: {'num_players_forever': 10, 'playtime_forever': 500, 'num_players_2weeks': 3, 'playtime_2weeks': 60}}
        with tempfile.TemporaryDirectory() as tmpdir:
            filename = tmpdir + '/stats.json'
            aggregate_stats.export_to_json(data, filename)
            with open(filename) as f:
                loaded = json.load(f)
            assert loaded == {
                '440': {
                    'num_players_forever': 10,
                    'playtime_forever': 500,
                    'num_players_2weeks': 3,
                    'playtime_2weeks': 60,
                }
            }

    def test_export_to_csv(self):
        data = {440: {'num_players_forever': 10, 'playtime_forever': 500, 'num_players_2weeks': 3, 'playtime_2weeks': 60}}
        with tempfile.TemporaryDirectory() as tmpdir:
            filename = tmpdir + '/stats.csv'
            aggregate_stats.export_to_csv(data, filename)
            with open(filename) as f:
                content = f.read()
            assert 'appid' in content
            assert '440' in content

    def test_export_to_csv_empty(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            filename = tmpdir + '/stats.csv'
            aggregate_stats.export_to_csv({}, filename)
            assert not os.path.exists(filename)


if __name__ == '__main__':
    unittest.main()
