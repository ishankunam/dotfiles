# Obsidian
This directory contains a snapshot of my Obsidian vault settings. Copy the files into your vault to keep its settings independent of this repo.

![my setup](obsidian.png)

## File Structure
| Path | Purpose |
| --- | --- |
| `.obsidian/app.json` | editor & general settings |
| `.obsidian/appearance.json` | theme, accent color, ribbon |
| `.obsidian/hotkeys.json` | custom hotkeys |
| `.obsidian/graph.json` | graph view settings |
| `.obsidian/page-preview.json` | page preview settings |
| `.obsidian/core-plugins.json` | enabled core plugins |
| `.obsidian/community-plugins.json` | enabled community plugins |
| `.obsidian/themes/Baseline/manifest.json` | active theme (**Baseline**) |
| `.obsidian/snippets/obsifetch.css` | Plum and deep indigo styling for Obsifetch |

## Obsifetch only

1. Install [IBM Plex Mono](../fonts/ibm-plex-mono/) and enable the [Obsifetch](https://github.com/tabibyte/obsifetch) community plugin.
2. Copy [obsifetch.css](.obsidian/snippets/obsifetch.css) into your vault's `.obsidian/snippets/` folder.
3. Open **Settings → Appearance → CSS snippets**. Refresh the list and enable **obsifetch**.
4. Open the command palette and search for **Obsifetch** to display your vault statistics.

I tested this snippet with Obsifetch 1.3.2. The icons follow the plugin's row order.
The snippet hides the ASCII emblem in narrow windows. Disable the snippet to restore the plugin's default appearance.

## Full vault setup

### Agent-Assisted
Point your agent (e.g., Claude Code, Codex, OpenCode) at this folder with the following prompt:

> Replicate the Obsidian setup in this folder for my vault.
> 1. Find my vault's `.obsidian/` directory (ask me if unsure), and back it up first.
> 2. Merge the top-level JSON settings into my vault. Preserve my workspaces, bookmarks, and existing CSS snippets.
> 3. Install the community plugins named in `community-plugins.json` and the **Baseline** theme (from `themes/Baseline/manifest.json`); enable the core plugins listed in `core-plugins.json`.
> 4. Install IBM Plex Mono and copy the Obsifetch snippet as described above. Copy all settings files without symlinks.

### Manual
1. Back up your vault's `.obsidian/` directory.
2. Install the plugins in [community-plugins.json](.obsidian/community-plugins.json) and the **Baseline** theme.
3. Merge the top-level JSON files into your vault's `.obsidian/` directory. Preserve your workspace files and bookmarks.
4. Follow the Obsifetch instructions above. The other snippet names in `appearance.json` refer to local files outside this snapshot.
5. Restart Obsidian.
