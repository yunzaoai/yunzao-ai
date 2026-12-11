# Models

Do not read model parameters from this file. Run:

```
python scripts/yunzao.py models
```

It lists the models the current key can use, with the allowed `resolution`, `ratio`, `duration`, `mode_type` and reference limits for each one.

The parameter table comes from, in order:

1. The server: `<base url>/skill/models.json` (override with env `YUNZAO_MODELS_URL`).
2. A local cache at `~/.yunzao/models_cache.json`, saved after each successful server read.
3. The copy bundled with this skill: `references/models.json`.

The output field `table_source` says which one was used (`server`, `cache`, `bundled`).

For the skill maintainer: edit `references/models.json`, then upload the same file to the server path above. Users get the change on their next `models` run without reinstalling the skill.
