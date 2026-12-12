"""Event-driven Focus picker. Shortcuts performs the actual macOS Focus toggle."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import shlex
import subprocess

import focus
from focus import MODES, active_mode, render_badge as badge


PREFIX = 'focus.mode.'
WHITE = '0xfff5f6f8'
PURPLE = '0xffbd93f9'


def bar(*arguments, query=False):
    result = subprocess.run([os.environ.get('BAR_NAME', 'sketchybar'), *arguments],
                            check=True, capture_output=True, text=True, timeout=3)
    return json.loads(result.stdout) if query else None


def command(*arguments):
    return shlex.join([str(Path(__file__).with_name('focus_menu.sh')), *arguments])


def refresh():
    """Reconcile popup rows and badges, including visibility after stale updates."""
    with (focus.cache_folder() / 'menu.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        existing = set(bar('--query', 'bar', query=True)['items'])
        selected = active_mode(focus.read_focus())
        arguments = []
        for identifier, name, symbol, color in MODES:
            item = PREFIX + identifier
            image = badge(symbol, color if identifier == selected else None, cached_only=True)
            if item not in existing:
                arguments += ['--add', 'item', item, 'popup.focus',
                              '--subscribe', item, 'mouse.entered', 'mouse.exited']
            arguments += ['--set', item, 'drawing=on',
                          'width=236', 'padding_left=6', 'padding_right=6',
                          'icon=' + ('✓' if not image and identifier == selected else ''),
                          'icon.width=24', 'icon.drawing=on',
                          'icon.padding_left=7', 'icon.padding_right=0',
                          'icon.background.color=0x00000000',
                          'icon.background.image.scale=0.5',
                          'label=' + name, 'label.drawing=on',
                          'label.font=SF Pro:Regular:13.0', 'label.color=' + WHITE,
                          'label.padding_left=8', 'label.padding_right=7',
                          'background.color=0x29bd93f9',
                          'background.image.drawing=off',
                          'background.height=24', 'background.corner_radius=5',
                          'background.border_width=0',
                          'background.padding_left=6', 'background.padding_right=6',
                          'update_freq=0', 'updates=on',
                          'script=' + command('hover'),
                          'click_script=' + command('select', identifier),
                          # Setting a background color enables it, so clear it last.
                          'background.drawing=off']
            if image:
                arguments += ['icon.background.drawing=on', 'icon.background.image=' + str(image),
                              'icon.background.image.drawing=on']
            else:
                arguments += ['icon.background.drawing=off', 'icon.background.image.drawing=off']
        if arguments:
            bar(*arguments)


def close():
    arguments = ['--set', 'focus', 'popup.drawing=off']
    for mode in MODES:
        arguments += ['--set', PREFIX + mode[0], 'background.drawing=off', 'label.color=' + WHITE]
    bar(*arguments)


def toggle():
    with focus.state_lock():
        if focus.read_focus()['state'] != 'on':
            close()
            return
        refresh()
        arguments = ['--set', 'focus', 'popup.drawing=toggle']
        for mode in MODES:
            arguments += ['--set', PREFIX + mode[0], 'background.drawing=off', 'label.color=' + WHITE]
        bar(*arguments)


def hover():
    item = os.environ.get('NAME', '')
    if item not in {PREFIX + mode[0] for mode in MODES}:
        return
    entered = os.environ.get('SENDER') == 'mouse.entered'
    bar('--set', item, 'background.drawing=' + ('on' if entered else 'off'),
        'label.color=' + (PURPLE if entered else WHITE))


def select(identifier):
    mode = next((mode for mode in MODES if mode[0] == identifier), None)
    if mode is None:
        raise ValueError('Unknown Focus mode.')
    close()
    attempted = False
    try:
        with (focus.cache_folder() / 'switch.lock').open('a') as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return  # Ignore repeated clicks while a previous toggle is running.
            attempted = True
            subprocess.run(['/usr/bin/shortcuts', 'run', 'SketchyBar Focus: ' + mode[1]],
                           check=True, capture_output=True, timeout=30)
    finally:
        if attempted:
            # Read the actual state after releasing the switch lock.
            subprocess.run(['/usr/bin/shortcuts', 'run', 'SketchyBar Focus'],
                           check=True, capture_output=True, timeout=focus.SWIFT_RENDER_TIMEOUT + 30)
            focus.main('focus')
            refresh()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('refresh', 'toggle', 'close', 'hover', 'select'))
    parser.add_argument('mode', nargs='?', choices=[mode[0] for mode in MODES])
    arguments = parser.parse_args()
    if arguments.action == 'select':
        if arguments.mode is None:
            parser.error('select requires a mode')
        select(arguments.mode)
    else:
        globals()[arguments.action]()
