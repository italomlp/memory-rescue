import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'frontend'))
from inventory import fresh_inventory, inventory_rows
from ui_model import action_reasons, actions_for


def group(key, *pids, **settings):
    return dict(id=key, unit=f'{key}.scope', label=key, memory=100,
                members=[dict(pid=pid, start=pid + 10) for pid in pids],
                eligible=True, **settings)


def window(key, pid, app=None):
    return dict(window=key, pid=pid, start=str(pid + 10),
                name=app, desktop_id=f'{app}.desktop' if app else None)


def snapshot(*windows, truncated=False):
    return dict(windows=windows, starts={w['pid']: w['pid'] + 10 for w in windows},
                truncated=truncated, at=time.monotonic())


class InventoryTest(unittest.TestCase):
    def test_one_scope_for_multiple_windows_uses_the_desktop_label_and_counts_memory_once(self):
        text, terminal = group('text', 1), group('terminal', 2)
        terminal.update(eligible=False, reason_code='shared_scope')
        rows, unused = inventory_rows([text, terminal], snapshot(
            window(1, 1, 'Text Editor'), window(2, 1, 'Text Editor'), window(3, 2, 'Terminal')))
        self.assertEqual(unused, [])
        self.assertEqual([(r['label'], r['window_count']) for r in rows], [('Text Editor', 2), ('Terminal', 1)])
        self.assertEqual(sum(row['memory'] for row in rows), 200)
        self.assertEqual(actions_for(rows[0], {}), ['pause', 'quit'])
        self.assertEqual(actions_for(rows[1], {}), [])
        self.assertEqual(rows[1]['reason_code'], 'shared_scope')

    def test_shared_group_has_no_app_controls_and_keeps_recovery_target(self):
        office = group('office', 1, 2, owned=True, frozen=True)
        rows, unused = inventory_rows([office], snapshot(
            window(1, 1, 'Writer'), window(2, 2, 'Calc')))
        self.assertEqual(unused, [office])
        self.assertTrue(all(r['reason_code'] == 'inventory_ambiguous' and 'memory' not in r for r in rows))
        self.assertTrue(all(not actions_for(r, {}) for r in rows))
        self.assertEqual(actions_for(unused[0], {}), ['resume', 'force-quit'])

    def test_app_spanning_scopes_uses_group_controls_and_unidentified_windows_are_generic(self):
        first, second = group('first', 1), group('second', 2)
        rows, unused = inventory_rows([first, second], snapshot(
            window(1, 1, 'Office'), window(2, 2, 'Office'), dict(window(3, 2), window_class='Gimp-2.10')))
        self.assertEqual(unused, [first, second])
        self.assertEqual(rows[0]['observed_units'], ['first.scope', 'second.scope'])
        self.assertEqual(rows[0]['reason_code'], 'inventory_ambiguous')
        self.assertIsNone(rows[1]['label'])
        self.assertEqual(rows[1]['window_class'], 'Gimp-2.10')
        self.assertFalse(actions_for(rows[1], {}))
        self.assertEqual(rows[1]['reason_code'], 'inventory_unidentified')

    def test_missing_or_reused_process_does_not_attach_scope(self):
        first = group('first', 1)
        observation = snapshot(window(1, 1, 'Text Editor'), window(2, 9, 'Files'))
        observation['windows'][0]['start'] = '10'
        rows, unused = inventory_rows([first], observation)
        self.assertEqual(unused, [first])
        self.assertTrue(all(r['reason_code'] == 'inventory_unmatched' for r in rows))

    def test_partially_matched_application_does_not_gain_group_controls(self):
        first = group('first', 1)
        rows, unused = inventory_rows([first], snapshot(
            window(1, 1, 'Office'), window(2, 2, 'Office')))
        self.assertEqual(unused, [first])
        self.assertEqual(rows[0]['reason_code'], 'inventory_partial')

    def test_partial_observation_and_expired_snapshot_fail_closed(self):
        first = group('first', 1)
        observation = snapshot(window(1, 1, 'Text Editor'), truncated=True)
        rows, unused = inventory_rows([first], observation)
        self.assertEqual(unused, [first])
        self.assertEqual(rows[0]['reason_code'], 'inventory_incomplete')
        self.assertIs(fresh_inventory(observation), observation)
        observation['at'] -= 4
        self.assertIsNone(fresh_inventory(observation))

    def test_action_blockers_keep_recovery_available_and_explain_pending_state(self):
        owned = group('first', 1, owned=True, frozen=True)
        self.assertNotIn('resume', action_reasons(owned, {'dialog_required': True}, True))
        self.assertIn('resume', action_reasons(owned, {'pending': ['first']}, True))
        running = group('first', 1)
        self.assertIn('pause', action_reasons(running, {'dialog_required': True}, True))
        blocked = action_reasons(running, {'quit_at': {'first': 10}, 'sample': {'at': 14}}, True)
        self.assertIn('quit', blocked)
        self.assertIn('force-quit', blocked)
