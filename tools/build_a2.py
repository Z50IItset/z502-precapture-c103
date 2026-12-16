#!/usr/bin/env python3
# Copyright (C) 2026 Z50IItset
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Build map-guarded, non-installable C1.03 A2 candidates."""
from __future__ import annotations
import argparse
import hashlib
import json
import os
import shlex
import subprocess
import sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = PROJECT / 'build/a2'
DEFAULT_MAP = PROJECT / 'config/c103-a2-five-role-map.json'
EXPECTED_FW_SHA256 = '824b1cfbaca58e29351bf997eb385bc04eb84da8006074968dff5764dd7ef7a8'
EXPECTED_MAP_SHA256 = 'f99ae6f5374582450463fddae7270832385ff9468b9fa5f4238edd2385d37147'

class BuildError(RuntimeError):
    pass

def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()

def va(value: str) -> int:
    return int(value, 0)

def word_at(data: bytes, address: int, base: int) -> int:
    offset = address - base
    if offset < 0 or offset + 4 > len(data):
        raise BuildError('VA outside firmware: ' + hex(address))
    return int.from_bytes(data[offset:offset + 4], 'little')

def encode_branch(source: int, target: int, link: bool) -> int:
    delta = target - source
    if delta & 3:
        raise BuildError('unaligned branch: ' + hex(source) + ' -> ' + hex(target))
    imm = delta >> 2
    if not -(1 << 25) <= imm < (1 << 25):
        raise BuildError('branch out of ±128 MiB range: ' + hex(source) + ' -> ' + hex(target))
    return (0x94000000 if link else 0x14000000) | (imm & 0x03ffffff)

def decode_branch(word: int, source: int):
    opcode = word & 0xfc000000
    if opcode not in (0x14000000, 0x94000000):
        return None
    imm = word & 0x03ffffff
    if imm & (1 << 25):
        imm -= 1 << 26
    return source + (imm << 2), opcode == 0x94000000

def to_wsl(path: Path) -> str:
    full = str(path.resolve())
    drive, tail = os.path.splitdrive(full)
    if not drive or not tail:
        raise BuildError('expected Windows drive path: ' + full)
    return '/mnt/' + drive[0].lower() + tail.replace(chr(92), '/')

def run_wsl(command: str, cwd: Path, distro: str, log_path: Path) -> None:
    shell = 'cd -- ' + shlex.quote(to_wsl(cwd)) + ' && ' + command
    argv = ['wsl.exe', '-d', distro, '--exec', 'bash', '-lc', shell]
    result = subprocess.run(argv, stdin=subprocess.DEVNULL, text=True, encoding='utf-8', errors='replace', capture_output=True)
    log = ['COMMAND: ' + subprocess.list2cmdline(argv), 'EXIT: ' + str(result.returncode), '--- stdout ---', result.stdout, '--- stderr ---', result.stderr]
    log_path.write_text('\n'.join(log) + '\n', encoding='utf-8')
    if result.returncode:
        raise BuildError('WSL build failed; inspect ' + str(log_path))

def parse_symbols(text: str) -> dict[str, int]:
    symbols = {}
    for line in text.splitlines():
        parts = line.split()
        if len(parts) >= 3:
            try:
                symbols[parts[-1]] = int(parts[0], 16)
            except ValueError:
                pass
    return symbols

def parse_sections(text: str) -> dict[str, int]:
    result = {}
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped.startswith('[') or ']' not in stripped:
            continue
        fields = stripped.split(']', 1)[1].split()
        if len(fields) >= 5:
            try:
                result[fields[0]] = int(fields[4], 16)
            except ValueError:
                pass
    return result

def guard_rows(mapping: dict) -> list[dict]:
    result = {}
    for name in ('mark', 'keep', 're_store', 'fill', 'release'):
        for site in mapping['roles'][name]['call_sites']:
            for item in site['guard']['instructions']:
                address = va(item['va'])
                word = int(item['word'], 16)
                if address in result and result[address]['word'] != word:
                    raise BuildError('conflicting guards at ' + hex(address))
                result[address] = {'role': name, 'va': address, 'word': word}
    return list(result.values())

def verify_map_guards(image: bytes, base: int, mapping: dict) -> None:
    for row in guard_rows(mapping):
        actual = word_at(image, row['va'], base)
        if actual != row['word']:
            raise BuildError('instruction guard mismatch at ' + hex(row['va']))
    refs = {item['target_va']: sorted(item['call_vas']) for item in mapping['direct_xref_checks']}
    for name in ('mark', 'fill'):
        role = mapping['roles'][name]
        expected = sorted(site['call_va'] for site in role['call_sites'])
        if refs.get(role['target_va']) != expected:
            raise BuildError(name + ' direct caller set differs from map')
    for item in mapping['direct_xref_checks']:
        target = va(item['target_va'])
        for call in item['call_vas']:
            address = va(call)
            decoded = decode_branch(word_at(image, address, base), address)
            if decoded != (target, True):
                raise BuildError('direct xref mismatch at ' + hex(address))

def write_include(mapping: dict, path: Path, cave_start: int) -> None:
    roles = mapping['roles']
    sites = roles['fill']['call_sites']
    words = []
    for site in sites:
        post = va(site['call_va']) + 4
        guard = next((g for g in site['guard']['instructions'] if va(g['va']) == post), None)
        if guard is None:
            raise BuildError('missing post-call fill instruction guard')
        words.append(int(guard['word'], 16))
    if len(sites) != 2:
        raise BuildError('expected exactly two fill post-call hooks')
    branch_words = {
        'A2_MARK_BRANCH': encode_branch(cave_start, va(roles['mark']['target_va']), False),
        'A2_KEEP_BRANCH': encode_branch(cave_start + 4, va(roles['keep']['target_va']), False),
        'A2_RESTORE_BRANCH': encode_branch(cave_start + 8, va(roles['re_store']['target_va']), False),
        'A2_RELEASE_BRANCH': encode_branch(cave_start + 12, va(roles['release']['target_va']), False),
        'A2_FILL0_BRANCH': encode_branch(cave_start + 20, va(sites[0]['call_va']) + 8, False),
        'A2_FILL1_BRANCH': encode_branch(cave_start + 28, va(sites[1]['call_va']) + 8, False),
    }
    content = [
        '.equ A2_FILL0_WORD, ' + hex(words[0]),
        '.equ A2_FILL1_WORD, ' + hex(words[1]),
    ] + ['.equ ' + name + ', ' + hex(value) for name, value in branch_words.items()]
    path.write_text('\n'.join(content) + '\n', encoding='utf-8')

def build_one(label: str, enable: int, mode: int, mapping: dict, image: bytes, base: int, cave_start: int, cave_end: int, output: Path, distro: str) -> dict:
    if output.exists():
        raise BuildError('refusing to reuse candidate directory: ' + str(output))
    output.mkdir(parents=True)
    inc = output / 'a2_generated.inc'
    write_include(mapping, inc, cave_start)
    wdir = to_wsl(output)
    src = to_wsl(PROJECT / 'src/a2')
    cfg = '-DA2_ENABLE=' + str(enable) + ' -DA2_MODE=' + str(mode)
    commands = [
        'aarch64-linux-gnu-gcc-14 -ffixed-x18 -fno-pic -fno-pie -fno-stack-protector -ffreestanding -fno-builtin -c -x assembler-with-cpp -I' + shlex.quote(wdir) + ' ' + shlex.quote(src + '/payload.S') + ' -o ' + shlex.quote(wdir + '/payload.o'),
        'aarch64-linux-gnu-gcc-14 -ffixed-x18 -fno-pic -fno-pie -fno-stack-protector -ffreestanding -fno-builtin ' + cfg + ' -c ' + shlex.quote(src + '/config.c') + ' -o ' + shlex.quote(wdir + '/config.o'),
        'aarch64-linux-gnu-gcc-14 -nostdlib -no-pie -Wl,-T,' + shlex.quote(src + '/payload.ld') + ' -Wl,--defsym,A2_PAYLOAD_BASE=' + hex(cave_start) + ' -Wl,--build-id=none ' + shlex.quote(wdir + '/payload.o') + ' ' + shlex.quote(wdir + '/config.o') + ' -o ' + shlex.quote(wdir + '/a2.elf'),
        'aarch64-linux-gnu-objcopy -O binary ' + shlex.quote(wdir + '/a2.elf') + ' ' + shlex.quote(wdir + '/payload.bin'),
        'aarch64-linux-gnu-nm -n ' + shlex.quote(wdir + '/a2.elf') + ' > ' + shlex.quote(wdir + '/symbols.txt'),
        'aarch64-linux-gnu-readelf -W -S -r ' + shlex.quote(wdir + '/a2.elf') + ' > ' + shlex.quote(wdir + '/elf-sections.txt'),
        'aarch64-linux-gnu-objdump -d ' + shlex.quote(wdir + '/a2.elf') + ' > ' + shlex.quote(wdir + '/payload.disasm'),
    ]
    run_wsl(' && '.join(commands), PROJECT, distro, output / 'build.log')
    payload = (output / 'payload.bin').read_bytes()
    if not payload or len(payload) > 8192 or cave_start + len(payload) > cave_end:
        raise BuildError('payload is empty, exceeds 8 KiB, or leaves the mapped code cave')
    symbols = parse_symbols((output / 'symbols.txt').read_text(encoding='utf-8'))
    names = ('a2_mark', 'a2_keep', 'a2_restore', 'a2_release', 'a2_fill0', 'a2_fill1')
    if any(name not in symbols for name in names):
        raise BuildError('missing wrapper symbol')
    expected_offsets = {'a2_mark': 0, 'a2_keep': 4, 'a2_restore': 8, 'a2_release': 12, 'a2_fill0': 16, 'a2_fill1': 24}
    if any(symbols[name] != cave_start + offset for name, offset in expected_offsets.items()):
        raise BuildError('payload wrapper offsets differ from generated branch layout')
    elf_text = (output / 'elf-sections.txt').read_text(encoding='utf-8')
    sections = parse_sections(elf_text)
    for name in ('.data', '.bss', '.got'):
        if sections.get(name, 0) != 0:
            raise BuildError('forbidden payload section is nonzero: ' + name)
    if 'There are no relocations in this file' not in elf_text:
        raise BuildError('linked payload retains relocations')
    unit = next((x for x in mapping['nor_units']['unit_ranges'] if va(x['va_start']) <= cave_start < va(x['va_end_exclusive'])), None)
    if unit is None or unit['index'] != 26:
        raise BuildError('payload code cave does not resolve to NOR unit 26')
    # Audit the tail branches encoded by the assembler against mapped original functions.
    for symbol, target_key in (('a2_mark', 'mark'), ('a2_keep', 'keep'), ('a2_restore', 're_store'), ('a2_release', 'release')):
        address = symbols[symbol]
        off = address - cave_start
        decoded = decode_branch(int.from_bytes(payload[off:off + 4], 'little'), address)
        target = va(mapping['roles'][target_key]['target_va'])
        if decoded != (target, False):
            raise BuildError(symbol + ' does not tail-branch to its mapped target')
    for index, symbol in enumerate(('a2_fill0', 'a2_fill1')):
        address = symbols[symbol]
        off = address - cave_start
        expected = int(next(g['word'] for g in mapping['roles']['fill']['call_sites'][index]['guard']['instructions'] if va(g['va']) == va(mapping['roles']['fill']['call_sites'][index]['call_va']) + 4), 16)
        if int.from_bytes(payload[off:off + 4], 'little') != expected:
            raise BuildError(symbol + ' does not replay the guarded original instruction')
        decoded = decode_branch(int.from_bytes(payload[off + 4:off + 8], 'little'), address + 4)
        if decoded != (va(mapping['roles']['fill']['call_sites'][index]['call_va']) + 8, False):
            raise BuildError(symbol + ' does not branch to the original continuation')
    patched = bytearray(image)
    patches = []
    wrappers = {'mark': 'a2_mark', 'keep': 'a2_keep', 're_store': 'a2_restore', 'release': 'a2_release'}
    for role_name, symbol in wrappers.items():
        for site in mapping['roles'][role_name]['call_sites']:
            address = va(site['call_va'])
            expected = int(site['instruction_word'], 16)
            if word_at(image, address, base) != expected:
                raise BuildError('call instruction mismatch at ' + hex(address))
            target = symbols[symbol]
            new = encode_branch(address, target, True)
            patched[address - base:address - base + 4] = new.to_bytes(4, 'little')
            patches.append({'role': role_name, 'site_va': hex(address), 'old_word': hex(expected), 'new_word': hex(new), 'target': hex(target), 'link': True})
    for index, site in enumerate(mapping['roles']['fill']['call_sites']):
        address = va(site['call_va']) + 4
        row = next(g for g in site['guard']['instructions'] if va(g['va']) == address)
        expected = int(row['word'], 16)
        target = symbols['a2_fill' + str(index)]
        new = encode_branch(address, target, False)
        patched[address - base:address - base + 4] = new.to_bytes(4, 'little')
        patches.append({'role': 'fill' + str(index), 'site_va': hex(address), 'old_word': hex(expected), 'new_word': hex(new), 'target': hex(target), 'link': False})
    offset = cave_start - base
    if any(image[offset:offset + len(payload)]):
        raise BuildError('original code cave bytes are not zero')
    patched[offset:offset + len(payload)] = payload
    changed = [i for i, pair in enumerate(zip(image, patched)) if pair[0] != pair[1]]
    granularity = mapping['nor_units']['granularity_bytes']
    changed_units = sorted({((base + i) - va(mapping['nor_units']['nor_base_va'])) // granularity for i in changed})
    expected_units = sorted(set(mapping['nor_units']['aggregate_hook_units'] + [unit['index']]))
    if changed_units != expected_units:
        raise BuildError('changed NOR unit set mismatch: ' + str(changed_units))
    allowed = set(range(offset, offset + len(payload)))
    for patch in patches:
        site_offset = va(patch['site_va']) - base
        allowed.update(range(site_offset, site_offset + 4))
    if any(i not in allowed for i in changed):
        raise BuildError('candidate modifies bytes outside payload and mapped hook words')
    candidate_path = output / 'candidate.bi'
    candidate_path.write_bytes(patched)
    for patch in patches:
        address = va(patch['site_va'])
        if decode_branch(word_at(patched, address, base), address) != (va(patch['target']), patch['link']):
            raise BuildError('patched branch decode failed at ' + hex(address))
    manifest = {
        'candidate': label, 'installable': False, 'enable': enable, 'mode': mode,
        'firmware_sha256': sha256(image), 'candidate_sha256': sha256(patched),
        'payload_sha256': sha256(payload), 'payload_size_bytes': len(payload),
        'payload_va': hex(cave_start), 'changed_nor_units': changed_units, 'patches': patches,
        'proof_status': 'fail_closed_static_gaps', 'raw_descriptor_write_enabled': False,
        's58_writer_proven': False, 'm_plus_0x28c_values_proven': False, 'c15_mark_caller_proven': False,
        'selector_m_plus_0x2f4_eq_1': 'passthrough', 'sections': sections,
        'compile_flags': ['-ffixed-x18', '-ffreestanding', '-fno-builtin', '-fno-pic', '-fno-pie', '-fno-stack-protector']
    }
    (output / 'candidate-manifest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
    return manifest

def resolve_eg(explicit: Path | None, mapping: dict) -> Path:
    if explicit is not None:
        return explicit.resolve()
    env_fw = os.environ.get('Z502_EG_BI')
    if env_fw and Path(env_fw).is_file():
        return Path(env_fw).resolve()
    for p in (
        PROJECT / 'firmware/eg2295_0103d0.bi',
        PROJECT / 'eg2295_0103d0.bi',
        PROJECT / mapping['firmware']['relative_path_from_plugin_root'],
        PROJECT.parents[1] / 'firmware/Z50_2_0103/eg2295_0103d0.bi',
    ):
        if p.is_file():
            return p.resolve()
    raise BuildError('stock C1.03 EG firmware not found; pass --eg /path/to/eg2295_0103d0.bi')

def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--out', dest='session', type=Path, default=DEFAULT_OUT)
    parser.add_argument('--eg', type=Path, default=None)
    parser.add_argument('--map', dest='map_path', type=Path, default=DEFAULT_MAP)
    parser.add_argument('--evidence', type=Path, default=None)
    parser.add_argument('--wsl-distro', default='Ubuntu')
    args = parser.parse_args()
    session = args.session.resolve()
    session.mkdir(parents=True, exist_ok=True)
    map_path = args.map_path.resolve()
    if not map_path.is_file():
        raise BuildError('map must exist: ' + str(map_path))
    map_bytes = map_path.read_bytes()
    mapping = json.loads(map_bytes)
    if sha256(map_bytes) != EXPECTED_MAP_SHA256:
        raise BuildError('Phase A map SHA-256 mismatch')
    evidence_bytes = None
    if args.evidence is not None:
        evidence_path = args.evidence.resolve()
        if not evidence_path.is_file():
            raise BuildError('evidence file missing: ' + str(evidence_path))
        evidence_bytes = evidence_path.read_bytes()
        evidence = json.loads(evidence_bytes)
        if sha256(map_bytes) != evidence['phase_a_map']['sha256']:
            raise BuildError('Phase A map SHA-256 mismatch vs evidence')
    fw_path = resolve_eg(args.eg, mapping)
    image = fw_path.read_bytes()
    base = va(mapping['firmware']['base_va'])
    if len(image) != mapping['firmware']['size_bytes'] or sha256(image) != EXPECTED_FW_SHA256:
        raise BuildError('C1.03 firmware identity mismatch')
    if evidence_bytes is not None and json.loads(evidence_bytes)['firmware']['sha256'] != sha256(image):
        raise BuildError('P0 evidence firmware hash mismatch')
    verify_map_guards(image, base, mapping)
    cave_start, cave_end = map(va, mapping['nor_units']['code_cave']['range_va'])
    build_root = session / 'build'
    if build_root.exists():
        raise BuildError('refusing to overwrite build root: ' + str(build_root))
    build_root.mkdir()
    candidates = []
    for label, enable, mode in (('enable0', 0, 0), ('enable1-rawonly', 1, 1)):
        candidates.append(build_one(label, enable, mode, mapping, image, base, cave_start, cave_end, build_root / label, args.wsl_distro))
    guard_hash = sha256((PROJECT / 'tools/zc_sappatch_guard.py').read_bytes())
    manifest = {
        'schema': 'c103-a2-build-manifest-v1', 'installable': False,
        'firmware_sha256': sha256(image), 'map_sha256': sha256(map_bytes),
        'evidence_sha256': sha256(evidence_bytes) if evidence_bytes is not None else None, 'dryrun_guard_sha256': guard_hash,
        'code_cave_range': mapping['nor_units']['code_cave']['range_va'], 'candidates': candidates,
        'decision': 'All five hooks are fail-closed passthrough because C1.03 does not prove the S+0x58 writer, M+0x28c values, or the C15 mark caller.'
    }
    manifest_path = build_root / 'manifest.json'
    manifest_path.write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'manifest': str(manifest_path), 'candidates': [{'name': x['candidate'], 'sha256': x['candidate_sha256'], 'payload_bytes': x['payload_size_bytes']} for x in candidates]}, indent=2))
    return 0

if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (BuildError, OSError, KeyError, ValueError, json.JSONDecodeError) as exc:
        print('BUILD ERROR: ' + str(exc), file=sys.stderr)
        raise SystemExit(2)
