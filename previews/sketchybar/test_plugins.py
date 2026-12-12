"""Fixture checks. No native service calls or Focus database access."""
import base64
import contextlib
import fcntl
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import shlex
import subprocess
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

PLUGINS = Path(__file__).resolve().parents[2] / 'sketchybar/.config/sketchybar/plugins'


def module(name):
    spec = importlib.util.spec_from_file_location(name, PLUGINS / (name + '.py'))
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


workspaces, focus, caffeine = module('workspaces'), module('focus'), module('caffeine')
with patch.dict(sys.modules, {'focus': focus}):
    focus_menu = module('focus_menu')


class Plugins(unittest.TestCase):
    def test_config_commands_without_contacting_services(self):
        script = 'sketchybar(){ printf "%s\\0" "$@"; printf "\\1"; }; source "$1"'
        config = PLUGINS.parent / 'sketchybarrc'
        result = subprocess.run(['/bin/bash', '-c', script, 'fixture', str(config)], env={'CONFIG_DIR': '/fixture', 'PATH': '/usr/bin:/bin'}, capture_output=True, check=True)
        commands = [command.decode().split('\0')[:-1] for command in result.stdout.split(b'\1') if command]
        flat = [argument for command in commands for argument in command]
        self.assertNotIn('battery', flat)
        self.assertNotIn('volume', flat)
        self.assertNotIn('yabai', flat)
        self.assertNotIn('chevron', flat)
        self.assertIn('label.font=IBM Plex Mono:Medium:14.0', flat)
        self.assertIn(['--set', 'clock', 'update_freq=10', 'icon.drawing=off'], [flat[i:i+4] for i in range(len(flat))])
        self.assertIn(['--add', 'bracket', 'status', 'caffeine', 'focus'], [flat[i:i+5] for i in range(len(flat))])
        self.assertIn(['--add', 'bracket', 'clock_group', 'clock'], [flat[i:i+4] for i in range(len(flat))])
        self.assertIn(['--subscribe', 'caffeine', 'system_woke'], [flat[i:i+3] for i in range(len(flat))])
        self.assertIn('update_freq=0', flat)
        self.assertIn(['--subscribe', 'focus', 'focus_changed', 'system_woke', 'mouse.exited.global'], [flat[i:i+5] for i in range(len(flat))])
        self.assertEqual(commands[-1], ['--update'])

    def test_workspace_creation_removal_and_selection(self):
        old = ['application_gap', 'front_app', 'space.31', 'space.32', 'spaces']
        commands = workspaces.reconcile(['1', '3'], '3', old, ['background.height=32'])
        self.assertIn(['--remove', 'space.32'], [commands[i:i+2] for i in range(len(commands))])
        self.assertIn(['--clone', 'space.33', 'workspace_template'], [commands[i:i+3] for i in range(len(commands))])
        self.assertIn(['--set', 'space.33', 'background.drawing=on'], [commands[i:i+3] for i in range(len(commands))])
        moved = [commands[i+1] for i, value in enumerate(commands) if value == '--move']
        self.assertEqual(moved, ['space.31', 'space.33'])
        for i, value in enumerate(commands):
            if value == '--move':
                self.assertEqual(commands[i+3], 'application_gap')
        self.assertIn(['--set', 'space.33', 'background.drawing=on', 'icon.highlight=on'], [commands[i:i+4] for i in range(len(commands))])
        self.assertIn(['--set', 'space.31', 'background.drawing=off', 'icon.highlight=off'], [commands[i:i+4] for i in range(len(commands))])
        stable = workspaces.reconcile(['1', '3'], '1', ['space.31', 'space.33', 'spaces'], [])
        self.assertNotIn('--clone', stable)
        self.assertNotIn('--remove', stable)

    def test_workspace_names_are_shell_quoted(self):
        name = "research ' $(touch /tmp/unwanted)"
        commands = workspaces.reconcile([name], name, [], [])
        click = next(value.split('=', 1)[1] for value in commands if value.startswith('click_script='))
        self.assertEqual(shlex.split(click), ['aerospace', 'workspace', name])
        self.assertRegex(workspaces.item_name(name), r'^space\.[0-9a-f]+$')

    def test_failed_workspace_query_never_mutates_the_bar(self):
        with patch.object(workspaces, 'output', side_effect=OSError('offline')) as output, contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(workspaces.main(), 1)
        output.assert_called_once_with('aerospace', 'list-workspaces', '--all')

    def test_focus_publication_restoration_and_off_without_shortcut_calls(self):
        with tempfile.TemporaryDirectory() as temporary, patch.object(focus, 'cache_folder', return_value=Path(temporary)), patch.object(focus.subprocess, 'run') as run:
            folder = Path(temporary)
            icon = folder / 'logo.png'
            icon.write_bytes(b'\x89PNG\r\n\x1a\nfixture')
            with patch.object(focus, 'render_image', return_value=icon), patch.object(focus, 'render_badge', return_value=None):
                focus.publish_focus(icon)
            self.assertEqual(focus.read_focus()['image'], icon)
            run.assert_called_with(['sketchybar', '--trigger', 'focus_changed'], check=True, capture_output=True, timeout=3)
            focus.publish_focus()
            self.assertEqual(focus.read_focus()['state'], 'off')
            self.assertIsNone(focus.read_focus()['image'])
            self.assertTrue(icon.exists())
            self.assertNotIn('shortcuts', repr(run.call_args_list))

    def test_focus_invalid_missing_or_corrupt_state_never_claims_off(self):
        with tempfile.TemporaryDirectory() as temporary, patch.object(focus, 'cache_folder', return_value=Path(temporary)), patch.object(focus.subprocess, 'run'):
            folder = Path(temporary)
            self.assertEqual(focus.read_focus()['state'], 'unavailable')
            raw = folder / 'invalid.png'
            raw.write_bytes(b'invalid PNG')
            focus.publish_focus(raw)
            self.assertEqual(focus.read_focus()['state'], 'unavailable')
            for contents in ['{', '{"version":2,"state":"off"}', '{"version":1,"state":"on","image":"/missing.png"}', 'null']:
                (folder / 'state.json').write_text(contents)
                self.assertEqual(focus.read_focus()['state'], 'unavailable')

    def test_focus_binary_input_is_rendered_before_temporary_source_is_removed(self):
        with tempfile.TemporaryDirectory() as temporary, patch.object(focus, 'cache_folder', return_value=Path(temporary)), patch.object(focus.subprocess, 'run') as run:
            folder = Path(temporary)
            png = b'\x89PNG\r\n\x1a\nfixture'
            sources = []
            def normalize(raw):
                self.assertEqual(raw.read_bytes(), png)
                sources.append(raw)
                image = folder / 'normalized.png'
                image.write_bytes(png)
                return image
            with patch.object(focus, 'render_image', side_effect=normalize), patch.object(focus, 'render_badge', return_value=None):
                focus.publish_image_bytes(png)
            self.assertFalse(sources[0].exists())
            self.assertEqual(focus.read_focus()['image'], folder / 'normalized.png')
            self.assertEqual(run.call_args.args[0], ['sketchybar', '--trigger', 'focus_changed'])
            focus.publish_image_bytes(b'')
            self.assertEqual(focus.read_focus()['state'], 'unavailable')
            saved = json.loads((folder / 'state.json').read_text())
            self.assertEqual(saved['error'], 'The Focus automation did not provide PNG data.')

    def test_focus_status_survives_a_failed_or_late_icon(self):
        with tempfile.TemporaryDirectory() as temporary, patch.object(focus, 'cache_folder', return_value=Path(temporary)), patch.object(focus.subprocess, 'run') as run:
            revision = focus.start_focus('Work')
            self.assertEqual(focus.read_focus()['mode'], 'Work')
            run.reset_mock()
            focus.main()
            self.assertEqual(run.call_count, 1)
            self.assertIn('drawing=on', run.call_args.args[0])
            self.assertIn('icon=☾', run.call_args.args[0])

            envelope = revision.encode() + b'\n' + base64.b64encode(focus.PNG_HEADER + b'fixture')
            with patch.object(focus, 'render_image', return_value=None):
                focus.complete_from_stdin(envelope)
            self.assertEqual(focus.read_focus()['state'], 'on')
            self.assertIsNone(focus.read_focus()['image'])

            def finish_after_focus_turns_off(raw):
                focus.publish_focus()
                image = Path(temporary) / 'late.png'
                image.write_bytes(raw.read_bytes())
                return image

            with patch.object(focus, 'render_image', side_effect=finish_after_focus_turns_off):
                focus.complete_from_stdin(envelope)
            self.assertEqual(focus.read_focus()['state'], 'off')
            self.assertIsNone(focus.read_focus()['image'])

    def test_focus_state_survives_stopped_bar_and_restores_without_querying_macOS(self):
        with tempfile.TemporaryDirectory() as temporary, patch.object(focus, 'cache_folder', return_value=Path(temporary)):
            with patch.object(focus.subprocess, 'run', side_effect=OSError('bar stopped')):
                focus.publish_focus()
            self.assertEqual(focus.read_focus(), {'state': 'off', 'image': None, 'revision': None, 'mode': None})
            with patch.object(focus.subprocess, 'run') as run:
                focus.main()
                self.assertEqual(run.call_args.args[0], ['sketchybar', '--set', 'focus', 'drawing=off', 'label.drawing=off', 'popup.drawing=off', 'icon=?', 'icon.drawing=on', 'background.drawing=off', 'background.image.drawing=off'])

    def test_focus_rendering_preserves_unknown_state(self):
        for state, expected in [('off', 'drawing=off'), ('on', 'background.image=/fixture/logo.png'), ('unavailable', 'drawing=off')]:
            with tempfile.TemporaryDirectory() as temporary, patch.object(focus, 'cache_folder', return_value=Path(temporary)), patch.object(focus, 'read_focus', return_value={'state': state, 'image': Path('/fixture/logo.png') if state == 'on' else None}), patch.object(focus, 'render_symbol', return_value=Path('/fixture/logo.png')) as render, patch.object(focus.subprocess, 'run') as run:
                focus.main()
                self.assertIn(expected, run.call_args.args[0])
                self.assertIn('label.drawing=off', run.call_args.args[0])
                self.assertNotIn('label=Work', run.call_args.args[0])
                render.assert_not_called()

    def test_missing_symbol_shows_a_generic_focus_logo(self):
        arguments = focus.display_arguments({'state': 'on'}, None)
        self.assertIn('icon=☾', arguments)
        self.assertIn('background.image.drawing=off', arguments)
        self.assertNotIn('label=Custom Focus', arguments)
        self.assertIn('drawing=on', arguments)
        self.assertNotIn('popup.drawing=off', arguments)

    def test_focus_reader_never_uses_a_popup_row_name_from_the_environment(self):
        for state in ('on', 'off', 'unavailable'):
            image = Path('/fixture/logo.png') if state == 'on' else None
            with tempfile.TemporaryDirectory() as temporary, patch.object(focus, 'cache_folder', return_value=Path(temporary)), patch.dict('os.environ', {'NAME': 'focus.mode.work'}), patch.object(focus, 'read_focus', return_value={'state': state, 'image': image}), patch.object(focus, 'native_image', return_value=image), patch.object(focus.subprocess, 'run') as run:
                focus.main()
                self.assertEqual(run.call_args.args[0][1:3], ['--set', 'focus'])

    def test_focus_picker_repairs_an_existing_hidden_work_row(self):
        rows = {focus_menu.PREFIX + mode[0]: {} for mode in focus_menu.MODES}
        rows['focus.mode.work'] = {'drawing': 'off', 'label.drawing': 'off',
                                   'icon': '?', 'background.image.drawing': 'on'}

        def native_bar(*arguments, query=False):
            if query:
                return {'items': list(rows)}
            current = None
            for argument in arguments:
                if argument == '--set':
                    current = None
                elif current is None:
                    current = rows[argument]
                else:
                    key, value = argument.split('=', 1)
                    current[key] = value

        with tempfile.TemporaryDirectory() as temporary, patch.object(focus, 'cache_folder', return_value=Path(temporary)), patch.object(focus_menu, 'bar', side_effect=native_bar), patch.object(focus_menu, 'badge', return_value=Path('/badge.png')), patch.object(focus, 'read_focus', return_value={'state': 'on', 'image': Path('/fixture/work.png')}), patch.object(focus_menu, 'active_mode', return_value='work'), patch.object(focus_menu.subprocess, 'run') as run:
            focus_menu.refresh()
            run.assert_not_called()  # Repairing the menu must not change macOS Focus.
        for identifier, name, *_ in focus_menu.MODES:
            row = rows[focus_menu.PREFIX + identifier]
            self.assertEqual(row['drawing'], 'on')
            self.assertEqual(row['label.drawing'], 'on')
            self.assertEqual(row['label'], name)
            self.assertEqual(row['icon'], '')
            self.assertEqual(row['background.image.drawing'], 'off')
            self.assertEqual(row['background.drawing'], 'off')

    def test_focus_picker_keeps_only_icon_selection_and_hover_background(self):
        with tempfile.TemporaryDirectory() as temporary, patch.object(focus, 'cache_folder', return_value=Path(temporary)), patch.object(focus_menu, 'bar') as bar, patch.object(focus_menu, 'badge', return_value=Path('/badge.png')), patch.object(focus, 'read_focus', return_value={'state': 'off', 'image': None}):
            bar.return_value = {'items': []}
            focus_menu.refresh()
            arguments = bar.call_args.args
            names = [value for value in arguments if value.startswith('label=')]
            self.assertEqual(names, ['label=do not disturb', 'label=silence', 'label=in class', 'label=work', 'label=sleep'])
            self.assertNotIn('background.drawing=on', arguments)
            self.assertIn('background.color=0x29bd93f9', arguments)
            self.assertIn('background.corner_radius=5', arguments)
            self.assertNotIn('update_freq=2', arguments)
            bar.return_value = {'items': [focus_menu.PREFIX + mode[0] for mode in focus_menu.MODES]}
            focus_menu.refresh()
            self.assertNotIn('--add', bar.call_args.args)
            with patch.dict('os.environ', {'NAME': 'focus.mode.work', 'SENDER': 'mouse.entered'}):
                focus_menu.hover()
                self.assertIn('background.drawing=on', bar.call_args.args)
                self.assertIn('label.color=0xffbd93f9', bar.call_args.args)
            with patch.dict('os.environ', {'NAME': 'focus.mode.work', 'SENDER': 'mouse.exited'}):
                focus_menu.hover()
                self.assertIn('background.drawing=off', bar.call_args.args)

    def test_focus_picker_never_opens_when_off_or_unavailable(self):
        for state in ('off', 'unavailable'):
            with tempfile.TemporaryDirectory() as temporary, patch.object(focus, 'cache_folder', return_value=Path(temporary)), patch.object(focus, 'read_focus', return_value={'state': state, 'image': None}), patch.object(focus_menu, 'close') as close, patch.object(focus_menu, 'refresh') as refresh:
                focus_menu.toggle()
                close.assert_called_once()
                refresh.assert_not_called()
        with tempfile.TemporaryDirectory() as temporary, patch.object(focus, 'cache_folder', return_value=Path(temporary)), patch.object(focus, 'read_focus', return_value={'state': 'on', 'image': None, 'mode': 'Work'}), patch.object(focus_menu, 'badge', return_value=None), patch.object(focus_menu, 'bar', return_value={'items': []}) as bar:
            focus_menu.toggle()
            self.assertIn('label=work', bar.call_args_list[-2].args)
            self.assertIn('icon=✓', bar.call_args_list[-2].args)
            self.assertIn('popup.drawing=toggle', bar.call_args.args)
            self.assertEqual(bar.call_args.args.count('background.drawing=off'), 5)

    def test_focus_picker_selects_through_shortcuts_and_reads_actual_result(self):
        with tempfile.TemporaryDirectory() as temporary, patch.object(focus, 'cache_folder', return_value=Path(temporary)), patch.object(focus_menu, 'close') as close, patch.object(focus, 'main') as display, patch.object(focus_menu, 'refresh') as refresh, patch.object(focus_menu.subprocess, 'run') as run:
            with patch.dict('os.environ', {'NAME': 'focus.mode.in-class'}):
                focus_menu.select('in-class')
            close.assert_called_once()
            display.assert_called_once_with('focus')
            refresh.assert_called_once()
            self.assertEqual([call.args[0] for call in run.call_args_list], [
                ['/usr/bin/shortcuts', 'run', 'SketchyBar Focus: in class'],
                ['/usr/bin/shortcuts', 'run', 'SketchyBar Focus']])
            run.reset_mock()
            with self.assertRaises(ValueError):
                focus_menu.select('$(touch /tmp/not-a-mode)')
            run.assert_not_called()
            run.side_effect = [subprocess.CalledProcessError(1, ['shortcuts']), subprocess.CompletedProcess([], 0)]
            with self.assertRaises(subprocess.CalledProcessError):
                focus_menu.select('work')
            self.assertEqual(run.call_args.args[0], ['/usr/bin/shortcuts', 'run', 'SketchyBar Focus'])

    def test_focus_picker_identifies_only_exact_known_glyphs(self):
        with tempfile.TemporaryDirectory() as temporary:
            image = Path(temporary) / 'focus.png'
            image.write_bytes(b'known focus')
            digest = hashlib.sha256(image.read_bytes()).hexdigest()
            with patch.dict(focus.NATIVE_FOCUS_IMAGES, {digest: 'sunset.fill'}, clear=True):
                self.assertEqual(focus_menu.active_mode({'state': 'on', 'image': image}), 'sleep')
                image.write_bytes(b'new or unregistered mode')
                self.assertIsNone(focus_menu.active_mode({'state': 'on', 'image': image}))

    @unittest.skipUnless(sys.platform == 'darwin', 'AppKit requires macOS')
    def test_native_focus_badges_render_at_double_resolution(self):
        with tempfile.TemporaryDirectory() as temporary, patch.object(focus, 'cache_folder', return_value=Path(temporary)):
            for symbol, color in [('moon.fill', None), ('sunset.fill', '27a5ff')]:
                image = focus_menu.badge(symbol, color)
                self.assertIsNotNone(image)
                png = image.read_bytes()
                self.assertEqual(struct.unpack('>II', png[16:24]), (48, 48))
                self.assertEqual(png[25], 6)

    def test_focus_uses_native_symbol_only_for_an_exact_known_image(self):
        with tempfile.TemporaryDirectory() as temporary:
            image = Path(temporary) / 'focus.png'
            image.write_bytes(b'known-focus-image')
            digest = hashlib.sha256(image.read_bytes()).hexdigest()
            native = Path(temporary) / 'native.png'
            with patch.dict(focus.NATIVE_FOCUS_IMAGES, {digest: 'moon.fill'}, clear=True), patch.object(focus, 'render_symbol', return_value=native) as render:
                self.assertEqual(focus.native_image(image), native)
                image.write_bytes(b'another-custom-focus-image')
                self.assertEqual(focus.native_image(image), image)
                render.assert_called_once_with('moon.fill', cached_only=False)

    def test_focus_native_render_failure_preserves_the_supplied_icon(self):
        with tempfile.TemporaryDirectory() as temporary:
            image = Path(temporary) / 'focus.png'
            image.write_bytes(b'known-focus-image')
            digest = hashlib.sha256(image.read_bytes()).hexdigest()
            with patch.dict(focus.NATIVE_FOCUS_IMAGES, {digest: 'moon.fill'}, clear=True), patch.object(focus, 'render_symbol', return_value=None):
                self.assertEqual(focus.native_image(image), image)

    @unittest.skipUnless(sys.platform == 'darwin', 'AppKit requires macOS')
    def test_real_png_bytes_publish_a_normalized_icon_without_contacting_the_bar(self):
        actual_run = subprocess.run
        def run(command, **options):
            if command[0] == 'sketchybar':
                return subprocess.CompletedProcess(command, 0)
            return actual_run(command, **options)
        with tempfile.TemporaryDirectory() as temporary, patch.object(focus, 'cache_folder', return_value=Path(temporary)), patch.object(focus.subprocess, 'run', side_effect=run):
            png = (Path(__file__).parent / 'assets/focus/work.png').read_bytes()
            focus.publish_image_bytes(png)
            saved = focus.read_focus()
            self.assertEqual(saved['state'], 'on')
            self.assertEqual(struct.unpack('>II', saved['image'].read_bytes()[16:24]), (36, 36))
            self.assertFalse(list(Path(temporary).glob('input-*')))

    @unittest.skipUnless(sys.platform == 'darwin', 'AppKit requires macOS')
    def test_real_symbol_render_and_cache_without_a_window(self):
        with tempfile.TemporaryDirectory() as temporary, patch.object(focus, 'cache_folder', return_value=Path(temporary)), patch.object(focus.subprocess, 'run', wraps=subprocess.run) as run:
            image = focus.render_symbol('briefcase.fill')
            self.assertIsNotNone(image)
            png = image.read_bytes()
            self.assertEqual(png[:8], b'\x89PNG\r\n\x1a\n')
            self.assertEqual(struct.unpack('>II', png[16:24]), (36, 36))
            self.assertEqual(focus.render_symbol('briefcase.fill'), image)
            self.assertEqual(run.call_count, 1)
            self.assertIsNone(focus.render_symbol('this.symbol.does.not.exist'))
            with patch.object(focus.subprocess, 'run', wraps=subprocess.run) as normalize:
                normalized = focus.render_image(image)
                self.assertEqual(struct.unpack('>II', normalized.read_bytes()[16:24]), (36, 36))
                self.assertEqual(focus.render_image(image), normalized)
                self.assertEqual(normalize.call_count, 1)

    def test_clock_midnight_noon_and_evening(self):
        source = (PLUGINS / 'clock.sh').read_text()
        for value, expected in [('12:00 AM', '12:00 AM'), ('12:00 PM', '12:00 PM'), ('09:12 PM', '9:12 PM')]:
            script = 'date(){ printf "%s" "$CLOCK_FIXTURE"; }; sketchybar(){ printf "%s\\n" "$@"; }; ' + source
            result = subprocess.run(['/bin/sh', '-c', script], env={'CLOCK_FIXTURE': value, 'NAME': 'clock', 'PATH': '/usr/bin:/bin'}, capture_output=True, text=True, check=True)
            self.assertEqual(result.stdout.splitlines(), ['--set', 'clock', 'label=' + expected])
            self.assertIn("date '+%I:%M %p'", source)

    def test_caffeine_overlapping_sessions_keep_mug_until_last_process_exits(self):
        with tempfile.TemporaryDirectory() as temporary, patch.object(caffeine, 'cache_folder', return_value=Path(temporary)), patch.object(caffeine, 'mug_image', return_value=Path('/fixture/mug.png')), patch.object(caffeine.subprocess, 'run') as run:
            for pids, expected in [({101, 102}, 'on'), ({102}, 'on'), (set(), 'off')]:
                with patch.object(caffeine, 'process_ids', return_value=pids):
                    self.assertEqual(caffeine.refresh(), pids)
                command = run.call_args.args[0]
                self.assertIn('drawing=' + expected, command)
                if pids:
                    self.assertIn('background.image=/fixture/mug.png', command)

    def test_caffeine_failed_process_query_never_hides_the_mug(self):
        with tempfile.TemporaryDirectory() as temporary, patch.object(caffeine, 'cache_folder', return_value=Path(temporary)), patch.object(caffeine.subprocess, 'run') as run:
            run.return_value = subprocess.CompletedProcess([], 2, '', 'Cannot get process list')
            with self.assertRaisesRegex(RuntimeError, 'Cannot get process list'):
                caffeine.refresh()
            self.assertEqual(run.call_count, 1)
            self.assertEqual(run.call_args.args[0][0], '/usr/bin/pgrep')

    def test_caffeine_exit_between_snapshot_and_watch_rechecks_state(self):
        watched = set()
        with patch.object(caffeine, 'refresh', side_effect=[{101}, set()]) as refresh, patch.object(caffeine, 'watch_process', return_value=False):
            caffeine.reconcile(object(), watched)
        self.assertEqual(refresh.call_count, 2)
        self.assertEqual(watched, set())

    def test_caffeine_listener_survives_item_removal_during_reload(self):
        watched = {101}
        unavailable = subprocess.CalledProcessError(1, ['sketchybar', '--set', 'caffeine'])
        with patch.object(caffeine, 'refresh', side_effect=[unavailable, {101}]) as refresh, contextlib.redirect_stderr(io.StringIO()):
            caffeine.reconcile(object(), watched)
            caffeine.reconcile(object(), watched)
        self.assertEqual(refresh.call_count, 2)
        self.assertEqual(watched, {101})

    def test_caffeine_duplicate_listener_never_starts_another_stream(self):
        with tempfile.TemporaryDirectory() as temporary, patch.object(caffeine, 'cache_folder', return_value=Path(temporary)), patch.object(caffeine, 'process_ids') as processes:
            with (Path(temporary) / 'listener.lock').open('a') as lock:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                self.assertEqual(caffeine.listen(), 0)
            processes.assert_not_called()

    def test_caffeine_bundled_mug_is_a_transparent_png(self):
        png = caffeine.mug_image().read_bytes()
        self.assertEqual(png[:8], b'\x89PNG\r\n\x1a\n')
        self.assertEqual(struct.unpack('>II', png[16:24]), (36, 36))
        self.assertEqual(png[25], 6)  # Truecolor with alpha.


if __name__ == '__main__':
    unittest.main()
