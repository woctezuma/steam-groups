import json
import logging
import os
import pathlib
import time
from typing import Any, Optional, Union

import requests

logger = logging.getLogger(__name__)

DEFAULT_RATE_LIMITS = {
    'max_num_queries': 150,
    'cooldown': (5 * 60) + 10,
}


def get_data_folder() -> pathlib.Path:
    return pathlib.Path('data')


def get_api_key_filename() -> pathlib.Path:
    return get_data_folder() / 'api_key.txt'


def get_member_list_filename() -> pathlib.Path:
    return get_data_folder() / 'members_list.txt'


def get_config_filename() -> pathlib.Path:
    return get_data_folder() / 'config.json'


def get_api_key_environment_variable() -> str:
    return 'API_KEY'


def load_api_key() -> Optional[str]:
    api_key_filename = get_api_key_filename()
    try:
        with open(api_key_filename) as f:
            data = f.readlines()
        api_key = data[0].strip()
        if not api_key:
            raise ValueError('API key file is empty')
    except FileNotFoundError:
        logger.warning('The file containing your private API key could not be found.')

        env_var = get_api_key_environment_variable()
        api_key = os.getenv(key=env_var, default=None)

        if api_key is None:
            logger.error(
                'An environment variable with your private API key could not be found. Queries are bound to fail.'
            )
        else:
            logger.info('Your private API key was found in an environment variable (%s).', env_var)
    except (ValueError, IndexError):
        logger.error('The API key file exists but is empty or invalid.')
        api_key = None

    return api_key


def load_member_list() -> list[int]:
    member_list_filename = get_member_list_filename()
    with open(member_list_filename) as f:
        data = f.readlines()
    member_list = [int(line.strip()) for line in data if line.strip()]
    return member_list


def load_rate_limits() -> dict[str, int]:
    config_filename = get_config_filename()
    try:
        with open(config_filename) as f:
            config = json.load(f)
        rate_limits = {
            'max_num_queries': config.get('max_num_queries', DEFAULT_RATE_LIMITS['max_num_queries']),
            'cooldown': config.get('cooldown', DEFAULT_RATE_LIMITS['cooldown']),
        }
        logger.info('Loaded rate limits from %s', config_filename)
    except FileNotFoundError:
        logger.info('No config file found, using default rate limits.')
        rate_limits = dict(DEFAULT_RATE_LIMITS)
    return rate_limits


def get_library_folder(include_free_games: bool = True) -> pathlib.Path:
    folder_name = 'library_with_f2p' if include_free_games else 'library'
    data_path = get_data_folder() / folder_name

    data_path.mkdir(parents=True, exist_ok=True)

    return data_path


def get_steam_api_library_url() -> str:
    return 'https://api.steampowered.com/IPlayerService/GetOwnedGames/v1/'


def fetch_user_data(
    steam_api_url: str,
    data_request: dict[str, Any],
    steam_id: int,
    max_retries: int,
) -> dict[str, Any]:
    if max_retries < 1:
        raise ValueError('max_retries must be at least 1')

    for attempt in range(max_retries):
        try:
            response = requests.get(steam_api_url, params=data_request, timeout=30)
            response.raise_for_status()
            return response.json()
        except requests.exceptions.HTTPError as e:
            status_code = e.response.status_code if e.response is not None else 0
            if 400 <= status_code < 500:
                logger.error('Client error %s for Steam-ID %s; not retrying.', status_code, steam_id)
                raise
            if attempt == max_retries - 1:
                logger.error('HTTP error for Steam-ID %s (attempt %d/%d): %s', steam_id, attempt + 1, max_retries, e)
                raise
            logger.warning('HTTP error for Steam-ID %s (attempt %d/%d): %s', steam_id, attempt + 1, max_retries, e)
        except requests.exceptions.RequestException as e:
            if attempt == max_retries - 1:
                logger.error('Request failed for Steam-ID %s (attempt %d/%d): %s', steam_id, attempt + 1, max_retries, e)
                raise
            logger.warning('Request failed for Steam-ID %s (attempt %d/%d): %s', steam_id, attempt + 1, max_retries, e)
        time.sleep(2**attempt)

    raise AssertionError('unreachable')


def download_user_data(
    steam_id: int,
    output_folder: Union[str, pathlib.Path],
    steam_api_url: str,
    query_count: int = 0,
    include_free_games: bool = True,
    max_retries: int = 3,
    rate_limits: Optional[dict[str, int]] = None,
) -> tuple[dict[str, Any], int]:
    if max_retries < 1:
        raise ValueError('max_retries must be at least 1')

    if rate_limits is None:
        rate_limits = load_rate_limits()

    library_filename = pathlib.Path(output_folder) / f'{steam_id}.json'

    try:
        with open(library_filename, encoding='utf8') as in_json_file:
            data_as_json = json.load(in_json_file)
        logger.info('Loading data from cache for Steam-ID %s', steam_id)
        return data_as_json, query_count
    except FileNotFoundError:
        pass

    if query_count >= rate_limits['max_num_queries']:
        cooldown_duration = rate_limits['cooldown']
        logger.warning(
            'Number of queries %d reached. Cooldown: %d seconds',
            query_count,
            cooldown_duration,
        )
        time.sleep(cooldown_duration)
        query_count = 0

    logger.info('Downloading and caching data for Steam-ID %s', steam_id)

    data_request: dict[str, Any] = {}
    api_key = load_api_key()
    if api_key is not None:
        data_request['key'] = api_key
    data_request['steamid'] = steam_id
    data_request['include_played_free_games'] = 1 if include_free_games else 0

    data_as_json = fetch_user_data(steam_api_url, data_request, steam_id, max_retries)
    query_count += 1

    if data_as_json:
        with open(library_filename, 'w', encoding='utf8') as cache_json_file:
            json.dump(data_as_json, cache_json_file)
    else:
        logger.warning('Empty response for Steam-ID %s; skipping cache write.', steam_id)

    return data_as_json, query_count


def download_user_library(
    steam_id: int,
    query_count: int = 0,
    include_free_games: bool = True,
    rate_limits: Optional[dict[str, int]] = None,
) -> tuple[dict[str, Any], int]:
    output_folder = get_library_folder(include_free_games)
    steam_api_url = get_steam_api_library_url()

    library_data, query_count = download_user_data(
        steam_id,
        output_folder,
        steam_api_url,
        query_count,
        include_free_games,
        rate_limits=rate_limits,
    )

    return library_data, query_count


def get_steam_api_rate_limits() -> dict[str, int]:
    return load_rate_limits()


def batch_download(include_free_games: bool = True) -> None:
    logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

    member_list = load_member_list()
    rate_limits = load_rate_limits()

    query_count = 0

    for steam_id in member_list:
        try:
            _, query_count = download_user_library(
                steam_id,
                query_count,
                include_free_games,
                rate_limits=rate_limits,
            )
        except requests.exceptions.RequestException as e:
            logger.error('Skipping Steam-ID %s after repeated failures: %s', steam_id, e)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
    include_free_games = True
    batch_download(include_free_games)


if __name__ == '__main__':
    main()
