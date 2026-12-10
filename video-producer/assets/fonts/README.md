# Bundled fonts (SIL Open Font License 1.1)
Latin subset (covers Spanish: á é í ó ú ñ ü ¿ ¡), taken from the Fontsource npm packages.

| File | Family | Use in the motion engine |
|---|---|---|
| Anton-400.woff2 | Anton | `display`: headlines, big numbers |
| BarlowCondensed-600…800.woff2 | Barlow Condensed | `body`: kickers, notes, card text |
| Oswald-700.woff2 | Oswald | `caption`: word-by-word subtitles |
| Inter-500…800.woff2 | Inter | `ui`: labels, forms, small print |

Only the weights the engine uses are bundled; a missing weight falls back to the nearest one.
Licences: `OFL-*.txt`. A project can add its own brand fonts in motion.json `fonts`.
