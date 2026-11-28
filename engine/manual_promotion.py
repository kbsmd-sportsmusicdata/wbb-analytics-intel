"""Manual, checksum-bound promotion plans. Only publish() writes a remote ref.

The built-in job token stays read-only. A dedicated installed App supplies the
separate short-lived push token after approval, restricted by a state update rule.
"""
import argparse
import base64
import datetime as dt
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import subprocess
import tempfile
import xml.etree.ElementTree as ET
import zipfile

import ci_promote
from compare import compare
from intelligence import build, verify_feed
from publication import api, resolve
from runner import ROOT, check_fresh, context, dump, fingerprint, git, load, req, sha
from state import pointer, verify_release

REPO = 'kbsmd-sportsmusicdata/wbb-analytics-intel'
OWNER = 'kbsmd-sportsmusicdata'
OWNER_ID = 190034328
ENVIRONMENT = 'analytics-promotion'
SOURCE_REPO = 'kbsmd-sportsmusicdata/wcbb-espn-analytics-pipeline'
WORKFLOW = '.github/workflows/wbb-promote-manual.yml'
VALIDATION = '.github/workflows/wbb-parity-only.yml'
SHA = re.compile(r'[a-f0-9]{40}')
HASH = re.compile(r'[a-f0-9]{64}')


def extract(raw, destination):
    """Validate the entire ZIP before creating any output, including hidden modes."""
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        entries = z.infolist()
        names = [x.filename for x in entries]
        req(len(names) == len(set(names)) and len(names) <= 10000, 'UNSAFE_ARCHIVE_DUPLICATES')
        req(sum(x.file_size for x in entries) <= 512 * 1024 * 1024, 'UNSAFE_ARCHIVE_SIZE')
        for item in entries:
            p = PurePosixPath(item.filename)
            mode = item.external_attr >> 16
            req(item.filename and not p.is_absolute() and '..' not in p.parts
                and '.' not in p.parts and '\\' not in item.filename
                and p.as_posix() == item.filename.rstrip('/')
                and not item.flag_bits & 1 and not stat.S_ISLNK(mode)
                and (stat.S_IFMT(mode) in (0, stat.S_IFREG, stat.S_IFDIR)), 'UNSAFE_ARCHIVE_PATH')
        destination = Path(destination)
        req(not destination.exists(), 'ARCHIVE_DESTINATION_EXISTS')
        destination.mkdir(parents=True)
        z.extractall(destination)


def files(root):
    root = Path(root)
    req(not any(p.is_symlink() for p in root.rglob('*')), 'SYMLINK_IN_PLAN')
    return {p.relative_to(root).as_posix(): sha(p)
            for p in sorted(root.rglob('*')) if p.is_file()}


def archive(root, destination):
    with zipfile.ZipFile(destination, 'w', zipfile.ZIP_DEFLATED) as z:
        for name in files(root):
            z.write(Path(root) / name, name)


def verify_environment(environment, policies):
    reviews = [x for x in environment['protection_rules'] if x['type'] == 'required_reviewers']
    req(environment.get('can_admins_bypass') is False and len(reviews) == 1
        and reviews[0].get('prevent_self_review') is False
        and [(x['type'], x['reviewer']['id']) for x in reviews[0]['reviewers']] == [('User', OWNER_ID)],
        'APPROVAL_GATE_MISMATCH')
    req(environment['deployment_branch_policy'] == dict(protected_branches=False, custom_branch_policies=True)
        and policies['total_count'] == 1
        and [(x['name'], x.get('type', 'branch')) for x in policies['branch_policies']] == [('main', 'branch')],
        'DEPLOYMENT_BRANCH_MISMATCH')


def api_json(path):
    return json.loads(api(REPO, path, os.environ['GH_TOKEN']))


def verify_attestation(visible, attested, expected_bypass):
    # GitHub deliberately omits bypass_actors from read-only responses.
    req('bypass_actors' in attested and attested['bypass_actors'] == expected_bypass,
        'OWNER_ATTESTATION_MISSING_OR_INVALID')
    keys = ('id', 'target', 'source_type', 'source', 'enforcement', 'conditions', 'rules')
    req(all(visible.get(k) == attested.get(k) for k in keys), 'PROTECTION_DRIFT')
    try:
        times = [dt.datetime.fromisoformat(x['updated_at'].replace('Z', '+00:00')) for x in (visible, attested)]
    except (KeyError, TypeError, ValueError, AttributeError):
        req(False, 'PROTECTION_DRIFT')
    req(all(x.tzinfo is not None for x in times) and times[0] == times[1], 'PROTECTION_DRIFT')


def writer_attestation(required=False):
    raw = os.environ.get('STATE_WRITER_ATTESTATION', '')
    app_id = os.environ.get('STATE_WRITER_APP_ID', '')
    if not raw or not app_id:
        req(not required, 'WRITER_SETUP_REQUIRED')
        return None
    req(app_id.isdigit() and int(app_id) != 15368, 'DEDICATED_APP_REQUIRED')
    a = json.loads(raw)
    req(a['enforcement'] == 'active' and a['target'] == 'branch'
        and a['conditions'] == {'ref_name': {'include': ['refs/heads/analytics-state'], 'exclude': []}}
        and a['rules'] == [{'type': 'update'}], 'WRITER_RULE_MISMATCH')
    bypass = [dict(actor_id=int(app_id), actor_type='Integration', bypass_mode='always')]
    verify_attestation(api_json('rulesets/' + str(a['id'])), a, bypass)
    return hashlib.sha256(json.dumps(a, sort_keys=True).encode()).hexdigest()


def guard(engine_commit, require_writer=False):
    req(SHA.fullmatch(engine_commit or ''), 'INVALID_ENGINE_COMMIT')
    req(os.environ.get('GITHUB_REPOSITORY') == REPO
        and os.environ.get('GITHUB_REF') == 'refs/heads/main'
        and os.environ.get('GITHUB_EVENT_NAME') == 'workflow_dispatch'
        and os.environ.get('GITHUB_ACTOR') == OWNER
        and os.environ.get('GITHUB_TRIGGERING_ACTOR') == OWNER, 'UNAUTHORIZED_DISPATCH')
    req(os.environ.get('ENGINE_SHA') == engine_commit
        and os.environ.get('GITHUB_SHA') == engine_commit
        and os.environ.get('AUTO_VALIDATE') == os.environ.get('AUTO_PROMOTE') == 'false', 'ENGINE_OR_AUTOMATION_CONFIGURATION')
    req(api_json('git/ref/heads/main')['object']['sha'] == engine_commit, 'MAIN_MOVED')
    attestation = load(ROOT / 'config/manual_protection_attestation.json')
    req(attestation['repository'] == REPO and len(attestation['rulesets']) == 2,
        'OWNER_ATTESTATION_MISSING_OR_INVALID')
    for a in attestation['rulesets']:
        verify_attestation(api_json('rulesets/' + str(a['id'])), a, [])
    for branch in ('main', 'analytics-state'):
        rules = api_json('rules/branches/' + branch)
        kinds = {x['type'] for x in rules}
        req({'deletion', 'non_fast_forward'} <= kinds, 'BRANCH_PROTECTION_MISSING')
        if branch == 'main':
            pr = [x for x in rules if x['type'] == 'pull_request']
            req(len(pr) == 1 and pr[0]['parameters']['required_review_thread_resolution'] is True,
                'MAIN_PR_PROTECTION_MISSING')
    verify_environment(api_json('environments/' + ENVIRONMENT),
                       api_json('environments/' + ENVIRONMENT + '/deployment-branch-policies'))
    writer_attestation(require_writer)


def fetch_artifact(run_id, digest, workflow, name, destination):
    req(str(run_id).isdigit() and HASH.fullmatch(digest or ''), 'INVALID_RUN_OR_DIGEST')
    run = api_json('actions/runs/' + str(run_id))
    req(run['status'] == 'completed' and run['conclusion'] == 'success'
        and run['head_branch'] == 'main' and run['event'] == 'workflow_dispatch'
        and run['head_sha'] == os.environ['ENGINE_SHA']
        and run['repository']['full_name'] == run['head_repository']['full_name'] == REPO
        and run['path'].split('@')[0] == workflow, 'ARTIFACT_RUN_BINDING_MISMATCH')
    listing = api_json(f'actions/runs/{run_id}/artifacts?per_page=100')
    req(listing['total_count'] <= 100, 'ARTIFACT_LIST_TRUNCATED')
    expected = name.format(run=run_id, attempt=run['run_attempt'])
    matches = [x for x in listing['artifacts'] if x['name'] == expected and not x['expired']]
    req(len(matches) == 1, 'ARTIFACT_MISSING_OR_AMBIGUOUS')
    item = matches[0]
    req(item['size_in_bytes'] <= 128 * 1024 * 1024 and item['digest'] == 'sha256:' + digest,
        'ARTIFACT_DIGEST_MISMATCH')
    raw = api(REPO, f'actions/artifacts/{item["id"]}/zip', os.environ['GH_TOKEN'])
    req(hashlib.sha256(raw).hexdigest() == digest, 'ARTIFACT_BYTES_MISMATCH')
    extract(raw, destination)
    return dict(run_id=str(run_id), attempt=run['run_attempt'], artifact_id=item['id'],
                artifact_sha256=digest, engine_commit=run['head_sha'], run_url=run['html_url'])


def verify_validation(root, engine_commit):
    root = Path(root)
    fresh, attempt = load(root / 'fresh_validation.json'), load(root / 'attempt.json')
    req(fresh['engine_commit'] == attempt['engine_sha'] == attempt['workflow_sha'] == engine_commit,
        'VALIDATION_ENGINE_MISMATCH')
    req(attempt['status'] == 'success' and attempt['mode'] == 'validate'
        and fresh['status'] in ('FRESH_VALIDATION_PASS', 'NO_CHANGE')
        and fresh['pointer_disposition'] == attempt['pointer_disposition'] == 'NOT_TOUCHED'
        and fresh['promotion_performed'] is attempt['promotion_performed'] is False,
        'VALIDATION_NOT_ACCEPTED')
    r, _ = verify_release(root / 'candidate/release')
    req(r['engine_sha256'] == fresh['engine_sha256'] == fingerprint()
        and r['context_sha256'] == context(), 'VALIDATION_ENGINE_CONTEXT')
    req(r['source_run_id'] == fresh['source_run_id']
        and r['source_commit'] == fresh['publication_sha']
        and r['publication_binding'] == fresh['publication_binding'], 'VALIDATION_SOURCE_BINDING')
    check_fresh(r['source_run_id'], dt.datetime.now(dt.timezone.utc))
    p, f = load(root / 'parity_receipt.json'), load(root / 'feed_audit_receipt.json')
    req(p['reader'] == f['reader'] == 'pyarrow'
        and p['engine_sha256'] == f['engine_sha256'] == fingerprint()
        and p['status'] == 'PYARROW_PARITY_PASS' and p['files_passed'] == len(p['file_checks']) == 12
        and all(x['semantic_match'] for x in p['file_checks'])
        and f['status'] == 'FROZEN_FEED_AUDIT_PASS' and len(f['checks']) == 12
        and all(x['status'] == 'PASS' for x in f['checks']), 'PARITY_NOT_ACCEPTED')
    tests = ET.parse(root / 'control-tests.xml')
    req(len(tests.findall('.//testcase')) >= 62
        and not any(tests.findall('.//' + tag) for tag in ('failure', 'error', 'skipped'))
        and all(int(s.get(k, '0')) == 0 for s in tests.findall('.//testsuite')
                for k in ('failures', 'errors', 'skipped')), 'CONTROL_TESTS_NOT_ACCEPTED')
    if fresh['status'] == 'FRESH_VALIDATION_PASS':
        req(verify_feed(root / 'candidate/intelligence') == fresh['integrity'], 'VALIDATION_FEED_INTEGRITY')
    return r


def prepare_plan(store, validation, out, engine_commit, validation_record, initialize=False):
    store, validation, out = map(Path, (store, validation, out))
    req(not out.exists(), 'PLAN_ALREADY_EXISTS')
    r = verify_validation(validation, engine_commit)
    prior = git(store, 'rev-parse', 'HEAD')
    result = ci_promote.prepare(store, validation / 'candidate/release',
        validation / 'parity_receipt.json', initialize, validation / 'feed_audit_receipt.json')
    out.mkdir(parents=True)
    archive(validation, out / 'validation.zip')
    plan = dict(schema=1, operation='prepare', repository=REPO, status='NO_CHANGE',
        engine_commit=engine_commit, engine_sha256=fingerprint(), expected_state_sha=prior,
        source_run_id=r['source_run_id'], release_id=r['release_id'], initialize=bool(initialize),
        validation=validation_record, validation_files_sha256=files(validation),
        validation_zip_sha256=sha(out / 'validation.zip'), promotion_performed=False,
        writer_app_id=os.environ.get('STATE_WRITER_APP_ID') or None,
        writer_attestation_sha256=writer_attestation(),
        writer_setup_required=not bool(os.environ.get('STATE_WRITER_APP_ID') and os.environ.get('STATE_WRITER_ATTESTATION')),
        producing_run_id=os.environ.get('GITHUB_RUN_ID'), producing_attempt=os.environ.get('GITHUB_RUN_ATTEMPT'))
    if result['status'] != 'NO_CHANGE':
        git(store, 'config', 'user.name', 'github-actions[bot]')
        git(store, 'config', 'user.email', '41898282+github-actions[bot]@users.noreply.github.com')
        git(store, 'add', '--all')
        git(store, 'commit', '-m', 'data(wbb): accept provisional ' + r['release_id'])
        candidate = git(store, 'rev-parse', 'HEAD')
        git(store, 'bundle', 'create', str((out / 'state.bundle').resolve()), prior + '..refs/heads/analytics-state')
        plan.update(status='PLAN_READY', candidate_state_sha=candidate,
                    bundle_sha256=sha(out / 'state.bundle'))
    dump(out / 'plan.json', plan)
    return plan


def _same_files(a, b):
    req(files(a) == files(b), 'PREPARED_CONTENT_MISMATCH')


def inspect_plan(store, plan_dir, validation, engine_commit):
    """Verify in a disposable clone; do not change the caller's HEAD or branch."""
    store, plan_dir, validation = map(Path, (store, plan_dir, validation))
    plan = load(plan_dir / 'plan.json')
    req(plan['schema'] == 1 and plan['repository'] == REPO and plan['operation'] == 'prepare'
        and plan['engine_commit'] == engine_commit and plan['engine_sha256'] == fingerprint()
        and plan['promotion_performed'] is False, 'PLAN_BINDING_MISMATCH')
    req(plan['writer_app_id'] == (os.environ.get('STATE_WRITER_APP_ID') or None)
        and plan['writer_attestation_sha256'] == writer_attestation(), 'PLAN_WRITER_CHANGED')
    req(sha(plan_dir / 'validation.zip') == plan['validation_zip_sha256']
        and files(validation) == plan['validation_files_sha256'], 'VALIDATION_ARCHIVE_MISMATCH')
    r = verify_validation(validation, engine_commit)
    req((r['source_run_id'], r['release_id']) == (plan['source_run_id'], plan['release_id']), 'PLAN_RELEASE_MISMATCH')
    req(SHA.fullmatch(plan['expected_state_sha']) and not git(store, 'status', '--porcelain'), 'STATE_MOVED')
    head = git(store, 'rev-parse', 'HEAD')
    if plan['status'] == 'PLAN_READY' and head == plan.get('candidate_state_sha'):
        # A new job checks out the already-published commit, unlike the original writer.
        # Reconstruct its parent and still verify the full transaction before deduplicating.
        with tempfile.TemporaryDirectory(prefix='wbb-confirmed-plan-') as td:
            previous = Path(td) / 'state'
            subprocess.run(['git', 'clone', '--quiet', '--no-hardlinks', str(store.resolve()), str(previous)], check=True)
            git(previous, 'reset', '--hard', plan['expected_state_sha'])
            verified = inspect_plan(previous, plan_dir, validation, engine_commit)
        return dict(verified, status='NO_CHANGE', previously_published_plan=True, emit_fresh_referrals=False)
    req(head == plan['expected_state_sha'], 'STATE_MOVED')
    if plan['status'] == 'NO_CHANGE':
        old = pointer(store)
        req(old and old['high_water_run_id'] == r['source_run_id'], 'INVALID_NO_CHANGE_PLAN')
        matches = [x for x in old['history'] if x['action'] == 'PROMOTE' and x['source_run_id'] == r['source_run_id']]
        req(matches, 'INVALID_NO_CHANGE_PLAN')
        accepted = matches[-1]
        from state import same_source
        req(same_source(r, verify_release(store / 'releases' / accepted['release_id'], accepted['receipt_sha256'])[0]),
            'INVALID_NO_CHANGE_PLAN')
        return dict(plan, rolled_back=old['source_run_id'] != old['high_water_run_id'], emit_fresh_referrals=False)
    req(plan['status'] == 'PLAN_READY' and SHA.fullmatch(plan['candidate_state_sha'])
        and sha(plan_dir / 'state.bundle') == plan['bundle_sha256'], 'BUNDLE_HASH_MISMATCH')
    prior = pointer(store)
    req(bool(plan['initialize']) == (prior is None), 'INITIALIZATION_PLAN_MISMATCH')
    req(not prior or r['source_run_id'] > prior['high_water_run_id'], 'SOURCE_NOT_NEWER')
    with tempfile.TemporaryDirectory(prefix='wbb-plan-') as td:
        clone = Path(td) / 'state'
        subprocess.run(['git', 'clone', '--quiet', '--no-hardlinks', str(store.resolve()), str(clone)], check=True)
        git(clone, 'bundle', 'verify', str((plan_dir / 'state.bundle').resolve()))
        heads = git(clone, 'bundle', 'list-heads', str((plan_dir / 'state.bundle').resolve())).splitlines()
        req(heads == [plan['candidate_state_sha'] + ' refs/heads/analytics-state'], 'BUNDLE_REFS_MISMATCH')
        git(clone, 'fetch', '--quiet', str((plan_dir / 'state.bundle').resolve()),
            'refs/heads/analytics-state:refs/wbb/candidate')
        candidate = plan['candidate_state_sha']
        req(git(clone, 'rev-list', '--parents', '-n', '1', candidate).split() ==
            [candidate, plan['expected_state_sha']], 'PLAN_PARENT_MISMATCH')
        changes = git(clone, 'diff-tree', '--no-commit-id', '--name-status', '-r', candidate).splitlines()
        req(all(x.startswith(('A\t', 'M\t')) for x in changes), 'INVALID_STATE_CHANGE')
        changed = {x.split('\t', 1)[1] for x in changes}
        rid = r['release_id']
        req(all(x.startswith(('releases/' + rid + '/', 'audit/' + rid + '/'))
                or x in ('state/latest_accepted.json', 'state/latest_intelligence.json') for x in changed),
            'STATE_PATH_OUTSIDE_TRANSACTION')
        modes = git(clone, 'ls-tree', '-r', candidate).splitlines()
        req(all(x.split()[0] == '100644' for x in modes if x.split('\t', 1)[1] in changed), 'UNSAFE_STATE_MODE')
        git(clone, 'checkout', '--quiet', '--detach', candidate)
        accepted = pointer(clone)
        receipt, receipt_hash = verify_release(clone / 'releases' / rid)
        _same_files(clone / 'releases' / rid, validation / 'candidate/release')
        history = prior['history'] if prior else []
        req(accepted['history'][:-1] == history and len(accepted['history']) == len(history) + 1
            and accepted['revision'] == (prior['revision'] if prior else 0) + 1
            and accepted['release_id'] == rid, 'HISTORY_NOT_APPEND_ONLY')
        event = accepted['history'][-1]
        req(event['action'] == 'PROMOTE' and event['prior_release_id'] == (prior['release_id'] if prior else None)
            and event['receipt_sha256'] == receipt_hash and event['source_run_id'] == r['source_run_id'], 'HISTORY_EVENT_MISMATCH')
        req(set(event) == {'action', 'source_run_id', 'release_id', 'receipt_sha256', 'timestamp', 'prior_release_id'},
            'HISTORY_EVENT_MISMATCH')
        req(accepted == dict(state_schema_version=1, status='ACCEPTED_PROVISIONAL',
            revision=len(history) + 1, source_run_id=r['source_run_id'], high_water_run_id=r['source_run_id'],
            release_id=rid, receipt_sha256=receipt_hash, context_sha256=r['context_sha256'], history=history + [event]),
            'ACCEPTED_POINTER_MISMATCH')
        audit = clone / 'audit' / rid
        req((audit / 'parity_receipt.json').read_bytes() == (validation / 'parity_receipt.json').read_bytes()
            and (audit / 'feed_audit_receipt.json').read_bytes() == (validation / 'feed_audit_receipt.json').read_bytes(), 'AUDIT_PARITY_MISMATCH')
        previous = clone / 'releases' / prior['release_id'] if prior else None
        expected_feed = Path(td) / 'feed'
        build(clone / 'releases' / rid, expected_feed, previous)
        _same_files(expected_feed, audit / 'intelligence')
        expected = {'status': 'ACCEPTED_PROVISIONAL', 'revision': accepted['revision'], 'release_id': rid,
            'expected_remote_head': plan['expected_state_sha'],
            'comparison_status': 'NO_PRIOR_REMOTE_ACCEPTED_RELEASE',
            'intelligence_summary_sha256': sha(expected_feed / 'summary.json'),
            'intelligence_verification': verify_feed(expected_feed),
            'parity_receipt_sha256': sha(validation / 'parity_receipt.json'),
            'feed_parity_receipt_sha256': sha(validation / 'feed_audit_receipt.json'), 'scope': 'NATIVE_PROVISIONAL_ONLY'}
        expected_audit = {'parity_receipt.json', 'feed_audit_receipt.json', 'promotion_receipt.json'}
        expected_audit |= {'intelligence/' + n for n in files(expected_feed)}
        if prior:
            comparison = Path(td) / 'comparison'
            result = compare(previous, clone / 'releases' / rid, comparison)
            _same_files(comparison, audit / 'comparison')
            expected['comparison_status'] = result['status']
            expected['comparison_receipt_sha256'] = sha(comparison / 'comparison_receipt.json')
            expected_audit |= {'comparison/' + n for n in files(comparison)}
        req(set(files(audit)) == expected_audit and load(audit / 'promotion_receipt.json') == expected, 'AUDIT_TRANSACTION_MISMATCH')
        compact = dict(status='ACCEPTED_PROVISIONAL', release_id=rid, revision=accepted['revision'],
            source_run_id=r['source_run_id'], release_receipt_sha256=receipt_hash,
            summary_path=f'audit/{rid}/intelligence/summary.json', summary_sha256=expected['intelligence_summary_sha256'],
            promotion_receipt_sha256=sha(audit / 'promotion_receipt.json'), scope='NATIVE_PROVISIONAL_ONLY',
            production_authorized=False, combined_denominator_authorized=False)
        req(load(clone / 'state/latest_intelligence.json') == compact, 'COMPACT_POINTER_MISMATCH')
        expected_paths = {'releases/' + rid + '/' + n for n in files(validation / 'candidate/release')}
        expected_paths |= {'audit/' + rid + '/' + n for n in expected_audit}
        expected_paths |= {'state/latest_accepted.json', 'state/latest_intelligence.json'}
        req(changed == expected_paths, 'TRANSACTION_FILE_INVENTORY_MISMATCH')
    return plan


def verify_live_source(validation):
    r = load(Path(validation) / 'candidate/release/receipt.json')
    b = r['publication_binding']
    resolved = resolve(SOURCE_REPO, b['upstream_run_id'], os.environ['GH_TOKEN'])
    req(resolved == b, 'SOURCE_PUBLICATION_MOVED')


def publish(store, plan_dir, validation, engine_commit):
    guard(engine_commit, require_writer=True)
    verify_live_source(validation)
    plan = inspect_plan(store, plan_dir, validation, engine_commit)
    if plan['status'] == 'NO_CHANGE':
        return dict(status='NO_CHANGE', promotion_performed=False, remote_push_status='NOT_ATTEMPTED')
    remote_before = api_json('git/ref/heads/analytics-state')['object']['sha']
    if remote_before == plan['candidate_state_sha']:
        return dict(status='NO_CHANGE', promotion_performed=False, remote_push_status='NOT_ATTEMPTED',
                    state_commit=remote_before, previously_published_plan=True)
    req(remote_before == plan['expected_state_sha'], 'STATE_MOVED')
    git(store, 'fetch', '--quiet', str((Path(plan_dir) / 'state.bundle').resolve()),
        'refs/heads/analytics-state:refs/wbb/approved')
    # Credentials stay in memory and are attached only to this single fixed-ref push.
    req(os.environ.get('STATE_WRITE_TOKEN'), 'STATE_WRITE_TOKEN_REQUIRED')
    auth = base64.b64encode(('x-access-token:' + os.environ['STATE_WRITE_TOKEN']).encode()).decode()
    env = dict(os.environ, GIT_CONFIG_COUNT='1',
               GIT_CONFIG_KEY_0='http.https://github.com/.extraheader', GIT_CONFIG_VALUE_0='AUTHORIZATION: basic ' + auth)
    remote = 'https://github.com/' + REPO + '.git'
    result = subprocess.run(['git', '-C', str(store), 'push', remote,
        plan['candidate_state_sha'] + ':refs/heads/analytics-state'], env=env, capture_output=True, text=True)
    try:
        observed = api_json('git/ref/heads/analytics-state')['object']['sha']
    except Exception:
        observed = None
    if observed != plan['candidate_state_sha']:
        return dict(status='REMOTE_PROMOTION_UNCONFIRMED', promotion_performed=None, promotion_confirmed=False,
            remote_push_status='FAILED_OR_UNCONFIRMED', push_exit_code=result.returncode,
            expected_state_sha=plan['candidate_state_sha'], observed_state_sha=observed)
    return dict(status='ACCEPTED_PROVISIONAL', promotion_performed=True, remote_push_status='SUCCESS',
                state_commit=observed, source_run_id=plan['source_run_id'],
                release_id=plan['release_id'], production_authorized=False, combined_denominator_authorized=False)


def main():
    p = argparse.ArgumentParser()
    p.add_argument('operation', choices=['prepare', 'inspect', 'publish'])
    p.add_argument('--engine-sha', required=True)
    p.add_argument('--store', required=True)
    p.add_argument('--out', required=True)
    p.add_argument('--run-id', required=True)
    p.add_argument('--artifact-sha256', required=True)
    p.add_argument('--initialize', action='store_true')
    args = p.parse_args()
    guard(args.engine_sha, require_writer=args.operation != 'prepare')
    out = Path(args.out).resolve()
    with tempfile.TemporaryDirectory(prefix='wbb-artifact-') as td:
        td = Path(td)
        if args.operation == 'prepare':
            record = fetch_artifact(args.run_id, args.artifact_sha256, VALIDATION,
                'auto08-parity-{run}-{attempt}', td / 'validation')
            attempt = load(td / 'validation/attempt.json')
            req(str(attempt['run_id']) == record['run_id'] and int(attempt['run_attempt']) == record['attempt'],
                'VALIDATION_ATTEMPT_MISMATCH')
            verify_live_source(td / 'validation')
            result = prepare_plan(args.store, td / 'validation', out, args.engine_sha, record, args.initialize)
            if result['status'] == 'PLAN_READY':
                inspection = td / 'prepared-inspection'
                subprocess.run(['git', 'clone', '--quiet', '--no-hardlinks', str(Path(args.store).resolve()), str(inspection)], check=True)
                git(inspection, 'reset', '--hard', result['expected_state_sha'])
                inspect_plan(inspection, out, td / 'validation', args.engine_sha)
        else:
            record = fetch_artifact(args.run_id, args.artifact_sha256, WORKFLOW,
                'auto08-promotion-plan-{run}-{attempt}', td / 'plan')
            plan = load(td / 'plan/plan.json')
            req(set(files(td / 'plan')) == ({'plan.json', 'validation.zip', 'state.bundle'}
                if plan['status'] == 'PLAN_READY' else {'plan.json', 'validation.zip'}), 'PLAN_ARTIFACT_INVENTORY')
            req(str(plan['producing_run_id']) == record['run_id']
                and int(plan['producing_attempt']) == record['attempt'], 'PLAN_ATTEMPT_MISMATCH')
            extract((td / 'plan/validation.zip').read_bytes(), td / 'validation')
            original = fetch_artifact(plan['validation']['run_id'], plan['validation']['artifact_sha256'],
                VALIDATION, 'auto08-parity-{run}-{attempt}', td / 'original-validation')
            req(original == plan['validation'], 'ORIGINAL_VALIDATION_MOVED')
            _same_files(td / 'validation', td / 'original-validation')
            attempt = load(td / 'validation/attempt.json')
            req(str(attempt['run_id']) == original['run_id'] and int(attempt['run_attempt']) == original['attempt'],
                'VALIDATION_ATTEMPT_MISMATCH')
            verify_live_source(td / 'validation')
            if args.operation == 'publish':
                result = publish(args.store, td / 'plan', td / 'validation', args.engine_sha)
            else:
                result = inspect_plan(args.store, td / 'plan', td / 'validation', args.engine_sha)
            out.mkdir(parents=True)
            dump(out / 'result.json', result)
        print(json.dumps(result, indent=2))
        if os.environ.get('GITHUB_OUTPUT'):
            with open(os.environ['GITHUB_OUTPUT'], 'a') as f:
                f.write('status=' + result['status'] + '\n')
        if result['status'] == 'REMOTE_PROMOTION_UNCONFIRMED':
            return 2
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
