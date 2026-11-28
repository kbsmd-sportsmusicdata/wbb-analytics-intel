"""Operational controls; reconstructed archive fixtures are NOT live publications."""
import datetime as dt
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import warnings
import zipfile

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'engine'))
from runner import Blocked, ROOT, context, dump, fingerprint, load, release_id, sha


def git(path, *args, check=True):
    return subprocess.run(['git', '-C', str(path), *args], check=check,
                          text=True, capture_output=True).stdout.strip()


@pytest.fixture
def validation(tmp_path):
    from intelligence import build, verify_feed
    old = '20261128T003152Z'
    run = dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    root = tmp_path / 'validation'
    stage = root / 'candidate/release'
    stage.mkdir(parents=True)
    prefix = f'wbb_v02/analysis/releases/{old}/'
    with zipfile.ZipFile(ROOT / 'fixtures/v02.zip') as z:
        for name in z.namelist():
            if name.startswith(prefix):
                path = stage / name[len(prefix):]
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(z.read(name).replace(old.encode(), run.encode()))
    r = load(stage / 'receipt.json')
    r.update(status='STAGED_PROVISIONAL', reader='pyarrow', scope='NATIVE_PROVISIONAL_ONLY', source_run_id=run,
             source_commit='b' * 40, engine_sha256=fingerprint(),
             release_id=release_id(run, fingerprint()), context_sha256=context())
    r['source_manifest_sha256'] = sha(stage / 'source_manifest.json')
    r['publication_binding'] = dict(source_run_id=run, publication_sha='b' * 40,
        manifest_sha256=r['source_manifest_sha256'], upstream_conclusion='success',
        upstream_run_id='123', upstream_run_attempt=1)
    r['output_sha256'] = {p.relative_to(stage).as_posix(): sha(p)
                         for p in stage.rglob('*') if p.is_file() and p.name != 'receipt.json'}
    dump(stage / 'receipt.json', r)
    feed = build(stage, root / 'candidate/intelligence')
    dump(root / 'fresh_validation.json', dict(status='FRESH_VALIDATION_PASS',
        engine_commit='a' * 40, engine_sha256=fingerprint(), source_run_id=run,
        publication_sha='b' * 40, publication_binding=r['publication_binding'],
        integrity=verify_feed(root / 'candidate/intelligence'),
        pointer_disposition='NOT_TOUCHED', promotion_performed=False))
    dump(root / 'attempt.json', dict(status='success', mode='validate',
        engine_sha='a' * 40, workflow_sha='a' * 40, run_id='456', run_attempt='1',
        pointer_disposition='NOT_TOUCHED', promotion_performed=False))
    p = load(ROOT / 'docs/auto08/preinstallation-evidence/local_native_parity_receipt.json')
    p.update(reader='pyarrow', status='PYARROW_PARITY_PASS', engine_sha256=fingerprint())
    dump(root / 'parity_receipt.json', p)
    f = load(ROOT / 'docs/auto08/preinstallation-evidence/local_feed_parity_receipt.json')
    f.update(reader='pyarrow', status='FROZEN_FEED_AUDIT_PASS', engine_sha256=fingerprint())
    dump(root / 'feed_audit_receipt.json', f)
    (root / 'control-tests.xml').write_text('<testsuites><testsuite>' +
        ''.join(f'<testcase name="control-{i}"/>' for i in range(62)) + '</testsuite></testsuites>')
    return root


@pytest.fixture
def store(tmp_path):
    path = tmp_path / 'store'
    path.mkdir()
    git(path, 'init', '-q', '-b', 'analytics-state')
    git(path, 'config', 'user.name', 'Fixture')
    git(path, 'config', 'user.email', 'fixture@example.invalid')
    (path / 'README.md').write_text('Synthetic isolated state store.\n')
    git(path, 'add', 'README.md')
    git(path, 'commit', '-qm', 'Seed')
    return path


def test_safe_archive_rejects_traversal_and_duplicates(tmp_path):
    import manual_promotion as m
    for i, names in enumerate([['../escape'], ['same', 'same'], ['/absolute'], ['dir\\escape'], ['a/./b'], ['a//b']]):
        b = io.BytesIO()
        with warnings.catch_warnings():
            warnings.simplefilter('ignore', UserWarning)
            with zipfile.ZipFile(b, 'w') as z:
                for name in names:
                    z.writestr(name, 'x')
        with pytest.raises(Blocked, match='UNSAFE_ARCHIVE'):
            m.extract(b.getvalue(), tmp_path / str(i))
    assert not (tmp_path / 'escape').exists()


def test_validation_rejects_wrong_engine_and_changed_native(validation):
    import manual_promotion as m
    assert m.verify_validation(validation, 'a' * 40)['reader'] == 'pyarrow'
    with pytest.raises(Blocked, match='VALIDATION_ENGINE'):
        m.verify_validation(validation, 'c' * 40)
    (validation / 'candidate/release/season=2026/enhanced_players.csv').write_text('corrupt')
    with pytest.raises(Blocked, match='OUTPUT_HASH_MISMATCH'):
        m.verify_validation(validation, 'a' * 40)


def make_plan(validation, store, out):
    import manual_promotion as m
    return m.prepare_plan(store, validation, out, 'a' * 40,
                          {'run_id': '456', 'attempt': 1}, initialize=True)


def test_plan_requires_explicit_initialization(validation, store, tmp_path):
    import manual_promotion as m
    with pytest.raises(Blocked, match='INITIALIZATION_REQUIRED'):
        m.prepare_plan(store, validation, tmp_path / 'plan', 'a' * 40, {})
    assert git(store, 'status', '--porcelain') == ''


def test_exact_bundle_and_append_only_transaction(validation, store, tmp_path):
    import manual_promotion as m
    prior = git(store, 'rev-parse', 'HEAD')
    plan = make_plan(validation, store, tmp_path / 'plan')
    assert plan['status'] == 'PLAN_READY' and plan['expected_state_sha'] == prior
    target = tmp_path / 'target'
    git(tmp_path, 'clone', '-q', str(store), str(target))
    git(target, 'reset', '--hard', prior)
    verified = m.inspect_plan(target, tmp_path / 'plan', validation, 'a' * 40)
    assert verified['candidate_state_sha'] == plan['candidate_state_sha']
    assert git(target, 'rev-parse', 'HEAD') == prior


def test_plan_rejects_stale_state_and_mutated_bundle(validation, store, tmp_path):
    import manual_promotion as m
    plan = make_plan(validation, store, tmp_path / 'plan')
    target = tmp_path / 'target'
    git(tmp_path, 'clone', '-q', str(store), str(target))
    assert m.inspect_plan(target, tmp_path / 'plan', validation, 'a' * 40)['status'] == 'NO_CHANGE'
    git(target, 'config', 'user.name', 'Fixture')
    git(target, 'config', 'user.email', 'fixture@example.invalid')
    (target / 'README.md').write_text('Unrelated later state')
    git(target, 'commit', '-am', 'Later state fixture')
    with pytest.raises(Blocked, match='STATE_MOVED'):
        m.inspect_plan(target, tmp_path / 'plan', validation, 'a' * 40)
    git(target, 'reset', '--hard', plan['expected_state_sha'])
    with (tmp_path / 'plan/state.bundle').open('ab') as f:
        f.write(b'changed')
    with pytest.raises(Blocked, match='BUNDLE_HASH'):
        m.inspect_plan(target, tmp_path / 'plan', validation, 'a' * 40)


def test_duplicate_plan_has_no_commit_or_bundle(validation, store, tmp_path):
    import manual_promotion as m
    make_plan(validation, store, tmp_path / 'first')
    before = git(store, 'rev-parse', 'HEAD')
    p = m.prepare_plan(store, validation, tmp_path / 'duplicate', 'a' * 40, {})
    assert p['status'] == 'NO_CHANGE' and git(store, 'rev-parse', 'HEAD') == before
    assert not (tmp_path / 'duplicate/state.bundle').exists()


def test_environment_requires_owner_main_and_no_bypass():
    import manual_promotion as m
    env = dict(can_admins_bypass=False,
        deployment_branch_policy=dict(protected_branches=False, custom_branch_policies=True),
        protection_rules=[dict(type='required_reviewers', prevent_self_review=False,
            reviewers=[dict(type='User', reviewer=dict(id=190034328))])])
    branches = {'branch_policies': [dict(name='main', type='branch')], 'total_count': 1}
    m.verify_environment(env, branches)
    with pytest.raises(Blocked, match='APPROVAL_GATE'):
        m.verify_environment(dict(env, can_admins_bypass=True), branches)
    with pytest.raises(Blocked, match='DEPLOYMENT_BRANCH'):
        m.verify_environment(env, {'branch_policies': [dict(name='*', type='branch')], 'total_count': 1})


def test_hidden_bypass_is_owner_attested_and_version_drift_blocks():
    import manual_promotion as m
    attested = dict(id=1, updated_at='2026-11-28T00:00:00Z', target='branch',
        source_type='Repository', source=m.REPO, enforcement='active',
        conditions={'ref_name': {'include': ['refs/heads/main'], 'exclude': []}},
        rules=[{'type': 'deletion'}], bypass_actors=[])
    visible = {k: v for k, v in attested.items() if k != 'bypass_actors'}
    m.verify_attestation(visible, attested, [])
    m.verify_attestation(dict(visible, updated_at='2026-11-27T16:00:00-08:00'), attested, [])
    with pytest.raises(Blocked, match='PROTECTION_DRIFT'):
        m.verify_attestation(dict(visible, updated_at='2026-11-28T01:00:00Z'), attested, [])
    with pytest.raises(Blocked, match='OWNER_ATTESTATION'):
        m.verify_attestation(visible, visible, [])


def test_artifact_binds_current_attempt_and_actual_bytes(tmp_path, monkeypatch):
    import manual_promotion as m
    import hashlib
    b = io.BytesIO()
    with zipfile.ZipFile(b, 'w') as z:
        z.writestr('receipt.json', '{}')
    raw = b.getvalue()
    digest = hashlib.sha256(raw).hexdigest()
    run = dict(status='completed', conclusion='success', head_branch='main', event='workflow_dispatch',
        head_sha='a' * 40, repository={'full_name': m.REPO}, head_repository={'full_name': m.REPO},
        path=m.VALIDATION, run_attempt=2, html_url='https://github.com/example/run')
    item = dict(id=9, name='auto08-parity-456-2', expired=False, size_in_bytes=len(raw), digest='sha256:' + digest)
    def api(path):
        return {'total_count': 1, 'artifacts': [item]} if 'artifacts?' in path else run
    monkeypatch.setenv('ENGINE_SHA', 'a' * 40)
    monkeypatch.setenv('GH_TOKEN', 'fixture-token')
    monkeypatch.setattr(m, 'api_json', api)
    monkeypatch.setattr(m, 'api', lambda *args: raw)
    assert m.fetch_artifact(456, digest, m.VALIDATION, 'auto08-parity-{run}-{attempt}', tmp_path / 'good')['attempt'] == 2
    item['name'] = 'auto08-parity-456-1'
    with pytest.raises(Blocked, match='ARTIFACT_MISSING_OR_AMBIGUOUS'):
        m.fetch_artifact(456, digest, m.VALIDATION, 'auto08-parity-{run}-{attempt}', tmp_path / 'bad')
    item['name'] = 'auto08-parity-456-2'
    monkeypatch.setattr(m, 'api', lambda *args: raw + b'changed')
    with pytest.raises(Blocked, match='ARTIFACT_BYTES_MISMATCH'):
        m.fetch_artifact(456, digest, m.VALIDATION, 'auto08-parity-{run}-{attempt}', tmp_path / 'changed')


def test_live_guard_blocks_nonowner_rerun_and_unconfigured_writer(monkeypatch):
    import manual_promotion as m
    a = load(ROOT / 'config/manual_protection_attestation.json')['rulesets']
    env = dict(can_admins_bypass=False,
        deployment_branch_policy=dict(protected_branches=False, custom_branch_policies=True),
        protection_rules=[dict(type='required_reviewers', prevent_self_review=False,
            reviewers=[dict(type='User', reviewer=dict(id=190034328))])])
    def api(path):
        if path == 'git/ref/heads/main':
            return {'object': {'sha': 'a' * 40}}
        if path.startswith('rulesets/'):
            return next(x for x in a if str(x['id']) == path.split('/')[-1])
        if path.startswith('rules/branches/'):
            branch = path.split('/')[-1]
            return next(x for x in a if x['conditions']['ref_name']['include'] == ['refs/heads/' + branch])['rules']
        if path.endswith('deployment-branch-policies'):
            return {'total_count': 1, 'branch_policies': [{'name': 'main', 'type': 'branch'}]}
        return env
    for k, v in dict(GITHUB_REPOSITORY=m.REPO, GITHUB_REF='refs/heads/main',
        GITHUB_EVENT_NAME='workflow_dispatch', GITHUB_ACTOR=m.OWNER, GITHUB_TRIGGERING_ACTOR=m.OWNER,
        ENGINE_SHA='a' * 40, GITHUB_SHA='a' * 40, AUTO_VALIDATE='false', AUTO_PROMOTE='false').items():
        monkeypatch.setenv(k, v)
    monkeypatch.delenv('STATE_WRITER_APP_ID', raising=False)
    monkeypatch.delenv('STATE_WRITER_ATTESTATION', raising=False)
    monkeypatch.setattr(m, 'api_json', api)
    m.guard('a' * 40)
    with pytest.raises(Blocked, match='WRITER_SETUP_REQUIRED'):
        m.guard('a' * 40, require_writer=True)
    monkeypatch.setenv('GITHUB_TRIGGERING_ACTOR', 'another-user')
    with pytest.raises(Blocked, match='UNAUTHORIZED_DISPATCH'):
        m.guard('a' * 40)


@pytest.mark.parametrize('tamper', ['README.md', 'history'])
def test_rehashed_bundle_cannot_change_other_paths_or_history(validation, store, tmp_path, tamper):
    import manual_promotion as m
    plan_dir = tmp_path / 'plan'
    plan = make_plan(validation, store, plan_dir)
    if tamper == 'history':
        p = store / 'state/latest_accepted.json'
        s = load(p)
        s['history'][-1]['action'] = 'ROLLBACK'
        dump(p, s)
    else:
        (store / tamper).write_text('Unauthorized change')
    git(store, 'add', '--all')
    git(store, 'commit', '--amend', '--no-edit')
    plan['candidate_state_sha'] = git(store, 'rev-parse', 'HEAD')
    (plan_dir / 'state.bundle').unlink()
    git(store, 'bundle', 'create', str((plan_dir / 'state.bundle').resolve()),
        plan['expected_state_sha'] + '..refs/heads/analytics-state')
    plan['bundle_sha256'] = sha(plan_dir / 'state.bundle')
    dump(plan_dir / 'plan.json', plan)
    target = tmp_path / 'target'
    git(tmp_path, 'clone', '-q', str(store), str(target))
    git(target, 'reset', '--hard', plan['expected_state_sha'])
    with pytest.raises(Blocked, match='STATE_PATH_OUTSIDE_TRANSACTION|HISTORY_EVENT_MISMATCH'):
        m.inspect_plan(target, plan_dir, validation, 'a' * 40)


def writer_fixture(validation, store, tmp_path, monkeypatch):
    import manual_promotion as m
    plan_dir = tmp_path / 'plan'
    plan = make_plan(validation, store, plan_dir)
    bare = tmp_path / 'remote.git'
    git(tmp_path, 'init', '--bare', '-q', str(bare))
    git(store, 'push', str(bare), plan['expected_state_sha'] + ':refs/heads/analytics-state')
    writer = tmp_path / 'writer'
    git(tmp_path, 'clone', '-q', '-b', 'analytics-state', str(bare), str(writer))
    git(writer, 'config', 'url.' + str(bare) + '.insteadOf', 'https://github.com/' + m.REPO + '.git')
    monkeypatch.setenv('GH_TOKEN', 'fixture-token-not-a-real-credential')
    monkeypatch.setenv('STATE_WRITE_TOKEN', 'fixture-writer-not-a-real-credential')
    monkeypatch.setattr(m, 'guard', lambda engine, **kwargs: None)
    monkeypatch.setattr(m, 'verify_live_source', lambda root: None)
    monkeypatch.setattr(m, 'api_json', lambda path: {'object': {'sha': git(bare, 'rev-parse', 'refs/heads/analytics-state')}})
    return plan, plan_dir, bare, writer


def test_writer_pushes_exact_commit_and_repeat_does_not_push(validation, store, tmp_path, monkeypatch):
    import manual_promotion as m
    plan, plan_dir, bare, writer = writer_fixture(validation, store, tmp_path, monkeypatch)
    result = m.publish(writer, plan_dir, validation, 'a' * 40)
    assert result['status'] == 'ACCEPTED_PROVISIONAL'
    assert git(bare, 'rev-parse', 'refs/heads/analytics-state') == plan['candidate_state_sha']
    result = m.publish(writer, plan_dir, validation, 'a' * 40)
    assert result['status'] == 'NO_CHANGE' and result['remote_push_status'] == 'NOT_ATTEMPTED'
    git(writer, 'reset', '--hard', plan['candidate_state_sha'])
    result = m.publish(writer, plan_dir, validation, 'a' * 40)
    assert result['status'] == 'NO_CHANGE' and result['remote_push_status'] == 'NOT_ATTEMPTED'


def test_competing_push_is_not_overwritten_or_retried(validation, store, tmp_path, monkeypatch):
    import manual_promotion as m
    plan, plan_dir, bare, writer = writer_fixture(validation, store, tmp_path, monkeypatch)
    rival = git(store, 'commit-tree', plan['expected_state_sha'] + '^{tree}',
                '-p', plan['expected_state_sha'], '-m', 'Competing fixture transaction')
    reads = []
    def observe(path):
        reads.append(path)
        if len(reads) == 1:
            git(store, 'push', str(bare), rival + ':refs/heads/analytics-state')
            return {'object': {'sha': plan['expected_state_sha']}}
        return {'object': {'sha': rival}}
    monkeypatch.setattr(m, 'api_json', observe)
    result = m.publish(writer, plan_dir, validation, 'a' * 40)
    assert result['status'] == 'REMOTE_PROMOTION_UNCONFIRMED'
    assert result['promotion_performed'] is None and result['promotion_confirmed'] is False and result['push_exit_code'] != 0
    assert git(bare, 'rev-parse', 'refs/heads/analytics-state') == rival
    assert len(reads) == 2


def test_successful_push_with_missing_confirmation_is_unknown(validation, store, tmp_path, monkeypatch):
    import manual_promotion as m
    plan, plan_dir, bare, writer = writer_fixture(validation, store, tmp_path, monkeypatch)
    reads = []
    def observe(path):
        reads.append(path)
        if len(reads) == 1:
            return {'object': {'sha': plan['expected_state_sha']}}
        raise OSError('Synthetic confirmation outage')
    monkeypatch.setattr(m, 'api_json', observe)
    result = m.publish(writer, plan_dir, validation, 'a' * 40)
    assert git(bare, 'rev-parse', 'refs/heads/analytics-state') == plan['candidate_state_sha']
    assert result['status'] == 'REMOTE_PROMOTION_UNCONFIRMED' and result['push_exit_code'] == 0
    assert result['promotion_performed'] is None and result['promotion_confirmed'] is False


def test_high_water_duplicate_after_rollback_stays_suppressed(validation, store, tmp_path):
    import manual_promotion as m
    from intelligence import build, verify_feed
    from state import rollback, pointer
    first = make_plan(validation, store, tmp_path / 'first')
    second = tmp_path / 'second-validation'
    shutil.copytree(validation, second)
    before = load(second / 'candidate/release/receipt.json')['source_run_id']
    after = (dt.datetime.strptime(before, '%Y%m%dT%H%M%SZ') + dt.timedelta(seconds=1)).strftime('%Y%m%dT%H%M%SZ')
    stage = second / 'candidate/release'
    for path in stage.rglob('*'):
        if path.is_file():
            path.write_bytes(path.read_bytes().replace(before.encode(), after.encode()))
    r = load(stage / 'receipt.json')
    r['release_id'] = release_id(after, fingerprint())
    r['source_manifest_sha256'] = sha(stage / 'source_manifest.json')
    r['publication_binding']['manifest_sha256'] = r['source_manifest_sha256']
    r['output_sha256'] = {p.relative_to(stage).as_posix(): sha(p) for p in stage.rglob('*')
                         if p.is_file() and p.name != 'receipt.json'}
    dump(stage / 'receipt.json', r)
    shutil.rmtree(second / 'candidate/intelligence')
    build(stage, second / 'candidate/intelligence')
    fresh = load(second / 'fresh_validation.json')
    fresh.update(source_run_id=after, publication_binding=r['publication_binding'],
                 integrity=verify_feed(second / 'candidate/intelligence'))
    dump(second / 'fresh_validation.json', fresh)
    m.prepare_plan(store, second, tmp_path / 'second-plan', 'a' * 40, {})
    rollback(store, first['release_id'], 2, 'Isolated recovery fixture')
    git(store, 'add', '--all')
    git(store, 'commit', '-qm', 'Rollback fixture')
    before_head = git(store, 'rev-parse', 'HEAD')
    p = m.prepare_plan(store, second, tmp_path / 'duplicate-after-rollback', 'a' * 40, {})
    inspected = m.inspect_plan(store, tmp_path / 'duplicate-after-rollback', second, 'a' * 40)
    assert p['status'] == inspected['status'] == 'NO_CHANGE'
    assert inspected['rolled_back'] is True and inspected['emit_fresh_referrals'] is False
    assert pointer(store)['source_run_id'] == before and git(store, 'rev-parse', 'HEAD') == before_head
