# Steam Groups
 
[![Build status][build image]][build]
[![Code coverage][codecov image]][codecov]

> Disclaimer: you have to fill in your own API key in `data/api_key.txt`, or in the environment variable `API_KEY`.

This repository contains code to analyze the libraries of members of Steam groups.

## Requirements

-   Install the latest version of [Python 3.X](https://www.python.org/downloads/).
-   Install the required packages:

```bash
pip install -r requirements.txt
```

## Usage

-   Download the list of members of the Steam group of interest. (cf. `data/README.md`)
-   Download your private Steam API key (cf. `data/README.md`)
-   Call the Python script `steam_groups.py`

```bash
python steam_groups.py
```

-   Call the Python script `aggregate_stats.py`

```bash
python aggregate_stats.py
```

## Configuration

-   The Steam API key is read from `data/api_key.txt`, or from the `API_KEY` environment variable if the file is missing. `data/api_key.txt` is git-ignored: never commit your private key.
-   Rate limits can be adjusted in `data/config.json` (optional):

```json
{
  "max_num_queries": 150,
  "cooldown": 310
}
```

`max_num_queries` is the number of API queries performed before a cooldown of `cooldown` seconds is applied. If the file is missing, the defaults shown above are used.

## Output

-   `steam_groups.py` caches each member's library in `data/library_with_f2p/` (or `data/library/` when free-to-play games are excluded). Empty responses are not cached, and members whose download keeps failing are skipped so the batch can continue.
-   `aggregate_stats.py` prints rankings for several criteria (total playtime, number of owners, playtime during the last two weeks, number of recent players) and exports `data/aggregated_stats.json` and `data/aggregated_stats.csv`. Both are git-ignored.

[build]: <https://github.com/woctezuma/steam-groups/actions>
[build image]: <https://github.com/woctezuma/steam-groups/workflows/Python application/badge.svg?branch=master>

[pyup]: https://pyup.io/repos/github/woctezuma/steam-groups/
[dependency image]: https://pyup.io/repos/github/woctezuma/steam-groups/shield.svg
[python3 image]: https://pyup.io/repos/github/woctezuma/steam-groups/python-3-shield.svg

[codecov]: https://codecov.io/gh/woctezuma/steam-groups
[codecov image]: https://codecov.io/gh/woctezuma/steam-groups/branch/master/graph/badge.svg
