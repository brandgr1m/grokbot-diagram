# Bundled fonts

| File | Font | License |
|---|---|---|
| `Geist.woff2` | Geist 1.800 (variable, subset) | SIL OFL 1.1 — see `OFL-Geist.txt` |
| `JetBrainsMono.woff2` | JetBrains Mono (variable, subset) | SIL OFL 1.1 — see `OFL-JetBrainsMono.txt` |

Both files are Latin subsets of the upstream fonts in WOFF2, unchanged otherwise (`Geist.woff2` is the Fontsource Latin build). `build.py` embeds them into each generated diagram as data URIs.
| `Newsreader.woff2`, `Newsreader-Italic.woff2` | Newsreader (variable, Latin subset) | SIL OFL 1.1 — see `OFL-Newsreader.txt` |
| `IBMPlexMono-Regular.woff2`, `IBMPlexMono-Medium.woff2` | IBM Plex Mono (Latin subset) | SIL OFL 1.1 — see `OFL-IBMPlexMono.txt` |

The Newsreader and IBM Plex Mono files are used by `--theme print`.
