import csv
import json
import logging
import pathlib
from typing import Any, Optional, Union

import steamspypi

from steam_groups import get_library_folder, load_member_list

logger = logging.getLogger(__name__)

RANKING_CRITERIA = (
    'playtime_forever',
    'num_players_forever',
    'playtime_2weeks',
    'num_players_2weeks',
)

CRITERION_TITLES = {
    'playtime_forever': 'The most played games ever',
    'num_players_forever': 'The games with the highest number of owners',
    'playtime_2weeks': 'The most played games during the last two weeks',
    'num_players_2weeks': 'The games started by the highest number of people during the last two weeks',
}


def load_user_data(steam_id: int, data_folder: Union[str, pathlib.Path], verbose: bool = False) -> dict[str, Any]:
    data_filename = pathlib.Path(data_folder) / f'{steam_id}.json'

    try:
        with open(data_filename, encoding='utf8') as in_json_file:
            data_as_json = json.load(in_json_file)

        if verbose:
            logger.info('Loading data from cache for Steam-ID %s', steam_id)

    except FileNotFoundError:
        data_as_json = {}

        if verbose:
            logger.warning('No data could be found for Steam-ID %s', steam_id)

    return data_as_json


def batch_load_user_data(
    include_free_games: bool = True,
    data_folder: Optional[Union[str, pathlib.Path]] = None,
    verbose: bool = False,
) -> dict[int, dict[str, int]]:
    if data_folder is None:
        data_folder = get_library_folder(include_free_games)

    data: dict[int, dict[str, int]] = {}

    for steam_id in load_member_list():
        user_data = load_user_data(steam_id, data_folder, verbose)

        if len(user_data) == 0:
            continue

        try:
            game_list = user_data['response']['games']
        except KeyError:
            if verbose:
                logger.info('Steam-ID %s does not share library information.', steam_id)
            game_list = []

        for game in game_list:
            app_id = game['appid']

            playtime_forever = game['playtime_forever']

            stats = data.setdefault(
                app_id,
                {
                    'num_players_forever': 0,
                    'playtime_forever': 0,
                    'num_players_2weeks': 0,
                    'playtime_2weeks': 0,
                },
            )
            stats['num_players_forever'] += 1
            stats['playtime_forever'] += playtime_forever

            playtime_2weeks = game.get('playtime_2weeks')
            if playtime_2weeks is None:
                continue

            stats['num_players_2weeks'] += 1
            stats['playtime_2weeks'] += playtime_2weeks

    return data


def compute_ranking(data: dict[int, dict[str, int]], criterion: Optional[str] = None) -> list[int]:
    if criterion is None:
        criterion = 'num_players_forever'

    if criterion not in RANKING_CRITERIA:
        raise ValueError(f'Unknown criterion {criterion!r}; expected one of {RANKING_CRITERIA}.')

    ranking = sorted(data.keys(), key=lambda x: data[x][criterion], reverse=True)

    return ranking


def export_to_json(
    data: dict[int, dict[str, int]], filename: Union[str, pathlib.Path] = 'data/aggregated_stats.json'
) -> None:
    serializable = {str(k): v for k, v in data.items()}
    with open(filename, 'w', encoding='utf8') as f:
        json.dump(serializable, f, indent=2, ensure_ascii=False)
    logger.info('Exported aggregated stats to %s', filename)


def export_to_csv(
    data: dict[int, dict[str, int]], filename: Union[str, pathlib.Path] = 'data/aggregated_stats.csv'
) -> None:
    if not data:
        logger.warning('No data to export to CSV.')
        return

    fieldnames = ['appid', 'num_players_forever', 'playtime_forever', 'num_players_2weeks', 'playtime_2weeks']

    with open(filename, 'w', encoding='utf8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for app_id, stats in sorted(data.items(), key=lambda x: x[1]['num_players_forever'], reverse=True):
            row = {'appid': app_id, **stats}
            writer.writerow(row)
    logger.info('Exported aggregated stats to %s', filename)


def print_ranking(
    ranking: list[int],
    data: dict[int, dict[str, int]],
    criterion: str,
    max_ranking_length: int = 100,
    steamspy_data: Optional[dict[str, Any]] = None,
) -> None:
    if criterion not in CRITERION_TITLES:
        raise ValueError(f'Unknown criterion {criterion!r}; expected one of {RANKING_CRITERIA}.')

    if steamspy_data is None:
        steamspy_data = steamspypi.load()

    print(f'\n{CRITERION_TITLES[criterion]}\n')

    width = len(str(max_ranking_length))

    counter = 1
    for app_id in ranking:
        if counter > max_ranking_length:
            break

        app_id_str = str(app_id)

        try:
            game_name = steamspy_data[app_id_str]['name']
            store_url = 'https://store.steampowered.com/app/'
        except KeyError:
            game_name = 'redacted'
            store_url = 'https://steamdb.info/app/'

        hyperlink = '[' + game_name + '](' + store_url + app_id_str + ')'

        criterion_value = data[app_id][criterion]

        print(f'{counter:>{width}}. {hyperlink} ({criterion}={criterion_value})')

        counter += 1


def print_every_ranking(
    include_free_games: bool = True,
    max_ranking_length: int = 100,
    export: bool = False,
) -> None:
    data = batch_load_user_data(include_free_games)

    if export:
        export_to_json(data)
        export_to_csv(data)

    steamspy_data = steamspypi.load()

    for criterion in RANKING_CRITERIA:
        ranking = compute_ranking(data, criterion)
        print_ranking(ranking, data, criterion, max_ranking_length, steamspy_data)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
    include_free_games = True
    max_ranking_length = 1000
    print_every_ranking(include_free_games, max_ranking_length, export=True)


if __name__ == '__main__':
    main()
