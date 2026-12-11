"""The release asset with the source of the desktop app's toolkit: Slint's source archive
and every crate the components record names, each only with its known hash, in one tar
whose bytes depend on these inputs alone; and the release workflow publishes it."""

import hashlib
import json
import subprocess
import sys
import tarfile

import pytest
from support import repo_file

SCRIPT = repo_file('scripts/slint-source.py')
SOURCE = b'source archive of the fixture'
CRATES = {('alpha', '1.0'): b'crate alpha', ('beta', '2.1'): b'crate beta'}
RENDERER = b'source of the renderer'


def digest(data):
    return hashlib.sha256(data).hexdigest()


@pytest.fixture
def setup(tmp_path):
    """Pins, a components record and a folder with every input."""
    pins = tmp_path / 'pins' / 'slint-wheels.json'
    pins.parent.mkdir()
    pins.write_text(json.dumps({'version': '9.8.7', 'source': {
        'file': 'slint-9.8.7.tar.gz', 'sha256': digest(SOURCE),
        'url': 'https://example.org/slint-9.8.7.tar.gz'}, 'built_in_sources': [{
            'name': 'Renderer', 'file': 'renderer-1.tar.gz', 'sha256': digest(RENDERER),
            'url': 'https://example.org/renderer/1', 'why': 'built into the binary'}]}))
    components = [{'name': name, 'version': version, 'sha256': digest(data)}
                  for (name, version), data in CRATES.items()]
    # Slint's own parts are in the source archive: no crate, no hash.
    components.append({'name': 'i-slint-core', 'version': '9.8.7', 'sha256': None})
    pins.with_name('slint-components.json').write_text(
        json.dumps({'version': '9.8.7', 'components': components}))
    inputs = tmp_path / 'inputs'
    (inputs / 'crates').mkdir(parents=True)
    (inputs / 'slint-9.8.7.tar.gz').write_bytes(SOURCE)
    (inputs / 'built-in').mkdir()
    (inputs / 'built-in' / 'renderer-1.tar.gz').write_bytes(RENDERER)
    for (name, version), data in CRATES.items():
        (inputs / 'crates' / ('%s-%s.crate' % (name, version))).write_bytes(data)
    return pins, inputs, tmp_path / 'out'


def make(pins, inputs, output):
    return subprocess.run([sys.executable, str(SCRIPT), '--inputs', str(inputs),
                           '--output', str(output), '--pins', str(pins)],
                          capture_output=True, text=True, check=False)


def test_the_asset_holds_the_source_the_crates_and_their_hashes(setup):
    pins, inputs, output = setup
    result = make(pins, inputs, output)
    assert result.returncode == 0, result.stderr
    asset = output / 'slint-9.8.7-source.tar'
    with tarfile.open(asset) as tar:
        names = tar.getnames()
        read = {info.name: tar.extractfile(info).read() for info in tar.getmembers()
                if info.isfile()}
        owners = {(info.uid, info.gid, info.mtime) for info in tar.getmembers()}
    assert names == ['slint-9.8.7-source', 'slint-9.8.7-source/built-in',
                     'slint-9.8.7-source/crates',
                     'slint-9.8.7-source/README', 'slint-9.8.7-source/SHA256SUMS',
                     'slint-9.8.7-source/built-in/renderer-1.tar.gz',
                     'slint-9.8.7-source/crates/alpha-1.0.crate',
                     'slint-9.8.7-source/crates/beta-2.1.crate',
                     'slint-9.8.7-source/slint-9.8.7.tar.gz']
    assert owners == {(0, 0, 0)}
    assert read['slint-9.8.7-source/slint-9.8.7.tar.gz'] == SOURCE
    assert read['slint-9.8.7-source/crates/beta-2.1.crate'] == b'crate beta'
    readme = read['slint-9.8.7-source/README'].decode()
    assert readme.startswith('The source of Slint 9.8.7 as the desktop app of oscmix-desk')
    assert '- crates/: the 2 crates of crates.io' in readme
    assert '(https://example.org/slint-9.8.7.tar.gz)' in readme
    assert ('  renderer-1.tar.gz: Renderer, built into the binary '
            '(https://example.org/renderer/1)\n') in readme
    assert read['slint-9.8.7-source/built-in/renderer-1.tar.gz'] == RENDERER
    sums = read['slint-9.8.7-source/SHA256SUMS'].decode().splitlines()
    assert sums == ['%s  README' % digest(read['slint-9.8.7-source/README']),
                    '%s  built-in/renderer-1.tar.gz' % digest(RENDERER),
                    '%s  crates/alpha-1.0.crate' % digest(b'crate alpha'),
                    '%s  crates/beta-2.1.crate' % digest(b'crate beta'),
                    '%s  slint-9.8.7.tar.gz' % digest(SOURCE)]
    first = asset.read_bytes()
    assert make(pins, inputs, output).returncode == 0
    assert asset.read_bytes() == first


def test_an_input_with_another_hash_makes_no_asset(setup):
    pins, inputs, output = setup
    (inputs / 'crates' / 'alpha-1.0.crate').write_bytes(b'another crate')
    result = make(pins, inputs, output)
    assert result.returncode == 1
    assert 'alpha-1.0.crate is not the file that is expected' in result.stderr
    assert not output.exists()


def test_a_record_of_another_version_makes_no_asset(setup):
    pins, inputs, output = setup
    record = pins.with_name('slint-components.json')
    record.write_text(record.read_text().replace('"version": "9.8.7", "components"',
                                                 '"version": "9.8.8", "components"'))
    result = make(pins, inputs, output)
    assert result.returncode == 1
    assert 'written for Slint 9.8.8, the pins name 9.8.7' in result.stderr


def test_the_asset_names_every_crate_of_the_kept_record_and_the_pinned_source():
    record = json.loads(repo_file('packaging/slint-components.json').read_text())
    pins = json.loads(repo_file('packaging/slint-wheels.json').read_text())
    code = ('import importlib.util, json, sys; '
            'spec = importlib.util.spec_from_file_location("s", sys.argv[1]); '
            'module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module); '
            'print(json.dumps(module.inputs(json.load(open(sys.argv[2])), '
            'json.load(open(sys.argv[3])))))')
    wanted = json.loads(subprocess.run(
        [sys.executable, '-c', code, str(SCRIPT), str(repo_file('packaging/slint-wheels.json')),
         str(repo_file('packaging/slint-components.json'))],
        capture_output=True, text=True, check=True).stdout)
    assert wanted[0] == [pins['source']['file'], pins['source']['sha256'], pins['source']['url']]
    crates = [part for part in record['components'] if part['sha256']]
    assert len(wanted) == 1 + len(crates) + 3 == 499
    assert wanted[1:-3] == [['crates/%s-%s.crate' % (part['name'], part['version']),
                             part['sha256'], 'https://static.crates.io/crates/%s/%s-%s.crate'
                             % (part['name'], part['name'], part['version'])]
                            for part in crates]
    # Skia as skia-bindings 0.157.0 builds it, and the two parts of its
    # third-party code seen in the x86-64 binary, at the revisions its DEPS pins.
    assert wanted[-3:] == [
        ['built-in/skia-6a8fe80eadfac737c12e64229a1b9530bc78f3d1.tar.gz',
         'dad0161d334409990f6f4409d1a26c1b0389e1668b79c0e175aecef651fd346d',
         ('https://codeload.github.com/rust-skia/skia/tar.gz/'
          '6a8fe80eadfac737c12e64229a1b9530bc78f3d1')],
        ['built-in/wuffs-7411f488fe2e2c205c3d3b3d28638b7356522930.tar.gz',
         'b997ca9d2d46ceb0047480fe9ee2aecb9a01a9664d450d7e1d087de2f102b468',
         ('https://codeload.github.com/google/wuffs-mirror-release-c/tar.gz/'
          '7411f488fe2e2c205c3d3b3d28638b7356522930')],
        ['built-in/vma-eb744ea7a2b17040121b4bbb4d6f9e8a77e3cae7.tar.gz',
         '882fcdc62506062c8f7b1e05194ac9d71b7df52ddf10d51d6bd31ce1eb8717a2',
         ('https://codeload.github.com/GPUOpen-LibrariesAndSDKs/VulkanMemoryAllocator/tar.gz/'
          'eb744ea7a2b17040121b4bbb4d6f9e8a77e3cae7')]]


def test_the_release_publishes_the_asset_beside_the_packages():
    workflow = repo_file('.github/workflows/release.yml').read_text()
    step = workflow.index('- name: Mirror the source of the desktop app\'s toolkit')
    assert step < workflow.index('- name: Collect all qualified native packages')
    assert ('python scripts/slint-source.py --fetch --inputs build/slint-inputs '
            '--output build/release') in workflow[step:]


def test_the_notice_says_where_the_toolkits_source_is():
    notice = ' '.join(repo_file('COPYRIGHT').read_text().split())
    assert ('is offered beside the packages of every release that ships the app, as the '
            'asset slint-<version>-source.tar of '
            'https://github.com/relative23/oscmix-desk/releases.') in notice
