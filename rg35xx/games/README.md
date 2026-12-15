# Bundled games

These are the original, unmodified game files used by `rg35xx/apps.json`.
Keeping them in the repository lets disk-image builds run without downloading
games from Willus. Other apps can still use `url` references.

| File | Bytes | SHA-256 |
| --- | ---: | --- |
| [13GHOSTS.CMD](13GHOSTS.CMD) | 32000 | `3ac9080f984cc865918f4068862ff5cfb9dbc349a20cc8b7c2f84a62ab8526fd` |
| [SCARFMAN.CMD](SCARFMAN.CMD) | 16896 | `cd5b7879ca603392ef00a30f6ea8975dc303f933567ddac0af247d721c8fc4fc` |
| [VALKYRIE.BAS](VALKYRIE.BAS) | 14845 | `3acdfd3b2dda98bcb9cd74c6d33c8f4a5d093347f800bbc07bff5b37308bf80e` |

Archive sources:

- [13 Ghosts](https://willus.com/trs80/?-d+-a+13+-p+5+-f+1)
- [Scarfman](https://willus.com/trs80/?-d+-a+13+-p+11722+-f+7)
- [Valkyrie](https://willus.com/trs80/?-d+-a+13+-p+15195+-f+1)

Valkyrie is tokenized BASIC with embedded machine code. Its binary bytes and
`.BAS` extension must be preserved; a BASIC text listing is not a substitute.
