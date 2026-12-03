import csv
import json
import logging
import math
from typing import Any, Optional

import steamspypi

from steam_groups import get_library_folder, load_member_list

logger = logging.getLogger(__name__)


def load_user_data(steam_id: int, data_folder: str, verbose: bool = False) -> dict[str, Any]:
    data_filename = data_folder + str(steam_id) + '.json'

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
    data_folder: Optional[str] = None,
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

            try:
                data[app_id]['num_players_forever'] += 1
                data[app_id]['playtime_forever'] += playtime_forever
            except KeyError:
                data[app_id] = {}
                data[app_id]['num_players_forever'] = 1
                data[app_id]['playtime_forever'] = playtime_forever

                data[app_id]['num_players_2weeks'] = 0
                data[app_id]['playtime_2weeks'] = 0

            try:
                playtime_2weeks = game['playtime_2weeks']
            except KeyError:
                continue

            data[app_id]['num_players_2weeks'] += 1
            data[app_id]['playtime_2weeks'] += playtime_2weeks

    return data


def compute_ranking(data: dict[int, dict[str, int]], criterion: Optional[str] = None) -> list[int]:
    if criterion is None:
        criterion = 'num_players_forever'

    ranking = sorted(data.keys(), key=lambda x: data[x][criterion], reverse=True)

    return ranking


def export_to_json(data: dict[int, dict[str, int]], filename: str = 'data/aggregated_stats.json') -> None:
    serializable = {str(k): v for k, v in data.items()}
    with open(filename, 'w', encoding='utf8') as f:
        json.dump(serializable, f, indent=2, ensure_ascii=False)
    logger.info('Exported aggregated stats to %s', filename)


def export_to_csv(data: dict[int, dict[str, int]], filename: str = 'data/aggregated_stats.csv') -> None:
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
) -> None:
    steamspy_data = steamspypi.load()

    counter = 1

    width = 1 + math.floor(math.log10(max_ranking_length))

    if criterion == 'playtime_forever':
        title = 'The most played games ever'
    elif criterion == 'num_players_forever':
        title = 'The games with the highest number of owners'
    elif criterion == 'playtime_2weeks':
        title = 'The most played games during the first two weeks of July'
    else:
        if not (criterion == 'num_players_2weeks'):
            raise AssertionError()
        title = 'The games which were started by the highest number of people during the first two weeks of July'

    logger.info('\n%s\n', title)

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

        logger.info('%*d. %s (%s=%d)', width, counter, hyperlink, criterion, criterion_value)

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

    criteria = [
        'playtime_forever',
        'num_players_forever',
        'playtime_2weeks',
        'num_players_2weeks',
    ]

    for criterion in criteria:
        ranking = compute_ranking(data, criterion)
        print_ranking(ranking, data, criterion, max_ranking_length)


def main() -> bool:
    logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
    include_free_games = True
    max_ranking_length = 1000
    print_every_ranking(include_free_games, max_ranking_length, export=True)
    return True


if __name__ == '__main__':
    main()
