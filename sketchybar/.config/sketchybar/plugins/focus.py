"""Display cached Focus state. A Focus automation publishes changes, without polling."""
import argparse
import base64
import binascii
from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from uuid import uuid4


# Building Swift's module cache can take more than 30 seconds.
SWIFT_RENDER_TIMEOUT = 120
PNG_HEADER = b'\x89PNG\r\n\x1a\n'

MODES = (
    ('dnd', 'do not disturb', 'moon.fill', '8e80ff'),
    ('silence', 'silence', 'curlybraces', '8b929e'),
    ('in-class', 'in class', 'building.2.fill', 'f39b45'),
    ('work', 'work', 'books.vertical.fill', '8879ff'),
    ('sleep', 'sleep', 'sunset.fill', '27a5ff'),
)


# Exact PNG fingerprints of this setup's five verified Shortcuts glyphs.
# Unknown or changed glyphs retain their supplied image instead of guessing a mode.
NATIVE_FOCUS_IMAGES = {
    '6354eeab8f80155083e2ad1c5b1840aaa76ca6ec24a28b15c54b640f1e17aa18': 'moon.fill',
    'be5f7311b627b73d5ed78b886017764886d1d9b7ca0857c707d128e7ab663891': 'building.2.fill',
    '99f9220449cb9d270ac2853a9b823ea3e79d5415851799ee4f888bbc606ab41d': 'curlybraces',
    '8e1e3427300cf3ebb4a9cd635ebc63a05488a3cc71d402e85d79af061e5d17a0': 'sunset.fill',
    '2cbc3ac6f29e10388b159b3e4b81e5c75798737ed7f7a348d5f6d914520d484b': 'books.vertical.fill',
}


def cache_folder():
    folder = Path.home() / 'Library/Caches/sketchybar-focus'
    folder.mkdir(mode=0o700, exist_ok=True)
    return folder


def render(source, value, key_bytes, *, cached_only=False):
    try:
        key = hashlib.sha256(key_bytes + source.read_bytes()).hexdigest()
        image = cache_folder() / (key + '.png')
        if not image.exists():
            if cached_only:
                return None
            subprocess.run(['/usr/bin/swift', str(source), value, str(image)], check=True,
                           capture_output=True, timeout=SWIFT_RENDER_TIMEOUT)
        return image
    except (OSError, subprocess.SubprocessError):
        return None


def render_symbol(symbol, *, cached_only=False):
    return render(Path(__file__).with_name('focus_symbol.swift'), symbol, symbol.encode(),
                  cached_only=cached_only)


def render_badge(symbol, selected_color=None, *, cached_only=False):
    value = symbol + '\t' + (selected_color or '929aa56b')
    return render(Path(__file__).with_name('focus_badge.swift'), value, value.encode(),
                  cached_only=cached_only)


def render_image(image):
    return render(Path(__file__).with_name('focus_image.swift'), str(image), image.read_bytes())


def known_symbol(image):
    try:
        return NATIVE_FOCUS_IMAGES.get(hashlib.sha256(image.read_bytes()).hexdigest())
    except OSError:
        return None


def native_image(image, *, cached_only=False):
    symbol = known_symbol(image)
    return (render_symbol(symbol, cached_only=cached_only) or image) if symbol else image


def active_mode(saved):
    if saved['state'] != 'on':
        return None
    name = saved.get('mode')
    if name:
        return next((key for key, label, _, _ in MODES if label == name.casefold()), None)
    symbol = known_symbol(saved['image']) if saved['image'] else None
    return next((key for key, _, glyph, _ in MODES if glyph == symbol), None)


def read_focus():
    try:
        saved = json.loads((cache_folder() / 'state.json').read_text())
        if saved['version'] != 1 or saved['state'] not in ('on', 'off', 'unavailable'):
            raise ValueError('Unsupported Focus state.')
        image, revision, mode = None, None, None
        if saved['state'] == 'on':
            revision, mode = saved.get('revision'), saved.get('mode')
            if any(value is not None and not isinstance(value, str) for value in (revision, mode)):
                raise ValueError('Invalid Focus update identifier or mode.')
            if saved.get('image'):
                candidate = Path(saved['image'])
                if candidate.parent == cache_folder() and valid_png(candidate):
                    image = candidate
            if image is None and not revision:
                raise ValueError('Missing or invalid legacy Focus icon.')
        return {'state': saved['state'], 'image': image, 'revision': revision, 'mode': mode}
    except (OSError, ValueError, KeyError, TypeError):
        return {'state': 'unavailable', 'image': None, 'revision': None, 'mode': None}


def valid_png(image):
    try:
        with image.open('rb') as source:
            return source.read(len(PNG_HEADER)) == PNG_HEADER
    except OSError:
        return False


@contextmanager
def state_lock():
    folder = cache_folder()
    with (folder / 'publish.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield folder


def publish_state(saved, *, expected_revision=None):
    with state_lock() as folder:
        if expected_revision is not None and read_focus()['revision'] != expected_revision:
            return False
        record = {'version': 1, **saved, 'image': str(saved['image']) if saved['image'] else None}
        with tempfile.NamedTemporaryFile(mode='w', dir=folder, delete=False) as temporary:
            json.dump(record, temporary)
        try:
            os.replace(temporary.name, folder / 'state.json')
        finally:
            Path(temporary.name).unlink(missing_ok=True)
    try:
        subprocess.run([os.environ.get('BAR_NAME', 'sketchybar'), '--trigger', 'focus_changed'],
                       check=True, capture_output=True, timeout=3)
    except (OSError, subprocess.SubprocessError):
        pass  # Keep the state even when SketchyBar is stopped or restarting.
    return True


def start_focus(mode=None):
    revision = uuid4().hex
    publish_state({'state': 'on', 'image': None, 'mode': mode, 'revision': revision})
    return revision


def complete_focus(raw, revision):
    saved = read_focus()
    if not revision or saved['revision'] != revision:
        return
    image = None
    if valid_png(raw):
        try:
            image = render_image(raw)
        except OSError:
            pass
    if image is None:
        publish_state({**saved, 'error': 'Focus icon conversion failed.'}, expected_revision=revision)
        return
    # Use the supplied bitmap as soon as it is ready. Optional graphics may take longer.
    saved['image'] = image
    if not publish_state(saved, expected_revision=revision):
        return
    native_image(image)
    selected = active_mode(saved)
    for key, _, symbol, color in MODES:
        if read_focus()['revision'] != revision:
            return
        if render_badge(symbol, color if key == selected else None) is None:
            break  # Leave the picker usable if Swift cannot build its cache.
    publish_state(saved, expected_revision=revision)


def publish_focus(raw=None):
    """Accept the original one-step shortcut until its recipe is updated."""
    if raw is None:
        publish_state({'state': 'off', 'image': None})
    elif valid_png(raw):
        complete_focus(raw, start_focus())
    else:
        publish_state({'state': 'unavailable', 'image': None,
                       'error': 'The Focus automation did not provide PNG data.'})


def publish_image_bytes(data, revision=None):
    """Read binary PNG input from Shortcuts, rather than interpreting it as a path."""
    with tempfile.TemporaryDirectory(prefix='input-', dir=cache_folder()) as temporary:
        raw = Path(temporary) / 'focus.png'
        raw.write_bytes(data)
        if revision is None:
            publish_focus(raw)
        else:
            complete_focus(raw, revision)


def complete_from_stdin(data):
    revision, _, payload = data.partition(b'\n')
    try:
        text = revision.strip().decode('ascii')
        image = base64.b64decode(b''.join(payload.split()), validate=True)
    except (UnicodeDecodeError, binascii.Error):
        return  # The on state and fallback remain available.
    if text:
        publish_image_bytes(image, text)


def display_arguments(focus, image):
    visible = focus['state'] == 'on'
    arguments = ['drawing=' + ('on' if visible else 'off'), 'label.drawing=off']
    if not visible:
        arguments += ['popup.drawing=off']
    if image:
        arguments += ['icon.drawing=off', 'background.drawing=on', 'background.image=' + str(image),
                      'background.image.drawing=on']
    else:
        arguments += ['icon=☾' if visible else 'icon=?', 'icon.drawing=on',
                      'background.drawing=off', 'background.image.drawing=off']
    return arguments


def display_image(focus):
    """Prefer the cached glyph of the named mode, so an update never shows the moon first."""
    symbol = next((glyph for key, _, glyph, _ in MODES if key == active_mode(focus)), None)
    image = render_symbol(symbol, cached_only=True) if symbol else None
    if image or not focus['image']:
        return image
    return native_image(focus['image'], cached_only=True)


def main(name='focus'):
    # A popup click's inherited NAME must never redirect bar state to a mode row.
    with state_lock():
        focus = read_focus()
        image = display_image(focus)
        subprocess.run([os.environ.get('BAR_NAME', 'sketchybar'), '--set', name,
                        *display_arguments(focus, image)], check=True, timeout=3)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    publish = parser.add_mutually_exclusive_group()
    publish.add_argument('--image', type=Path, help='Publish the PNG from the Focus automation.')
    publish.add_argument('--stdin', action='store_true', help='Publish PNG bytes from standard input.')
    publish.add_argument('--off', action='store_true', help='Publish that no Focus is enabled.')
    publish.add_argument('--start', action='store_true', help='Read the active mode from stdin and print its update identifier.')
    publish.add_argument('--complete', action='store_true', help='Read an update identifier and a Base64 PNG from stdin.')
    arguments = parser.parse_args()
    if arguments.stdin:
        publish_image_bytes(sys.stdin.buffer.read())
    elif arguments.start:
        print(start_focus(sys.stdin.read().strip()))
    elif arguments.complete:
        complete_from_stdin(sys.stdin.buffer.read())
    elif arguments.image is not None or arguments.off:
        publish_focus(arguments.image)
    else:
        main()
