"""Real loopback HTTP authorization/routing with a scripted publication backend."""
from pathlib import Path
import sys
import unittest
from unittest import mock
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT/'tools')]
import test_dashboard as fixtures


class ScriptedHandoff:
    calls = []
    def __init__(self, work): self.work = work
    def view(self):
        return dict(status='ready', configured=True, can_review=True, can_publish=False,
            can_reconcile=False, review=None, receipt=None, remotes=[], defaults={})
    def review(self, *args): self.calls.append(('review', args))
    def publish(self, *args): self.calls.append(('publish', args))
    def reconcile(self, *args): self.calls.append(('reconcile', args))


class GitHubHTTPTests(unittest.TestCase):
    def setUp(self):
        self.fixture = fixtures.DashboardTests('test_exact_local_commit_handoff_is_model_free_and_preserves_acceptance')
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups); self.addCleanup(self.fixture.tearDown)
        state = self.fixture.start()
        state = self.fixture.work.approve(self.fixture.work.scope_digest(state), 'Fixture')
        self.fixture.work.accept(state['expected_fingerprint'], 'Fixture')
        self.fixture.server.dashboard.executor_factory = None
        self.before = self.fixture.work.state_path.read_bytes()
        ScriptedHandoff.calls = []
        patcher = mock.patch('delivery.dashboard.GitHubHandoff', ScriptedHandoff)
        patcher.start(); self.addCleanup(patcher.stop)

    def test_explicit_actions_are_authenticated_exact_and_model_free(self):
        f = self.fixture; path = '/api/projects/project-1/runs/feature-1/actions'
        self.assertEqual(f.request('/github_handoff.js', token=False)[0], 200)
        self.assertIn('github', f.detail()['accepted_handoff'])
        self.assertEqual(ScriptedHandoff.calls, [])
        review = dict(action='review-github', upstream='team/app', push_repository='contributor/app',
            base='', branch='factory/feature', title='Accepted feature', body='Observed checks')
        self.assertEqual(f.request(path, review, token=False)[0], 401)
        self.assertEqual(f.request(path, review, origin=False)[0], 403)
        self.assertEqual(f.action(**dict(review, argv=['unsafe']))[0], 409)
        self.assertEqual(f.action(**review)[0], 202); self.assertEqual(f.wait_job()['status'], 'completed')
        self.assertEqual(ScriptedHandoff.calls[-1], ('review', ('team/app', 'contributor/app', '', 'factory/feature', 'Accepted feature', 'Observed checks')))
        publish = dict(action='publish-github', review_hash='a'*64, candidate='b'*64, actor='Reviewer')
        self.assertEqual(f.action(**publish)[0], 202); self.assertEqual(f.wait_job()['status'], 'completed')
        self.assertEqual(ScriptedHandoff.calls[-1], ('publish', ('a'*64, 'b'*64, 'Reviewer')))
        self.assertEqual(f.action(action='reconcile-github', review_hash='a'*64, actor='Reviewer')[0], 202)
        self.assertEqual(f.wait_job()['status'], 'completed')
        self.assertEqual(ScriptedHandoff.calls[-1], ('reconcile', ('a'*64, 'Reviewer')))
        self.assertEqual(f.work.state_path.read_bytes(), self.before)

    def test_preview_and_malformed_requests_cannot_start_publication(self):
        f = self.fixture
        with mock.patch.object(f.server.dashboard, '_preview_busy', return_value=True):
            self.assertEqual(f.action(action='publish-github', review_hash='a'*64, candidate='b'*64, actor='Reviewer')[0], 409)
        self.assertEqual(f.action(action='publish-github', review_hash='a'*64, candidate='b'*64, actor='')[0], 409)
        self.assertEqual(f.action(action='reconcile-github', review_hash='a'*64, actor='Reviewer', candidate='b'*64)[0], 409)
        self.assertEqual(ScriptedHandoff.calls, [])


if __name__ == '__main__': unittest.main()
