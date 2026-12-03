"""Pure evidence-first presentation of a recorded, candidate-bound QA pause.

This module reads supplied records only. It never registers verification, grants
capacity, executes a helper, changes eligibility, or treats prose as proof.
Host/browser views must come from the existing server-side verification views.
"""
from __future__ import annotations


def _mapping(value):
    return value if isinstance(value, dict) else {}


def _sequence(value):
    return value if isinstance(value, list) else []


def current_qa_evidence_gap(state):
    """Return exact structured QA gaps only for the latest recorded QA candidate.

    Findings, failed criteria, ambiguous reports and source/report mismatches do
    not become an evidence-only pause. In particular, blocker text is never used
    to guess a native capability, executable, permission or acceptance result.
    """
    if not isinstance(state, dict):
        return None
    if (state.get('status') != 'blocked' or state.get('phase') != 'qa'
            or state.get('inflight') or state.get('blocked_kind') == 'integrity'):
        return None
    candidate = state.get('expected_fingerprint')
    if not isinstance(candidate, str) or not candidate:
        return None
    attempts = [item for item in _sequence(state.get('attempts'))
                if isinstance(item, dict) and item.get('role') == 'qa']
    if not attempts:
        return None
    attempt = attempts[-1]
    number = attempt.get('number')
    if (type(number) is not int or number < 1 or attempt.get('status') != 'completed'
            or type(attempt.get('returncode')) is not int or attempt['returncode'] != 0
            or attempt.get('source_before') != candidate or attempt.get('source_after') != candidate):
        return None
    recorded = [item for item in _sequence(state.get('events'))
                if isinstance(item, dict) and item.get('event') == 'report.recorded'
                and _mapping(item.get('detail')).get('role') == 'qa']
    recorded_number = _mapping(recorded[-1].get('detail')).get('attempt') if recorded else None
    if type(recorded_number) is not int or recorded_number != number:
        return None
    report = _mapping(_mapping(state.get('reports')).get('qa'))
    if report.get('verdict') != 'blocked' or report.get('findings') != []:
        return None
    criteria = _mapping(state.get('proposal')).get('acceptance_criteria')
    acceptance = report.get('acceptance')
    if (not isinstance(criteria, list) or not criteria
            or any(not isinstance(item, str) or not item.strip() for item in criteria)
            or len(set(criteria)) != len(criteria)
            or not isinstance(acceptance, list) or len(acceptance) != len(criteria)):
        return None
    by_criterion = {}
    for item in acceptance:
        if (not isinstance(item, dict) or item.get('criterion') not in criteria
                or item['criterion'] in by_criterion
                or not isinstance(item.get('verdict'), str) or item['verdict'] not in {'pass', 'blocked'}
                or not isinstance(item.get('evidence'), str)):
            return None
        by_criterion[item['criterion']] = item
    missing = [dict(criterion=criterion, evidence=by_criterion[criterion]['evidence'])
               for criterion in criteria if by_criterion[criterion]['verdict'] == 'blocked']
    if not missing:
        return None
    blockers = report.get('blockers')
    if not isinstance(blockers, list) or any(not isinstance(item, str) for item in blockers):
        return None
    pending = _mapping(state.get('limit_pending'))
    return {
        'candidate': candidate, 'qa_attempt': number,
        'missing': missing,
        'passing': [dict(criterion=criterion, evidence=by_criterion[criterion]['evidence'])
                    for criterion in criteria if by_criterion[criterion]['verdict'] == 'pass'],
        'blockers': list(blockers),
        'capacity_paused': bool(state.get('blocked_kind') == 'limit'
                                and pending.get('action') == 'role' and pending.get('role') == 'qa'),
    }


REGISTER_GUIDANCE = [
    '.venv/bin/python', 'bin/delivery', 'work', 'verify-register',
    '--target', 'TARGET', '--id', 'RUN_ID', '--recipe-file', 'REVIEWED_RECIPE.json', '--actor', 'HUMAN',
]


def verification_needs(state, *, host=None, browser=None):
    """Project a setup/review need without widening any existing action gate.

    ``ready_for_review`` means that the existing verified host view permits a
    continuation review. It does not declare the missing criteria satisfied,
    waive QA, or promise that another model call will resolve them.
    """
    gap = current_qa_evidence_gap(state)
    if gap is None:
        return None
    host, browser = _mapping(host), _mapping(browser)
    proposal = _mapping(state.get('proposal'))
    prerequisites = proposal.get('execution_prerequisites')
    approved_context = {
        'scope': proposal.get('scope') if isinstance(proposal.get('scope'), str) else None,
        'implementation_plan': proposal.get('implementation_plan') if isinstance(proposal.get('implementation_plan'), str) else None,
        'execution_prerequisites': list(prerequisites) if isinstance(prerequisites, list)
            and all(isinstance(item, str) for item in prerequisites) else None,
        'instruction': 'Exact saved approved context, supplied as data for coverage review. Missing-criterion summaries do not replace these prerequisites or authorize commands.',
    }
    configured = host.get('configured') is True
    host_status = host.get('status') if isinstance(host.get('status'), str) else 'missing'
    candidate_matches = host.get('candidate') == gap['candidate']
    can_run = bool(configured and candidate_matches and host.get('can_run') is True)
    can_continue = bool(configured and candidate_matches and host.get('status') == 'passed'
                        and host.get('can_continue') is True
                        and isinstance(host.get('receipt_hash'), str) and len(host['receipt_hash']) == 64
                        and all(char in '0123456789abcdef' for char in host['receipt_hash']))
    receipt_present = (isinstance(host.get('receipt_hash'), str) and len(host['receipt_hash']) == 64
                       and all(char in '0123456789abcdef' for char in host['receipt_hash']))
    can_record = bool(configured and candidate_matches and host_status == 'passed'
                      and host.get('evidence_only') is True and host.get('can_record') is True and receipt_present)
    recorded = bool(configured and candidate_matches and host_status == 'recorded'
                    and host.get('evidence_only') is True and receipt_present)
    if can_record:
        status, next_action = 'ready_for_review', 'Record verification evidence'
    elif recorded:
        status, next_action = 'ready_for_review', 'Review recorded evidence'
    elif can_continue:
        status, next_action = 'ready_for_review', 'Review collected verification'
    elif can_run or (configured and candidate_matches and host_status in {'running', 'reserved'}):
        status, next_action = 'evidence_needed', 'Review configured verification'
    else:
        status, next_action = 'setup_needed', 'Review verification setup'
    constraint = ''
    if gap['capacity_paused'] and host.get('evidence_only') is True:
        constraint = ('This reviewed path can collect and record verification evidence without delivery role calls. '
                      'QA stays paused; any further QA call requires a separately approved capacity decision.')
    elif gap['capacity_paused']:
        constraint = ('This run is paused at its QA call limit. Existing verification eligibility and capacity gates still apply. '
                      'This read-only setup request does not enable registration, running, continuation or another model call.')
    elif configured and not can_run and not can_continue and host_status not in {'running', 'reserved'}:
        constraint = 'The saved verification is not currently eligible. Inspect its existing status and candidate binding before any operation.'
    return dict(gap,
        status=status, next_action=next_action,
        verification={
            'required': host.get('required') is True, 'configured': configured,
            'status': host_status, 'candidate_matches': candidate_matches,
            'can_run': can_run, 'can_continue': can_continue, 'can_record': can_record, 'recorded': recorded,
            'evidence_only': host.get('evidence_only') is True,
            'error': host.get('error') if isinstance(host.get('error'), str) else '',
        },
        browser={key: browser.get(key) is True for key in ('available', 'can_prepare', 'can_review')},
        eligibility_constraint=constraint,
        setup_request={
            'target': state.get('target'), 'run_id': state.get('run_id'),
            'approved_context': approved_context,
            'candidate': gap['candidate'], 'definition_digest': state.get('definition_digest'),
            'qa_attempt': gap['qa_attempt'],
            'missing': [dict(item) for item in gap['missing']],
            'passing': [dict(item) for item in gap['passing']],
            'requirements': [
                'A trusted maintainer must review or build a bounded helper that actually observes these exact missing criteria on this candidate.',
                'Review helper bytes, effects, permissions, owned fixtures, cleanup and evidence before separately authorizing its use through the existing verification flow.',
                'A recipe existing for other behavior, a model claim, a typed success statement or a browser simulation is not proof of these criteria.',
                'The setup request supplies no executable helper, native capability, criterion waiver, acceptance or extra role capacity.',
            ],
            'registration_reference': {
                'argv_template': list(REGISTER_GUIDANCE),
                'instruction': 'Reference only for a separately reviewed recipe and an eligible run. Replace placeholders locally; this panel does not execute or register commands.',
            },
        },
        notice='Collect observations that address the blocked criteria before considering another QA call. Additional capacity alone supplies no missing evidence.',
    )
