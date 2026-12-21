# Data

This repository contains data required to analyze the libraries of members of the [ResetEra](https://steamcommunity.com/groups/ResetEra/) Steam group.

## List of members

A sample of 1000 Steam-ID of members of this group can be parsed from the following URL:

```https://steamcommunity.com/groups/ResetEra/memberslistxml/?xml=1&p=1```

To build an exhaustive list of members, you will need to:
-   iterate over the page numbers (parameter ```&p=```) of the group,
-   aggregate the samples of 1000 Steam-ID,
-   remove any  duplicate Steam-ID, for instance using [Notepadd++](https://stackoverflow.com/a/3958364) or Python directly.

Save this list to ```data/members_list.txt```.

## Steam API key

To access the libary of a Steam user, you will need your private Steam API key, which can be found at:
```https://steamcommunity.com/dev/apikey```

Save this key to ```data/api_key.txt``` (git-ignored, do not commit it) or set the `API_KEY` environment variable.

## Rate limits

Optional rate limits can be saved to ```data/config.json```:

```json
{
  "max_num_queries": 150,
  "cooldown": 310
}
```

After `max_num_queries` API queries, the script sleeps for `cooldown` seconds before resuming. If the file is missing, these defaults are used.

## Steam library

The most recently played games of a user with Steam-ID STEAMID are available at:

```https://api.steampowered.com/IPlayerService/GetRecentlyPlayedGames/v1/?key=MYAPIKEY&steamid=STEAMID```

The Steam library of a user with Steam-ID STEAMID is available at:

```https://api.steampowered.com/IPlayerService/GetOwnedGames/v1/?key=MYAPIKEY&steamid=STEAMID```

The Steam library, with free-to-play games, of a user with Steam-ID STEAMID is available at:

```https://api.steampowered.com/IPlayerService/GetOwnedGames/v1/?key=MYAPIKEY&steamid=STEAMID&include_played_free_games=1```
