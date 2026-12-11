"""Refuse unsafe repository inputs before any signing or publication work."""

import hashlib
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from support import repo_file


@pytest.fixture
def builder():
    spec = importlib.util.spec_from_file_location(
        'build_repository', repo_file('scripts', 'build-repository.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize('name', ['../secret', '/etc/passwd', 'a/../../secret',
                                  './secret', 'a//secret', 'missing', ''])
def test_repository_manifest_cannot_name_an_outside_or_missing_file(builder, tmp_path, name):
    with pytest.raises(ValueError, match=r'repository (path|file)'):
        builder.relative_file(tmp_path, name)


@pytest.mark.parametrize('parent_link', [False, True])
def test_repository_manifest_cannot_follow_a_symlink(builder, tmp_path, parent_link):
    outside = tmp_path / 'outside'
    outside.mkdir()
    (outside / 'secret').write_text('not an artifact')
    root = tmp_path / 'repo'
    root.mkdir()
    if parent_link:
        (root / 'linked').symlink_to(outside, target_is_directory=True)
        name = 'linked/secret'
    else:
        (root / 'linked').symlink_to(outside / 'secret')
        name = 'linked'
    with pytest.raises(ValueError, match='regular repository file'):
        builder.relative_file(root, name)


def test_private_key_cannot_be_copied_into_public_repository(builder, tmp_path, monkeypatch):
    private = tmp_path / 'wrong.asc'
    private.write_text('-----BEGIN PGP PRIVATE KEY BLOCK-----\nsecret\n')
    monkeypatch.setattr(builder, 'run', lambda *_: pytest.fail('private material reached GnuPG'))
    with pytest.raises(ValueError, match='only a public'):
        builder.Signer(SimpleNamespace(public_key=private), tmp_path)


@pytest.mark.parametrize('secret_kind', ['sec', 'ssb'])
def test_public_armor_cannot_disguise_secret_key_packets(
        builder, tmp_path, monkeypatch, secret_kind):
    public = tmp_path / 'disguised.asc'
    public.write_text('-----BEGIN PGP PUBLIC KEY BLOCK-----\nencoded packets\n')
    args = SimpleNamespace(public_key=public, gnupghome=tmp_path / 'key', signing_key='A' * 40)
    listing = secret_kind + ':unknown:key:fields\nfpr:::::::::' + args.signing_key + ':\n'
    monkeypatch.setattr(builder, 'run',
                        lambda command, **_: listing if '--show-keys' in command else '')
    with pytest.raises(ValueError, match='private key packets'):
        builder.Signer(args, tmp_path)


@pytest.mark.parametrize('status', ['EXPKEYSIG', 'REVKEYSIG', 'EXPSIG',
                                   'BADSIG', 'ERRSIG', 'NO_PUBKEY'])
def test_cryptographically_valid_signature_does_not_override_key_failure(
        builder, tmp_path, monkeypatch, status):
    signer = builder.Signer.__new__(builder.Signer)
    signer.verify_home = tmp_path
    signer.keyring = tmp_path / 'public.gpg'
    # Even adding one good signature cannot hide another failed signer.
    output = '[GNUPG:] GOODSIG good signer\n[GNUPG:] VALIDSIG fingerprint\n'
    output += '[GNUPG:] ' + status + ' failed signer\n'
    monkeypatch.setattr(builder, 'run', lambda *_: output)
    with pytest.raises(ValueError, match='current, unrevoked signature'):
        signer.verify(tmp_path / 'signature.asc', tmp_path / 'repository.json')


def test_unrelated_expired_subkey_does_not_reject_a_current_signature(
        builder, tmp_path, monkeypatch):
    signer = builder.Signer.__new__(builder.Signer)
    signer.verify_home = tmp_path
    signer.keyring = tmp_path / 'public.gpg'
    output = ('[GNUPG:] KEYEXPIRED 100\n[GNUPG:] GOODSIG current signer\n'
              '[GNUPG:] VALIDSIG fingerprint\n')
    monkeypatch.setattr(builder, 'run', lambda *_: output)
    signer.verify(tmp_path / 'signature.asc', tmp_path / 'repository.json')


@pytest.mark.parametrize('codes', [('VALIDSIG',), ('GOODSIG',),
                                  ('GOODSIG', 'VALIDSIG', 'GOODSIG', 'VALIDSIG')])
def test_staging_requires_one_complete_signature_result(builder, tmp_path, monkeypatch, codes):
    signer = builder.Signer.__new__(builder.Signer)
    signer.verify_home = tmp_path
    signer.keyring = tmp_path / 'public.gpg'
    monkeypatch.setattr(builder, 'run',
                        lambda *_: ''.join('[GNUPG:] ' + code + ' value\n' for code in codes))
    with pytest.raises(ValueError, match='current, unrevoked signature'):
        signer.verify(tmp_path / 'signature.asc', tmp_path / 'repository.json')


@pytest.mark.parametrize('source', ['previous', 'packages', 'gnupghome'])
def test_staging_cannot_write_inside_an_input_or_keyring(builder, tmp_path, source):
    container = tmp_path / 'protected'
    container.mkdir()
    args = SimpleNamespace(output=container / 'new', previous=None, packages=None,
                           gnupghome=tmp_path / 'keyring')
    setattr(args, source, container)
    with pytest.raises(ValueError, match='outside inputs'):
        builder.build(args)
    assert not args.output.exists()


@pytest.fixture
def pair(tmp_path):
    for component, name in [('core', 'oscmix-desk'), ('app', 'oscmix-desk-app')]:
        artifact = tmp_path / (name + '.deb')
        artifact.write_bytes(component.encode())
        record = dict(artifact=artifact.name,
                      sha256=hashlib.sha256(artifact.read_bytes()).hexdigest(),
                      os_release='ID=debian\nVERSION_ID="13"\n',
                      format='deb', architecture='amd64',
                      source_commit='a' * 40, component=component, package_name=name,
                      package_version='0.8.0-1', development=False, dirty=False,
                      backend_commit='b' * 40, backend_protocol='ODK1',
                      backend_series_sha256='c' * 64)
        artifact.with_suffix('.deb.json').write_text(json.dumps(record))
    return tmp_path


@pytest.mark.parametrize('problem', ['wrong-platform', 'modified-package', 'development'])
def test_invalid_pair_is_refused_before_signing(builder, pair, problem, monkeypatch):
    manifest = pair / 'oscmix-desk.deb.json'
    record = json.loads(manifest.read_text())
    if problem == 'wrong-platform':
        record['os_release'] = 'ID=ubuntu\nVERSION_ID="26.04"\n'
    elif problem == 'modified-package':
        (pair / record['artifact']).write_bytes(b'modified')
    else:
        record['development'] = True
    manifest.write_text(json.dumps(record))
    # Manifests sort the app's first; allow its read-only header inspection, but
    # never permit signing while the complete pair has not been validated.
    def header(command, **kwargs):
        if command[-1] == 'Depends':
            return 'oscmix-desk (= 0.8.0-1)\n'
        return 'Package: oscmix-desk-app\nVersion: 0.8.0-1\nArchitecture: amd64\n'
    monkeypatch.setattr(builder, 'run', header)
    with pytest.raises(ValueError, match=r'distribution|digest|development'):
        builder.read_packages(pair, 'debian13', False, 'a' * 40)


def test_the_app_requires_an_exact_core_version_before_pair_is_accepted(
        builder, pair, monkeypatch):
    def header(command, **kwargs):
        if command[-1] == 'Depends':
            return 'oscmix-desk (>= 0.8.0-1)\n'
        return 'Package: oscmix-desk-app\nVersion: 0.8.0-1\nArchitecture: amd64\n'
    monkeypatch.setattr(builder, 'run', header)
    with pytest.raises(ValueError, match='the app does not require the exact core package'):
        builder.read_packages(pair, 'debian13', False, 'a' * 40)


def transitional(pair, kind='deb'):
    """The transitional package of the former GTK companion beside the pair."""
    artifact = pair / ('oscmix-desk-gtk.' + kind)
    artifact.write_bytes(b'gtk')
    record = json.loads((pair / 'oscmix-desk-app.deb.json').read_text())
    record.update(artifact=artifact.name, component='gtk', package_name='oscmix-desk-gtk',
                  sha256=hashlib.sha256(artifact.read_bytes()).hexdigest())
    artifact.with_suffix('.' + kind + '.json').write_text(json.dumps(record))


def headers(gtk_needs='oscmix-desk-app (= 0.8.0-1)'):
    """What dpkg-deb says of the three packages, by the file it is asked about."""
    def header(command, **kwargs):
        name = Path(command[2]).stem
        if command[-1] == 'Depends':
            return {'oscmix-desk': 'python3 (>= 3.12)\n', 'oscmix-desk-gtk': gtk_needs + '\n'}.get(
                name, 'oscmix-desk (= 0.8.0-1)\n')
        return 'Package: %s\nVersion: 0.8.0-1\nArchitecture: amd64\n' % name
    return header


def test_an_apt_repository_takes_the_transitional_package_with_service_and_app(
        builder, pair, monkeypatch):
    transitional(pair)
    monkeypatch.setattr(builder, 'run', headers())
    packages = builder.read_packages(pair, 'debian13', False, 'a' * 40)
    assert sorted(record['component'] for _, _, record in packages) == ['app', 'core', 'gtk']


def test_the_transitional_package_needs_the_app_of_exactly_its_version(
        builder, pair, monkeypatch):
    transitional(pair)
    monkeypatch.setattr(builder, 'run', headers('oscmix-desk-app (>= 0.8.0-1)'))
    with pytest.raises(ValueError, match='does not require the exact app version'):
        builder.read_packages(pair, 'debian13', False, 'a' * 40)


def test_the_transitional_package_comes_only_with_the_app(builder, pair, monkeypatch):
    transitional(pair)
    for path in pair.glob('oscmix-desk-app.*'):
        path.unlink()
    monkeypatch.setattr(builder, 'run', headers())
    with pytest.raises(ValueError, match='complete core/app pair'):
        builder.read_packages(pair, 'debian13', False, 'a' * 40)


def test_an_rpm_repository_takes_no_package_of_the_former_companion(builder, pair, monkeypatch):
    # RPM and pacman need none: the app's package obsoletes the companion.
    for path in pair.iterdir():
        record = json.loads(path.read_text()) if path.suffix == '.json' else None
        if record:
            record.update(format='rpm', os_release='ID=fedora\nVERSION_ID=45\n',
                          architecture='x86_64')
            artifact = pair / record['artifact']
            record['artifact'] = artifact.with_suffix('.rpm').name
            artifact.rename(pair / record['artifact'])
            path.unlink()
            (pair / (record['artifact'] + '.json')).write_text(json.dumps(record))
    manifest = pair / 'oscmix-desk-app.rpm.json'
    record = json.loads(manifest.read_text())
    record.update(component='gtk', package_name='oscmix-desk-gtk')
    manifest.write_text(json.dumps(record))
    monkeypatch.setattr(builder, 'run', lambda command, **kwargs: pytest.fail(
        'a package of no known component was looked into'))
    with pytest.raises(ValueError, match='unexpected package component'):
        builder.read_packages(pair, 'fedora45', False, 'a' * 40)


@pytest.mark.parametrize(('added', 'refused'), [([], False), (['repository'], True),
                                               (['core', 'app'], False)])
def test_a_snapshot_from_before_the_app_is_renewed_and_only_then_completed(
        builder, tmp_path, monkeypatch, added, refused):
    # The repositories of the releases up to 0.10 hold the GTK companion and no app.
    held = [dict(name=name, version='0.10.2-1')
            for name in ('oscmix-desk', 'oscmix-desk-gtk', 'oscmix-desk-repository')]
    args = SimpleNamespace(output=tmp_path / 'out', packages=tmp_path / 'input' if added else None,
                           previous=tmp_path / 'previous', gnupghome=tmp_path / 'keyring',
                           target='fedora45', development=False, expected_commit='a' * 40)
    names = dict(builder.PACKAGE_NAMES)
    monkeypatch.setattr(builder, 'read_packages', lambda *_: [
        (None, None, dict(component=component, package_name=names[component]))
        for component in added])
    monkeypatch.setattr(builder, 'Signer', lambda *_: None)
    monkeypatch.setattr(builder, 'restore_previous', lambda *_: dict(packages=list(held)))

    class Passed(Exception):
        pass

    def reached(*_):
        raise Passed

    # What comes after the rule in an RPM channel: the signatures of what it holds.
    monkeypatch.setattr(builder, 'refresh_rpm_signatures', reached)
    with pytest.raises(ValueError if refused else Passed) as said:
        builder.build(args)
    if refused:
        assert str(said.value) == 'repository snapshot would lack a required package component'


def test_repository_client_update_does_not_require_rebuilding_the_backend(
        builder, pair, monkeypatch):
    source = pair / 'oscmix-desk.deb.json'
    record = json.loads(source.read_text())
    for path in pair.iterdir():
        path.unlink()
    record.update(component='repository', package_name='oscmix-desk-repository',
                  artifact='oscmix-desk-repository.deb', package_version='0.8.0-2')
    for field in list(record):
        if field.startswith('backend_'):
            del record[field]
    package = pair / record['artifact']
    package.write_bytes(b'repository-client')
    record['sha256'] = hashlib.sha256(package.read_bytes()).hexdigest()
    package.with_suffix('.deb.json').write_text(json.dumps(record))

    def header(command, **kwargs):
        if command[-1] == 'Depends':
            return 'python3, gnupg, gpgv, apt, python3-apt\n'
        return 'Package: oscmix-desk-repository\nVersion: 0.8.0-2\nArchitecture: amd64\n'

    monkeypatch.setattr(builder, 'run', header)
    packages = builder.read_packages(pair, 'debian13', False, 'a' * 40)
    assert len(packages) == 1
    assert packages[0][2]['component'] == 'repository'


def test_initial_repository_requires_the_packaged_subscription(builder, tmp_path, monkeypatch):
    args = SimpleNamespace(output=tmp_path / 'out', packages=tmp_path / 'input', previous=None,
                           gnupghome=tmp_path / 'keyring', target='debian13',
                           development=True, expected_commit='a' * 40)
    monkeypatch.setattr(builder, 'read_packages',
                        lambda *_: [(None, None, dict(component='core')),
                                    (None, None, dict(component='app'))])
    with pytest.raises(ValueError, match='initial repository requires'):
        builder.build(args)
    assert not args.output.exists()


class Signing(Exception):
    """The build got as far as its signing key."""


def test_an_initial_apt_repository_may_hold_the_transitional_package(
        builder, tmp_path, monkeypatch):
    args = SimpleNamespace(output=tmp_path / 'out', packages=tmp_path / 'input', previous=None,
                           gnupghome=tmp_path / 'keyring', target='debian13',
                           development=True, expected_commit='a' * 40)

    def four(*_):
        return [(None, None, dict(component=name))
                for name in ('core', 'app', 'repository', 'gtk')]

    def signer(*_):
        raise Signing

    monkeypatch.setattr(builder, 'read_packages', four)
    monkeypatch.setattr(builder, 'Signer', signer)
    with pytest.raises(Signing):
        builder.build(args)


@pytest.mark.parametrize('epoch', [99, 100])
def test_publication_time_must_advance_before_copying_old_content(builder, tmp_path, epoch):
    previous = tmp_path / 'previous'
    previous.mkdir()
    (previous / 'repository.json').write_text(json.dumps(dict(
        schema=1, files={}, target='debian13', development=True, snapshot='first', epoch=100)))
    (previous / 'repository.json.asc').touch()
    args = SimpleNamespace(previous=previous, output=tmp_path / 'new', target='debian13',
                           development=True, snapshot='second', epoch=epoch)
    with pytest.raises(ValueError, match='epoch must be later'):
        builder.restore_previous(args, SimpleNamespace(verify=lambda *_: None))
    assert not args.output.exists()


def test_previous_snapshot_is_fully_checked_before_any_file_is_copied(builder, tmp_path):
    previous = tmp_path / 'previous'
    previous.mkdir()
    (previous / 'first').write_bytes(b'valid')
    (previous / 'second').write_bytes(b'modified')
    (previous / 'repository.json').write_text(json.dumps(dict(
        schema=1, files={'first': builder.sha(previous / 'first'), 'second': '0' * 64},
        target='debian13', development=True, snapshot='first', epoch=100)))
    (previous / 'repository.json.asc').touch()
    args = SimpleNamespace(previous=previous, output=tmp_path / 'new', target='debian13',
                           development=True, snapshot='second', epoch=101)
    with pytest.raises(ValueError, match='altered file: second'):
        builder.restore_previous(args, SimpleNamespace(verify=lambda *_: None))
    assert not args.output.exists()


@pytest.mark.parametrize('record', [None, [], {}, dict(schema=2, files={}),
                                   dict(schema=1, files=[])])
def test_unknown_snapshot_format_cannot_be_reused(builder, tmp_path, record):
    (tmp_path / 'repository.json').write_text(json.dumps(record))
    (tmp_path / 'repository.json.asc').touch()
    with pytest.raises(ValueError, match='unknown or incomplete'):
        builder.read_snapshot(tmp_path, SimpleNamespace(verify=lambda *_: None))


@pytest.mark.parametrize('digest', [None, [], 'not-a-sha256'])
def test_invalid_snapshot_digest_cannot_be_reused(builder, tmp_path, digest):
    (tmp_path / 'repository.json').write_text(json.dumps(dict(schema=1, files={'file': digest})))
    (tmp_path / 'repository.json.asc').touch()
    with pytest.raises(ValueError, match='missing or altered file'):
        builder.read_snapshot(tmp_path, SimpleNamespace(verify=lambda *_: None))


@pytest.mark.parametrize('proof', ['missing', 'unavailable', 'verified', 'changed-file'])
def test_invalid_old_signature_needs_independent_publisher_proof_before_reuse(
        builder, tmp_path, monkeypatch, proof):
    previous = tmp_path / 'previous'
    previous.mkdir()
    payload = previous / 'payload'
    payload.write_bytes(b'historical bytes')
    record = dict(schema=1, files={'payload': builder.sha(payload)}, packages=[],
                  target='debian13', development=False, snapshot='old', epoch=100,
                  source_commit='a' * 40)
    (previous / 'repository.json').write_text(json.dumps(record))
    (previous / 'repository.json.asc').write_bytes(b'old invalid signature')
    args = SimpleNamespace(previous=previous, packages=None, output=tmp_path / 'new',
                           target='debian13', development=False, snapshot='renewed', epoch=101,
                           expected_commit='a' * 40, gh='selected-gh',
                           previous_publication_commit=None if proof == 'missing' else 'b' * 40,
                           previous_attestation=tmp_path / 'publication.jsonl',
                           publication_trusted_root=tmp_path / 'roots.jsonl')
    calls = []

    def invalid_signature(*_):
        raise ValueError('old GPG signature expired or revoked')

    def publisher(command):
        calls.append(command)
        if proof == 'unavailable':
            raise builder.subprocess.CalledProcessError(1, command)

    monkeypatch.setattr(builder, 'run', publisher)
    if proof == 'changed-file':
        payload.write_bytes(b'changed after attestation')
    if proof == 'verified':
        assert builder.restore_previous(args, SimpleNamespace(verify=invalid_signature)) == record
        assert (args.output / 'payload').read_bytes() == b'historical bytes'
    else:
        with pytest.raises((ValueError, builder.subprocess.CalledProcessError)):
            builder.restore_previous(args, SimpleNamespace(verify=invalid_signature))
        assert not args.output.exists()
    if proof == 'missing':
        assert not calls  # No automatic fallback after a GPG failure.
    else:
        assert calls == [[
            'selected-gh', 'attestation', 'verify', previous / 'repository.json',
            '--repo', 'relative23/oscmix-desk', '--signer-workflow',
            'relative23/oscmix-desk/.github/workflows/repository-publication.yml',
            '--signer-digest', 'b' * 40, '--source-ref', 'refs/heads/main',
            '--source-digest', 'b' * 40, '--predicate-type', 'https://slsa.dev/provenance/v1',
            '--deny-self-hosted-runners', '--bundle', args.previous_attestation,
            '--custom-trusted-root', args.publication_trusted_root]]


@pytest.mark.parametrize('commit', ['', 'main', 'a' * 39, 'a' * 41, '--anything'])
def test_publication_recovery_cannot_follow_a_moving_or_ambiguous_workflow(
        builder, tmp_path, monkeypatch, commit):
    monkeypatch.setattr(builder, 'run', lambda *_: pytest.fail('invalid identity reached gh'))
    with pytest.raises(ValueError, match='full workflow commit'):
        builder.verify_publication_provenance(tmp_path / 'repository.json', commit)


@pytest.mark.parametrize(('tags', 'expected'), [
    ('PAYLOADDIGEST\nPAYLOADDIGESTALT\nSHA256HEADER\n', 'PAYLOADDIGEST'),   # RPM 4
    ('PAYLOADSHA256\nPAYLOADSHA256ALT\nPAYLOADSHA512\nSHA256HEADER\n', 'PAYLOADSHA256'),  # RPM 6
])
def test_the_payload_digest_is_queried_under_either_rpm_generation_s_name(
        builder, monkeypatch, tags, expected):
    header, payload = 'a' * 64, 'b' * 64
    calls = []

    def rpm(command, **kwargs):
        calls.append(command)
        if command == ['rpm', '--querytags']:
            return tags
        return header + '\n' + payload + '\n'
    monkeypatch.setattr(builder, 'run', rpm)
    assert builder.rpm_payload_identity('package.rpm') == header + '\n' + payload + '\n'
    assert calls[-1] == ['rpm', '-qp', '--queryformat',
                         '%{SHA256HEADER}\n%{' + expected + '}\n', 'package.rpm']


def test_an_rpm_without_a_payload_digest_tag_or_value_is_refused(builder, monkeypatch):
    monkeypatch.setattr(builder, 'run', lambda command, **kwargs: 'SHA256HEADER\n')
    with pytest.raises(ValueError, match='no payload digest tag'):
        builder.rpm_payload_identity('package.rpm')

    def unset(command, **kwargs):
        return 'PAYLOADSHA256\n' if command[1] == '--querytags' else 'a' * 64 + '\n(none)\n'
    monkeypatch.setattr(builder, 'run', unset)
    with pytest.raises(ValueError, match='strong immutable-header or payload digest'):
        builder.rpm_payload_identity('package.rpm')


def test_a_failed_command_says_what_it_wrote(builder):
    # 2026-11-15 the release run lost a fixture key to `gpg --quick-gen-key` exit 2, and the
    # traceback named only the status.
    with pytest.raises(builder.subprocess.CalledProcessError) as failed:
        builder.run(["sh", "-c", "echo 'gpg: agent_genkey failed: No such file' >&2; exit 2"])
    assert failed.value.returncode == 2
    assert "agent_genkey failed: No such file" in str(failed.value)
