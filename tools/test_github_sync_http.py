"""Real loopback HTTP gates over scripted model-free GitHub sync operations."""
from pathlib import Path
import sys
import unittest
from unittest import mock
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT/'tools')]
import test_dashboard as fixtures


class ScriptedSync:
    calls = []
    def __init__(self, work): self.work = work
    def view(self):
        return dict(status='not_checked', configured=True, can_check=True, can_review=False,
            can_update=False, can_reconcile=False, check=None, review=None, receipt=None)
    def check(self): self.calls.append(('check',))
    def review(self): self.calls.append(('review',))
    def update(self, *args): self.calls.append(('update', *args))
    def reconcile(self, *args): self.calls.append(('reconcile', *args))


class SyncHTTPTests(unittest.TestCase):
    def setUp(self):
        self.fixture = fixtures.DashboardTests('test_exact_local_commit_handoff_is_model_free_and_preserves_acceptance')
        self.fixture.setUp(); self.addCleanup(self.fixture.doCleanups); self.addCleanup(self.fixture.tearDown)
        state = self.fixture.start()
        state = self.fixture.work.approve(self.fixture.work.scope_digest(state), 'Fixture')
        self.fixture.work.accept(state['expected_fingerprint'], 'Fixture')
        self.fixture.server.dashboard.executor_factory = None
        self.before = self.fixture.work.state_path.read_bytes()
        ScriptedSync.calls = []
        patcher = mock.patch('delivery.dashboard.GitHubSync', ScriptedSync);patcher.start();self.addCleanup(patcher.stop)

    def test_check_review_update_and_inspection_are_explicit_authenticated_actions(self):
        f = self.fixture; path = '/api/projects/project-1/runs/feature-1/actions'
        self.assertEqual(f.request('/github_sync.js', token=False)[0], 200)
        self.assertIn('github_sync', f.detail()['accepted_handoff']); self.assertEqual(ScriptedSync.calls, [])
        self.assertEqual(f.request(path, {'action':'check-github-sync'}, token=False)[0], 401)
        self.assertEqual(f.request(path, {'action':'check-github-sync'}, origin=False)[0], 403)
        for action in ['check-github-sync', 'review-github-sync']:
            self.assertEqual(f.action(action=action)[0], 202); self.assertEqual(f.wait_job()['status'], 'completed')
        self.assertEqual(f.action(action='update-github-sync', review_hash='a'*64, actor='Reviewer')[0], 202)
        self.assertEqual(f.wait_job()['status'], 'completed')
        self.assertEqual(f.action(action='reconcile-github-sync', actor='Reviewer')[0], 202)
        self.assertEqual(f.wait_job()['status'], 'completed')
        self.assertEqual(ScriptedSync.calls, [('check',), ('review',), ('update', 'a'*64, 'Reviewer'), ('reconcile', 'Reviewer')])
        self.assertEqual(f.work.state_path.read_bytes(), self.before)

    def test_unsupported_commands_missing_confirmation_and_preview_block_sync(self):
        f = self.fixture
        self.assertEqual(f.action(action='check-github-sync', argv=['git','reset','--hard'])[0], 409)
        self.assertEqual(f.action(action='update-github-sync', review_hash='a'*64)[0], 409)
        with mock.patch.object(f.server.dashboard, '_preview_busy', return_value=True):
            self.assertEqual(f.action(action='check-github-sync')[0], 409)
        self.assertEqual(ScriptedSync.calls, [])


if __name__ == '__main__': unittest.main()
