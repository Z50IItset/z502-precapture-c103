#!/usr/bin/env python3
# Copyright (C) 2026 Z50IItset
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Read-only verifier for the C1.03 A2 static role map."""
import argparse
import hashlib
import json
import os
import struct
from pathlib import Path

BASE_VA = 0x40160000
NOR_BASE_VA = 0x40000000

def hx(value):
    return int(value, 16) if isinstance(value, str) else int(value)

def sha256_file(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()

def word_at(raw, va):
    offset = hx(va) - BASE_VA
    if offset < 0 or offset + 4 > len(raw):
        raise AssertionError(f'VA outside EG image: {va}')
    return struct.unpack_from('<I', raw, offset)[0]

def branch_target(pc, word, link):
    opcode = 0x94000000 if link else 0x14000000
    if (word & 0xFC000000) != opcode:
        raise AssertionError(f'wrong branch opcode at {pc:#x}: {word:#010x}')
    immediate = word & 0x03FFFFFF
    if immediate & 0x02000000:
        immediate -= 0x04000000
    return pc + (immediate << 2)

def unsigned_imm12_disp(word):
    if (word & 0x3B000000) != 0x39000000 or (word & 0x04000000):
        raise AssertionError(f'not an unsigned immediate load/store: {word:#010x}')
    size = (word >> 30) & 3
    immediate = (word >> 10) & 0xFFF
    return immediate << size

def ldp64_signed_imm7_disp(word):
    immediate = (word >> 15) & 0x7F
    if immediate & 0x40:
        immediate -= 0x80
    return immediate * 8

def walk_guards(node):
    if isinstance(node, dict):
        if node.get('kind') == 'instruction_guard':
            yield node
        for value in node.values():
            yield from walk_guards(value)
    elif isinstance(node, list):
        for value in node:
            yield from walk_guards(value)

def verify_guard(guard, raw):
    instructions = guard.get('instructions', [])
    if len(instructions) != 11:
        raise AssertionError(f"guard at {guard.get('focus_va')} must contain 11 words")
    if hx(instructions[5]['va']) != hx(guard['focus_va']):
        raise AssertionError(f"guard focus mismatch at {guard.get('focus_va')}")
    for item in instructions:
        actual = word_at(raw, item['va'])
        expected = hx(item['word'])
        if actual != expected:
            raise AssertionError(f"instruction mismatch at {item['va']}: {actual:#010x} != {expected:#010x}")

def scan_bl_targets(raw, wanted):
    found = {target: [] for target in wanted}
    for offset in range(0, (len(raw) // 4) * 4, 4):
        word = struct.unpack_from('<I', raw, offset)[0]
        if (word & 0xFC000000) != 0x94000000:
            continue
        pc = BASE_VA + offset
        immediate = word & 0x03FFFFFF
        if immediate & 0x02000000:
            immediate -= 0x04000000
        target = pc + (immediate << 2)
        if target in found:
            found[target].append(pc)
    return {target: sorted(calls) for target, calls in found.items()}

def resolve_firmware(repo_root: Path, explicit: Path | None) -> Path:
    if explicit is not None:
        return explicit.resolve()
    env_fw = os.environ.get('Z502_EG_BI')
    if env_fw and Path(env_fw).is_file():
        return Path(env_fw).resolve()
    candidates = [
        repo_root / 'firmware/eg2295_0103d0.bi',
        repo_root / 'eg2295_0103d0.bi',
        repo_root.parents[1] / 'firmware/Z50_2_0103/eg2295_0103d0.bi',
    ]
    for p in candidates:
        if p.is_file():
            return p.resolve()
    raise SystemExit('Stock C1.03 EG firmware not found; pass --eg /path/to/eg2295_0103d0.bi')

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--eg', type=Path, default=None, help='Path to user-supplied eg2295_0103d0.bi')
    parser.add_argument('--map', dest='map_path', type=Path, default=None, help='Path to c103-a2-five-role-map.json')
    parser.add_argument('--manifest', type=Path, default=None, help='Optional session manifest.json to verify')
    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parent.parent
    map_path = (args.map_path or (repo_root / 'config/c103-a2-five-role-map.json')).resolve()
    mapping = json.loads(map_path.read_text(encoding='utf-8'))
    firmware_path = resolve_firmware(repo_root, args.eg)
    raw = firmware_path.read_bytes()
    firmware_hash = hashlib.sha256(raw).hexdigest()
    if len(raw) != mapping['firmware']['size_bytes']:
        raise AssertionError('firmware size mismatch')
    if firmware_hash != mapping['firmware']['sha256'].lower():
        raise AssertionError('firmware SHA-256 mismatch')
    manifest = None
    if args.manifest is not None:
        manifest = json.loads(args.manifest.read_text(encoding='utf-8'))
        if manifest['firmware']['size_bytes'] != len(raw) or manifest['firmware']['sha256'].lower() != firmware_hash:
            raise AssertionError('manifest firmware baseline mismatch')
        session_dir = args.manifest.resolve().parent
        for artifact in manifest['artifacts']:
            relative = Path(artifact['path'])
            if relative.is_absolute() or '..' in relative.parts:
                raise AssertionError(f"artifact path escapes session: {artifact['path']}")
            artifact_path = session_dir / relative
            if sha256_file(artifact_path) != artifact['sha256'].lower():
                raise AssertionError(f"artifact SHA-256 mismatch: {artifact['path']}")
    for guard in walk_guards(mapping):
        verify_guard(guard, raw)
    for role in mapping['roles'].values():
        for site in role.get('call_sites', []):
            pc = hx(site['call_va'])
            word = word_at(raw, pc)
            if word != hx(site['instruction_word']):
                raise AssertionError(f"call word mismatch at {site['call_va']}")
            actual_target = branch_target(pc, word, link=True)
            if actual_target != hx(site['target_va']):
                raise AssertionError(f"BL target mismatch at {site['call_va']}")
    wanted = {hx(check['target_va']) for check in mapping['direct_xref_checks']}
    actual_sets = scan_bl_targets(raw, wanted)
    for check in mapping['direct_xref_checks']:
        target = hx(check['target_va'])
        expected = sorted(hx(call) for call in check['call_vas'])
        if actual_sets[target] != expected:
            raise AssertionError(f"direct caller set mismatch for {check['target_va']}: {actual_sets[target]}")
    for branch in mapping['tail_branches']:
        pc = hx(branch['va'])
        word = word_at(raw, pc)
        if word != hx(branch['word']) or branch_target(pc, word, link=False) != hx(branch['target_va']):
            raise AssertionError(f"tail branch mismatch at {branch['va']}")
    for item in mapping['instruction_evidence']:
        if word_at(raw, item['va']) != hx(item['word']):
            raise AssertionError(f"evidence word mismatch at {item['va']}")
    decoder_map = {'unsigned_imm12_load_store': unsigned_imm12_disp, 'ldp64_signed_imm7': ldp64_signed_imm7_disp}
    for assertion in mapping['negative_assertions']:
        word = word_at(raw, assertion['va'])
        actual = decoder_map[assertion['decoder']](word)
        expected = assertion['expected_displacement']
        rejected = assertion['rejected_wrong_displacement']
        if actual != expected or actual == rejected:
            raise AssertionError(f"negative offset assertion failed: {assertion['id']} actual={actual:#x}")
    formula = mapping['field_verification']['cbr_length_formula']
    candidate = formula['unreferenced_candidate_pair']
    width, height = candidate['width'], candidate['height']
    value = ((30 * width * height) // 80) & 0x3FFFE00
    if value != hx(formula['conditional_arithmetic']['formula_bytes']):
        raise AssertionError('conditional CBR arithmetic mismatch')
    if (width, height) != struct.unpack_from('<HH', raw, hx(candidate['va']) - BASE_VA):
        raise AssertionError('candidate geometry bytes mismatch')
    for assignment in mapping['nor_units']['assignments']:
        actual_units = sorted({(hx(va) - NOR_BASE_VA) // mapping['nor_units']['granularity_bytes'] for va in assignment['vas']})
        if actual_units != assignment['unit_indices']:
            raise AssertionError(f"NOR unit list mismatch for {assignment['role']}")
    cave = mapping['nor_units']['code_cave']
    start, end = map(hx, cave['range_va'])
    unit_size = mapping['nor_units']['granularity_bytes']
    actual_cave_units = list(range((start - NOR_BASE_VA) // unit_size, (end - 1 - NOR_BASE_VA) // unit_size + 1))
    if actual_cave_units != cave['unit_indices']:
        raise AssertionError('code-cave NOR unit list mismatch')
    print(json.dumps({'status': 'PASS', 'firmware_bytes': len(raw), 'firmware_sha256': firmware_hash, 'mark_callers': len(mapping['roles']['mark']['call_sites']), 'fill_callers': len(mapping['roles']['fill']['call_sites']), 'negative_offset_assertions': len(mapping['negative_assertions']), 'nor_hook_units': mapping['nor_units']['aggregate_hook_units'], 'code_cave_units': cave['unit_indices'], 'artifacts_hashed': len(manifest['artifacts']) if manifest else 0}, ensure_ascii=False, indent=2))

if __name__ == '__main__':
    main()
