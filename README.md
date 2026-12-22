# dotfiles

My personal macOS setup. I keep these files as a reference for the next time I set up a Mac.

![Rex running Fastfetch on the left, with the Obsidian graph above Helium on the right. SketchyBar spans the top of the desktop.](assets/layout.png)

## Setting up a new Mac

This is the order I'd configure my tools. Each link points to the settings I use or instructions for applying them.

| # | Tool | What it does | What's included |
|---:|---|---|---|
| 01 | [Homebrew](brew/.Brewfile) | Installs command line tools and Mac apps. | My list of taps, formulae, casks, and fonts. |
| 02 | [Git](git/) | Tracks changes to my projects. | Global preferences, GitHub URL rewriting, and ignore rules. |
| 03 | [GNU Stow](.stowrc) | Links files from this repo into my home directory. | The `--no-folding` option keeps directories separate and links individual files. |
| 04 | [macOS](macos/defaults.sh) | Controls how the desktop and input devices behave. | A script for the Dock, Finder, trackpad, screenshots, menu bar, keyboard, and appearance. |
| 05 | [Fonts](fonts/) | Provide the typefaces and icons I use across apps. | Fira Code, Fira Code Nerd Font, IBM Plex Mono, and their licenses. |
| 06 | [Wallpapers](wallpapers/) | Set the desktop background. | Seven images with sources and credits. |
| 07 | [Neovim](neovim/.config/nvim/init.lua) | Edits text in the terminal. | My leader key and indentation settings. |
| 08 | [Zsh](zsh/) | Runs my interactive shell. | Oh My Zsh plugins, the Powerlevel10k prompt, and Neovim as the default editor. |
| 09 | [Rex](rex/) | Organizes terminal sessions, tabs, and panes. | Lua keybindings, shortcuts, themes, and appearance settings. |
| 10 | [Fastfetch](fastfetch/.config/fastfetch/config.jsonc) | Shows system information in the terminal. | A rainbow Apple logo, Dracula colors, Nerd Font icons, and a list of my daily tools. |
| 11 | [AeroSpace](aerospace/.aerospace.toml) | Tiles windows and switches workspaces from the keyboard. | Layouts, gaps, shortcuts, and workspace events for SketchyBar. |
| 12 | [SketchyBar](sketchybar/.config/sketchybar/) | Replaces the macOS menu bar. | Plugins for workspaces, app menus, Focus, battery, volume, the calendar, and sleep prevention. |
| 13 | [Helium](helium/) | Browses the web with separate profiles. | Profile colors, vertical tab settings, and shortcuts. |
| 14 | [Obsidian](obsidian/) | Organizes linked Markdown notes in a vault. | Editor settings, hotkeys, graph preferences, plugin lists, and setup instructions. |
| 15 | [Obsifetch](obsidian/.obsidian/snippets/obsifetch.css) | Displays vault statistics inside Obsidian. | A plum and deep indigo CSS snippet with IBM Plex Mono and a two-tone ASCII emblem. |
| 16 | [Anki](anki/add-ons.md) | Schedules flashcard reviews with spaced repetition. | My add-ons, AnkiWeb links, and installation codes. |
| 17 | [AGENTS.md](agents/.config/agents/AGENTS.md) | Gives coding agents shared instructions. | My writing preferences, coding conventions, and Git workflow. |
| 18 | [Codex](agents/.codex/) | Runs OpenAI's coding agent. | A symbolic link to the shared instructions. |
| 19 | [Claude Code](claude/) | Runs Anthropic's coding agent. | Settings, hooks, and instructions. I also keep my Claude Chat preferences here. |
| 20 | [OpenCode](opencode/) | Runs a coding agent in the terminal. | Shared instructions, MCP server settings, and interface preferences. |
| 21 | [Skills](skills/skill-lock.json) | Give agents reusable workflows. | A lockfile with my installed skills and their sources. |

## Using individual configurations

I use [GNU Stow](https://www.gnu.org/software/stow/) for packages that mirror my home directory.
For example, `fastfetch/.config/fastfetch/config.jsonc` links to `~/.config/fastfetch/config.jsonc`.

Clone the repo and preview the links for Fastfetch.

```sh
git clone https://github.com/ishankunam/dotfiles.git ~/dotfiles
cd ~/dotfiles
brew install stow fastfetch
stow --simulate --verbose --target="$HOME" fastfetch
```

If the preview shows no conflicts, create the link and run Fastfetch.

```sh
stow --target="$HOME" fastfetch
fastfetch
```

I use a Nerd Font for the icons. The `custom` entries name my preferred apps. Edit them to match your setup.

Some directories need manual setup. Follow the [Obsidian instructions](obsidian/README.md) to copy the vault settings or install only the Obsifetch snippet.
Review the [macOS script](macos/defaults.sh) before running it.

## Archive

I keep my previous configurations for [Ghostty](archive/ghostty/), [tmux](archive/tmux/), and [VS Code](archive/vscode/) here.
