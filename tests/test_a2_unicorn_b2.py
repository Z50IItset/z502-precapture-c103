#!/usr/bin/env python3
# Copyright (C) 2026 Z50IItset
# SPDX-License-Identifier: AGPL-3.0-or-later
'''C1.03 A2 full-chain Unicorn simulation for enable1-rawonly (V1.1 combo)
and enable0 pure-passthrough regression.'''
from __future__ import annotations
import hashlib, json, mmap, os, struct, sys, unittest
from pathlib import Path
from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_WRITE, UC_PROT_ALL
import unicorn.arm64_const as arm64

PROJECT = Path(__file__).resolve().parents[1]
MAP_PATH = PROJECT / 'config/c103-a2-five-role-map.json'

def _resolve_fw() -> Path:
    env_fw = os.environ.get('Z502_EG_BI')
    if env_fw and Path(env_fw).is_file():
        return Path(env_fw).resolve()
    for p in (
        PROJECT / 'firmware/eg2295_0103d0.bi',
        PROJECT / 'eg2295_0103d0.bi',
        PROJECT.parents[1] / 'firmware/Z50_2_0103/eg2295_0103d0.bi',
    ):
        if p.is_file():
            return p.resolve()
    raise SystemExit('Stock C1.03 EG firmware not found; set Z502_EG_BI=/path/to/eg2295_0103d0.bi')

FW_PATH = _resolve_fw()
FW_SHA = '824b1cfbaca58e29351bf997eb385bc04eb84da8006074968dff5764dd7ef7a8'
MAP_SHA = 'f99ae6f5374582450463fddae7270832385ff9468b9fa5f4238edd2385d37147'
ENABLE0_SHA = '5365aee6a907615e737f9710987c866e0ae0b9bb7b474da4ef1cafdcb936e12b'
BASE_VA = 0x40160000
CAVE_VA = 0x401AC000
HSFC_VA = 0x0a03ce7a48
PAGE = 0x1000
VARIANTS = ('enable0', 'enable1-rawonly')
CANDIDATE_FILES = {
    'enable0': PROJECT / 'build/a2/build/enable0/candidate.bi',
    'enable1-rawonly': PROJECT / 'build/combo/candidate-combo.bi',
}
COMBO_CANDIDATE_SHA = 'd10fe90b05a7d17707d146b97c0057c3fba7a68309a9beeac0c8c0992bf041d8'
DATA_BASE = 0x60000000
DATA_SIZE = 0x10000
R = DATA_BASE + 0x1000
M = DATA_BASE + 0x2000
S = DATA_BASE + 0x4000
E = DATA_BASE + 0x8000
E470 = DATA_BASE + 0x8100
SP0 = DATA_BASE + 0xF000
MASK64 = (1 << 64) - 1
INITIAL_NZCV = 0xA0000000
MARK_VA = 0x40F516D0
FILL_VA = 0x40E7CA98
RING_FREE_THUNK = 0x4101F3E0
RING_FREE_IMPL = 0x410185C8
TIMER_VA = 0x40C7CBF8
FREE_470_VA = 0x4101AFD4
S_DESTRUCTOR_VA = 0x4101A324
S_ALLOC_FREE_VA = 0x40D309B4

REG_X = tuple(getattr(arm64, f'UC_ARM64_REG_X{i}') for i in range(31))
REG_SP = arm64.UC_ARM64_REG_SP
REG_PC = arm64.UC_ARM64_REG_PC
REG_NZCV = arm64.UC_ARM64_REG_NZCV

sys.dont_write_bytecode = True
sys.path.insert(0, str(PROJECT / 'tools'))
import build_a2
MAP_BYTES = MAP_PATH.read_bytes()
MAP = json.loads(MAP_BYTES.decode('utf-8'))

class FirmwareImage:
    def __init__(self, path: Path):
        self.path = path
        self.file = path.open('rb')
        self.mm = mmap.mmap(self.file.fileno(), 0, access=mmap.ACCESS_READ)
        self.sha256 = hashlib.sha256(self.mm).hexdigest()
    def read(self, address: int, size: int) -> bytes:
        offset = address - BASE_VA
        if offset < 0 or offset + size > len(self.mm):
            raise AssertionError(f'VA outside image: {address:#x}+{size:#x}')
        return self.mm[offset:offset + size]
    def word(self, address: int) -> int:
        return struct.unpack('<I', self.read(address, 4))[0]
    def close(self):
        self.mm.close(); self.file.close()

def code_addresses():
    values = {CAVE_VA, 0x401A0000, MARK_VA, FILL_VA, RING_FREE_THUNK, RING_FREE_IMPL, TIMER_VA, FREE_470_VA,
              0x40c7b9fc, 0x40c7ba60,
              S_DESTRUCTOR_VA, S_ALLOC_FREE_VA,
              0x40E74758, 0x40E74770, 0x40E6FCFC, 0x40E6FD1C, 0x40E6FE28, 0x40E6FE50}
    for role in MAP['roles'].values():
        for site in role.get('call_sites', []):
            call = int(site['call_va'], 0)
            values.add(call); values.add(call + 4); values.add(int(site['target_va'], 0))
            if site.get('hook_va_after_call'):
                hook = int(site['hook_va_after_call'], 0); values.add(hook); values.add(hook + 4)
    return values

def base_data_seed(m_kind=3, m_qual=3, member_raw=True):
    data = bytearray(DATA_SIZE)
    def p64(a, v): struct.pack_into('<Q', data, a - DATA_BASE, v & MASK64)
    def p32(a, v): struct.pack_into('<I', data, a - DATA_BASE, v & 0xffffffff)
    p64(R + 0x470, E470); p64(R + 0x4A0, S); p64(R + 0x540, E); p64(R + 0x590, M)
    p64(M + 0x264, M + 0x264)
    p32(M, m_kind); p32(M + 0x28c, m_qual); p32(M + 0x2f4, 0)
    p64(R + 0x14, 1); p32(R + 0x1c, 2 if member_raw else 1)
    return data

class Machine:
    def __init__(self, image, seed: bytes, effects: dict[int, dict]):
        self.image = image; self.effects = effects
        self.calls = []; self.writes = []
        self.uc = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
        pages = sorted({address & ~(PAGE - 1) for address in code_addresses()})
        for page in pages:
            self.uc.mem_map(page, PAGE, UC_PROT_ALL)
            self.uc.mem_write(page, image.read(page, PAGE))
        self.uc.mem_map(DATA_BASE, DATA_SIZE, UC_PROT_ALL)
        self.uc.mem_write(DATA_BASE, bytes(seed))
        self.uc.mem_map(HSFC_VA & ~(PAGE-1), PAGE, UC_PROT_ALL)
        self.uc.reg_write(REG_NZCV, INITIAL_NZCV)
        self.uc.hook_add(UC_HOOK_CODE, self._on_code)
        self.uc.hook_add(UC_HOOK_MEM_WRITE, self._on_write)
    def set_hsfc(self, value: int):
        self.uc.mem_write(HSFC_VA, struct.pack('<I', value))
    def _on_write(self, uc, access, address, size, value, user_data):
        self.writes.append((address, size, value & MASK64))
    def _on_code(self, uc, address, size, user_data):
        e = self.effects.get(address)
        if e is None: return
        self.calls.append((address, e.get('name', hex(address))))
        if 'set_x0' in e: uc.reg_write(REG_X[0], e['set_x0'] & MASK64)
        if 'store_u64_at_x0' in e: uc.mem_write(uc.reg_read(REG_X[0]), struct.pack('<Q', e['store_value'] & MASK64))
        if 'set_nzcv' in e: uc.reg_write(REG_NZCV, e['set_nzcv'])
        uc.reg_write(REG_PC, uc.reg_read(REG_X[30]))
    def run(self, start, stop, regs=None, count=20000):
        for i in range(31): self.uc.reg_write(REG_X[i], (0 if regs is None else regs.get(i,0)) & MASK64)
        self.uc.reg_write(REG_SP, SP0)
        self.uc.reg_write(REG_PC, start)
        self.uc.emu_start(start, stop, count=count)
        return self.snapshot()
    def snapshot(self):
        return {'registers': tuple(self.uc.reg_read(r) for r in REG_X),
                'sp': self.uc.reg_read(REG_SP), 'nzcv': self.uc.reg_read(REG_NZCV),
                'memory': bytes(self.uc.mem_read(DATA_BASE, DATA_SIZE)),
                'calls': tuple(self.calls), 'writes': tuple(self.writes)}



E_DESC = 0x1111222233334444
E_WH = (5568 << 16) | 3712
E_PAY = 0x5555666677778888
CBR_5568x3712 = ((30 * 5568 * 3712) // 80) & ~511

def _p64(data, a, v): struct.pack_into('<Q', data, a - DATA_BASE, v & MASK64)
def _p32(data, a, v): struct.pack_into('<I', data, a - DATA_BASE, v & 0xffffffff)

def seed_full(raw=True):
    data = bytearray(DATA_SIZE)
    _p64(data, R + 0x470, E470); _p64(data, R + 0x4A0, S); _p64(data, R + 0x540, E); _p64(data, R + 0x590, M)
    _p64(data, M + 0x264, M + 0x264)
    _p32(data, M, 3); _p32(data, M + 0x28c, 3); _p32(data, M + 0x2f4, 0)
    _p32(data, R + 0x14, 1); _p32(data, R + 0x1c, 2 if raw else 1)
    _p64(data, E + 0x30, E_DESC); _p32(data, E + 0x38, E_WH); _p64(data, E + 0x40, E_PAY)
    return data

class B2UnicornCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.orig = FirmwareImage(FW_PATH)
        cls.images = {n: FirmwareImage(CANDIDATE_FILES[n]) for n in VARIANTS}

    @classmethod
    def tearDownClass(cls):
        cls.orig.close()
        for im in cls.images.values(): im.close()

    def machine(self, variant, seed, effects):
        return Machine(self.images[variant], seed, effects)

    def u64(self, snap, addr):
        return struct.unpack_from('<Q', snap['memory'], addr - DATA_BASE)[0]

    def u32(self, snap, addr):
        return struct.unpack_from('<I', snap['memory'], addr - DATA_BASE)[0]

    def run_fill(self, seed, site=0, set_x0=1):
        """Enter at the fill callsite (real x30 from the BL), stop at the continuation."""
        info = MAP['roles']['fill']['call_sites'][site]
        call = int(info['call_va'], 0)
        cont = call + 8
        effects = {FILL_VA: {'name': 'fill_stock', 'set_x0': set_x0}}
        m = self.machine('enable1-rawonly', bytes(seed), effects); m.set_hsfc(6)
        regs = {0: 1, 1: R, 2: S, 3: 0, 4: 0, 19: 0, 20: R, 24: 0, 25: 0, 26: 0, 27: 0, 28: 0}
        snap = m.run(call, cont, regs)
        return m, snap

    # ---- integrity ----
    def test_enable0_byte_identical_to_phase_b1(self):
        self.assertEqual(self.images['enable0'].sha256, ENABLE0_SHA)

    def test_candidate_hashes_and_third_party_untouched(self):
        for n in VARIANTS:
            im = self.images[n]
            self.assertEqual(im.sha256, hashlib.sha256(CANDIDATE_FILES[n].read_bytes()).hexdigest())
        self.assertEqual(self.orig.sha256, FW_SHA)
        self.assertEqual(hashlib.sha256(MAP_BYTES).hexdigest(), MAP_SHA)
        self.assertEqual(self.images['enable1-rawonly'].sha256, COMBO_CANDIDATE_SHA)

    # ---- enable0: 100% passthrough (zero memory writes, zero register pollution) ----
    def test_enable0_passthrough_zero_writes(self):
        seed = bytes(seed_full())
        effects = {MARK_VA: {'name': 'mark', 'set_x0': 0xAA55}}
        m = self.machine('enable0', seed, effects); m.set_hsfc(6)
        before = bytes(seed)
        snap = m.run(0x40F510C4, 0x40F510C4 + 4, {0: SP0, 1: 0, 2: 0, 19: R, 23: R})
        self.assertEqual(snap['memory'], before)  # no memory rewrite
        self.assertEqual(self.u32(snap, M + 0x28c), 3)
        self.assertEqual(self.u32(snap, M + 0x29c), 0)
        # r6: enable0 never writes the post-fill 0xC7D5 inputs
        self.assertEqual(self.u32(snap, M + 0x2a4), 0)
        self.assertEqual(self.u64(snap, M + 0x278), 0)
        self.assertEqual(len(snap['calls']), 1)
        self.assertEqual(snap['writes'], ())  # zero writes recorded

    # ---- enable1: non-C15 => passthrough ----
    def test_enable1_non_c15_passthrough(self):
        for hsfc in (0, 4, 5):
            seed = bytes(seed_full())
            effects = {MARK_VA: {'name': 'mark', 'set_x0': 0xAA55}}
            m = self.machine('enable1-rawonly', seed, effects); m.set_hsfc(hsfc)
            snap = m.run(0x40F510C4, 0x40F510C4 + 4, {0: SP0, 1: 0, 2: 0, 19: R, 23: R})
            # stack scratch (THUNK frame) is allowed; logical data must be untouched.
            self.assertEqual(self.u32(snap, M + 0x28c), 3, hsfc)
            self.assertEqual(self.u32(snap, M + 0x29c), 0, hsfc)
            self.assertEqual(self.u32(snap, M + 0x2a4), 0, hsfc)
            self.assertEqual(self.u64(snap, M + 0x278), 0, hsfc)
            self.assertEqual(self.u64(snap, R + 0x540), E, hsfc)
            self.assertEqual(len(snap['calls']), 1, hsfc)

    # ---- enable1 C15: mark writes 1 then restores 3 ----
    def test_enable1_mark_c15_3_to_1_to_3(self):
        seed = bytes(seed_full())
        # set request at SP0: req+0x18 = M, req+0x20 = M+0x264.
        _p64(seed_arr := bytearray(seed), SP0 + 0x18, M)
        _p64(seed_arr, SP0 + 0x20, M + 0x264)
        seen = {}
        # hook at MARK_VA captures the qual while mark runs
        from_types = None
        m = self.machine('enable1-rawonly', bytes(seed_arr), {})
        m.set_hsfc(6)
        m.uc.mem_write(M + 0x28c, struct.pack('<I', 3))

        # use a code hook reading the qual at the moment MARK_VA executes
        def peek(uc, address, size, ud):
            if address == MARK_VA:
                seen['qual_at_mark'] = struct.unpack('<I', uc.mem_read(M + 0x28c, 4))[0]
                uc.reg_write(REG_X[0], 0x77)
                uc.reg_write(REG_PC, uc.reg_read(REG_X[30]))
        from unicorn import UC_HOOK_CODE
        m.uc.hook_add(UC_HOOK_CODE, peek, begin=MARK_VA, end=MARK_VA + 4)
        snap = m.run(0x40F510C4, 0x40F510C4 + 4, {0: SP0, 1: 0, 2: 0, 19: R, 23: R})
        self.assertEqual(seen.get('qual_at_mark'), 1)
        self.assertEqual(self.u32(snap, M + 0x28c), 3)

    # ---- enable1 C15 keep: stash E at [orig_sp], return 0 ----
    def test_enable1_keep_stashes_and_skips_free(self):
        seed = bytes(seed_full())
        m = self.machine('enable1-rawonly', seed, {RING_FREE_IMPL: {'name': 'rf'}}); m.set_hsfc(6)
        # call site 0x40E74760 + after -> also need 0x40E74758 semantics: run at callsite only.
        snap = m.run(0x40E74760, 0x40E74760 + 4, {0: E, 23: R, 19: R, 20: S, 21: R})
        self.assertEqual(self.u64(snap, SP0), E)  # stashed at orig_sp
        self.assertEqual(len(snap['calls']), 0)  # skipped RING_FREE
        self.assertEqual(snap['registers'][0], 0)

    # ---- enable1 C15 re-store: write back E then call timer ----
    def test_enable1_restore_puts_E_back_and_calls_timer(self):
        seed = bytearray(seed_full())
        # simulate keep: E stashed at SP0, R+0x540 == 0
        _p64(seed, SP0, E); _p64(seed, R + 0x540, 0)
        effects = {TIMER_VA: {'name': 'timer'}}
        m = self.machine('enable1-rawonly', bytes(seed), effects); m.set_hsfc(6)
        snap = m.run(0x40E7476C, 0x40E7476C + 4, {0: SP0, 23: R, 19: R, 20: S, 21: R})
        self.assertEqual(self.u64(snap, R + 0x540), E)  # put back
        self.assertEqual(len(snap['calls']), 1)
        self.assertEqual(snap['calls'][0][0], TIMER_VA)

    # ---- enable1 C15 fill: S+0x58 + previews ----
    def test_enable1_fill_populates_s58_and_previews(self):
        seed = bytearray(seed_full())
        # streaming preview source records
        def set_src(s_off, length, cap, wh):
            _p32(seed, S + s_off - 8, cap)
            _p32(seed, S + s_off, 1)  # JPEG type
            _p32(seed, S + s_off + 4, wh)
            _p32(seed, S + s_off + 0x10, length)
            _p64(seed, S + s_off + 8, 0x1234567800000000 + s_off)
        set_src(0x38, 0x5000, 0x5000, (5568 << 16) | 3712)
        set_src(0xa0, 0x1000, 0x1000, (2784 << 16) | 1856)
        set_src(0xc0, 0x400, 0x400, (1392 << 16) | 928)
        _, snap = self.run_fill(seed, site=0, set_x0=1)
        self.assertEqual(self.u64(snap, S + 0x58), E_DESC)
        self.assertEqual(self.u32(snap, S + 0x58 + 0x18), CBR_5568x3712)
        self.assertEqual(CBR_5568x3712, 0x764400)
        # preview descriptors filled from S+0x38/0xa0/0xc0 sources
        self.assertEqual(self.u32(snap, S + 0x100), 1)  # JPEG type copied
        self.assertEqual(self.u32(snap, S + 0x100 + 4), (5568 << 16) | 3712)
        self.assertEqual(self.u32(snap, S + 0x100 + 0x10), 0x5000)
        self.assertEqual(self.u64(snap, S + 0x100 + 8), 0x1234567800000038)
        self.assertEqual(self.u32(snap, S + 0x120), 1)
        self.assertEqual(self.u32(snap, S + 0x140), 1)
        # r5: fill is clean again: the M+0x28c/0x29c switch is done by a2_meta at 0x406eba88
        self.assertEqual(self.u32(snap, M + 0x28c), 3)
        self.assertEqual(self.u32(snap, M + 0x29c), 0)

    # ---- full chain: mark -> keep -> re-store -> fill -> release ----
    def test_enable1_full_chain_c15(self):
        seed = bytearray(seed_full())
        _p64(seed, SP0 + 0x18, M); _p64(seed, SP0 + 0x20, M + 0x264)
        def set_src(s_off, length, cap, wh):
            _p32(seed, S + s_off - 8, cap); _p32(seed, S + s_off, 1)
            _p32(seed, S + s_off + 4, wh); _p32(seed, S + s_off + 0x10, length)
            _p64(seed, S + s_off + 8, 0x1234567800000000 + s_off)
        set_src(0x38, 0x5000, 0x5000, (5568 << 16) | 3712)
        set_src(0xa0, 0x1000, 0x1000, (2784 << 16) | 1856)
        set_src(0xc0, 0x400, 0x400, (1392 << 16) | 928)

        effects = {MARK_VA: {'name': 'mark'}, RING_FREE_IMPL: {'name': 'ring_free'},
                   TIMER_VA: {'name': 'timer'}, FILL_VA: {'name': 'fill_stock', 'set_x0': 1}}
        m = self.machine('enable1-rawonly', bytes(seed), effects); m.set_hsfc(6)

        # 1) mark at a C15 callsite: writes qual 1 during call, restores 3
        m.uc.mem_write(M + 0x28c, struct.pack('<I', 3))
        s1 = m.run(0x40F510C4, 0x40F510C4 + 4, {0: SP0, 1: 0, 2: 0, 19: R, 23: R})
        self.assertEqual(self.u32(s1, M + 0x28c), 3)
        self.assertEqual(s1['calls'][0][0], MARK_VA)

        # 2) keep: stash E at [orig_sp] (=SP0), skip RING_FREE
        s2 = m.run(0x40E74760, 0x40E74760 + 4, {0: E, 23: R, 19: R, 20: S, 21: R})
        self.assertEqual(self.u64(s2, SP0), E)
        self.assertEqual(s2['registers'][0], 0)

        # 3) re-store: put E back into R+0x540 and call timer
        m.uc.mem_write(R + 0x540, struct.pack('<Q', 0))
        s3 = m.run(0x40E7476C, 0x40E7476C + 4, {0: SP0, 23: R, 19: R, 20: S, 21: R})
        self.assertEqual(self.u64(s3, R + 0x540), E)
        self.assertIn(TIMER_VA, [c[0] for c in s3['calls']])

        # 4) fill: after stock writer returns 1 (writer mode)
        #    x20=R, x24=0,x27=0,x26=0 => entry = 0; is_marked yes; sel != 1; S+58 empty.
        s4 = m.run(0x40E7CA3C, 0x40E7CA44, {0: 1, 1: R, 2: S, 3: 0, 4: 0, 19: 0, 20: R, 24: 0, 25: 0, 26: 0, 27: 0, 28: 0})
        self.assertEqual(self.u64(s4, S + 0x58), E_DESC)
        self.assertEqual(self.u32(s4, S + 0x58 + 0x18), CBR_5568x3712)
        self.assertEqual(self.u32(s4, S + 0x100), 1)

        # 5) release: stock RING_FREE called exactly once (free E)
        s5 = m.run(0x40E6FD14, 0x40E6FD14 + 4, {0: E, 19: R, 20: S, 23: R})
        self.assertEqual([c[0] for c in s5['calls']].count(RING_FREE_IMPL), 1)

    # ---- full chain: mark -> keep -> re-store -> fill -> release ----
    def test_enable1_full_chain_c30(self):
        seed = bytearray(seed_full())
        _p64(seed, SP0 + 0x18, M); _p64(seed, SP0 + 0x20, M + 0x264)
        def set_src(s_off, length, cap, wh):
            _p32(seed, S + s_off - 8, cap); _p32(seed, S + s_off, 1)
            _p32(seed, S + s_off + 4, wh); _p32(seed, S + s_off + 0x10, length)
            _p64(seed, S + s_off + 8, 0x1234567800000000 + s_off)
        set_src(0x38, 0x5000, 0x5000, (5568 << 16) | 3712)
        set_src(0xa0, 0x1000, 0x1000, (2784 << 16) | 1856)
        set_src(0xc0, 0x400, 0x400, (1392 << 16) | 928)

        effects = {MARK_VA: {'name': 'mark'}, RING_FREE_IMPL: {'name': 'ring_free'},
                   TIMER_VA: {'name': 'timer'}, FILL_VA: {'name': 'fill_stock', 'set_x0': 1}}
        m = self.machine('enable1-rawonly', bytes(seed), effects); m.set_hsfc(3)

        # 1) mark at a C15 callsite: writes qual 1 during call, restores 3
        m.uc.mem_write(M + 0x28c, struct.pack('<I', 3))
        s1 = m.run(0x40F510C4, 0x40F510C4 + 4, {0: SP0, 1: 0, 2: 0, 19: R, 23: R})
        self.assertEqual(self.u32(s1, M + 0x28c), 3)
        self.assertEqual(s1['calls'][0][0], MARK_VA)

        # 2) keep: stash E at [orig_sp] (=SP0), skip RING_FREE
        s2 = m.run(0x40E74760, 0x40E74760 + 4, {0: E, 23: R, 19: R, 20: S, 21: R})
        self.assertEqual(self.u64(s2, SP0), E)
        self.assertEqual(s2['registers'][0], 0)

        # 3) re-store: put E back into R+0x540 and call timer
        m.uc.mem_write(R + 0x540, struct.pack('<Q', 0))
        s3 = m.run(0x40E7476C, 0x40E7476C + 4, {0: SP0, 23: R, 19: R, 20: S, 21: R})
        self.assertEqual(self.u64(s3, R + 0x540), E)
        self.assertIn(TIMER_VA, [c[0] for c in s3['calls']])

        # 4) fill: after stock writer returns 1 (writer mode)
        #    x20=R, x24=0,x27=0,x26=0 => entry = 0; is_marked yes; sel != 1; S+58 empty.
        s4 = m.run(0x40E7CA3C, 0x40E7CA44, {0: 1, 1: R, 2: S, 3: 0, 4: 0, 19: 0, 20: R, 24: 0, 25: 0, 26: 0, 27: 0, 28: 0})
        self.assertEqual(self.u64(s4, S + 0x58), E_DESC)
        self.assertEqual(self.u32(s4, S + 0x58 + 0x18), CBR_5568x3712)
        self.assertEqual(self.u32(s4, S + 0x100), 1)
        self.assertEqual(self.u32(s4, S + 0x120), 1)
        self.assertEqual(self.u32(s4, S + 0x140), 1)
        self.assertEqual(self.u32(s4, M + 0x2a4), 2)
        self.assertEqual(self.u64(s4, M + 0x278), 0x0E8815D000080010)

        # 5) release: stock RING_FREE called exactly once (free E)
        s5 = m.run(0x40E6FD14, 0x40E6FD14 + 4, {0: E, 19: R, 20: S, 23: R})
        self.assertEqual([c[0] for c in s5['calls']].count(RING_FREE_IMPL), 1)

    # ---- negative: R+0x540 already non-null -> re-store must NOT overwrite ----
    def test_enable1_restore_does_not_overwrite_nonnull_slot(self):
        seed = bytearray(seed_full())
        _p64(seed, SP0, E); _p64(seed, R + 0x540, 0x7777)
        m = self.machine('enable1-rawonly', bytes(seed), {TIMER_VA: {'name': 'timer'}}); m.set_hsfc(6)
        s = m.run(0x40E7476C, 0x40E7476C + 4, {0: SP0, 23: R, 19: R, 20: S, 21: R})
        self.assertEqual(self.u64(s, R + 0x540), 0x7777)  # no overwrite, no double-free

    # ---- negative: S+0x58 already filled -> idempotent no-op ----
    def test_enable1_fill_s58_already_filled_is_noop(self):
        seed = bytearray(seed_full())
        _p64(seed, S + 0x58, 0xDEADBEEF)
        before = bytes(seed)
        _, s = self.run_fill(before, site=0, set_x0=1)
        self.assertEqual(self.u64(s, S + 0x58), 0xDEADBEEF)  # unchanged

    # ---- negative: M+0x2f4 == 1 -> passthrough (no fill) ----
    def test_enable1_fill_selector_eq1_passthrough(self):
        seed = bytearray(seed_full()); _p32(seed, M + 0x2f4, 1)
        _, s = self.run_fill(seed, site=0, set_x0=1)
        self.assertEqual(self.u64(s, S + 0x58), 0)  # no fill

    # ---- negative: invalid preview stream (len 0 / over capacity) rejected ----
    def test_enable1_fill_rejects_invalid_preview_stream(self):
        for bad in ('len0', 'overcap'):
            seed = bytearray(seed_full())
            cap = 0x1000
            ln = 0 if bad == 'len0' else cap + 1
            _p32(seed, S + 0x38 - 8, cap); _p32(seed, S + 0x38, 1)
            _p32(seed, S + 0x38 + 4, (5568 << 16) | 3712); _p32(seed, S + 0x38 + 0x10, ln)
            _p64(seed, S + 0x38 + 8, 0x1234567800000038)
            _, s = self.run_fill(seed, site=0, set_x0=1)
            self.assertEqual(self.u32(s, S + 0x100), 0, bad)

    # ---- half-press cancel teardown: release frees E exactly once, no leak ----
    def test_enable1_cancel_teardown_release_once_no_leak(self):
        seed = bytearray(seed_full())
        m = self.machine('enable1-rawonly', bytes(seed), {RING_FREE_IMPL: {'name': 'ring_free'}})
        m.set_hsfc(6)
        s = m.run(0x40E6FD14, 0x40E6FD14 + 4, {0: E, 19: R, 20: S, 23: R})
        self.assertEqual([c[0] for c in s['calls']].count(RING_FREE_IMPL), 1)

    # ---- real-x30 fill-path regression (fix for the Phase C-2 hang) ----
    def test_enable1_fill_real_x30_reaches_continuation_once(self):
        for site in (0, 1):
            info = MAP['roles']['fill']['call_sites'][site]
            call = int(info['call_va'], 0); cont = call + 8
            wrapper = 0x401AC1D0 if site == 0 else 0x401AC264
            wreg = 21 if site == 0 else 22
            effects = {FILL_VA: {'name': 'fill_stock', 'set_x0': 1}}
            m = self.machine('enable1-rawonly', bytes(seed_full()), effects); m.set_hsfc(6)
            hits = [0]
            def cb(uc, address, size, u, _w=wrapper, _h=hits):
                if address == _w: _h[0] += 1
            m.uc.hook_add(UC_HOOK_CODE, cb)
            regs = {0:1,1:R,2:S,3:0,4:0,19:0,20:R,24:0,25:0,26:0,27:0,28:0}
            snap = m.run(call, cont, regs)
            self.assertEqual(hits[0], 1, f'fill{site} wrapper entered exactly once')
            self.assertEqual(snap['registers'][wreg], 1, f'fill{site} replayed mov w{wreg},w0')
            self.assertEqual(snap['sp'], SP0, f'fill{site} SP restored')

    def test_enable1_fill_real_x30_stock_equivalent_gate_closed(self):
        for site in (0, 1):
            info = MAP['roles']['fill']['call_sites'][site]
            call = int(info['call_va'], 0); cont = call + 8
            effects = {FILL_VA: {'name': 'fill_stock', 'set_x0': 0}}  # writer mode 0 -> no fill
            mc = self.machine('enable1-rawonly', bytes(seed_full()), effects); mc.set_hsfc(6)
            mo = Machine(self.orig, bytes(seed_full()), effects); mo.set_hsfc(6)
            regs = {0:1,1:R,2:S,3:0,4:0,19:0,20:R,24:0,25:0,26:0,27:0,28:0}
            sc = mc.run(call, cont, regs); so = mo.run(call, cont, regs)
            self.assertEqual(sc['registers'], so['registers'], f'fill{site} x0..x30 equivalent to stock')
            self.assertEqual(sc['nzcv'], so['nzcv'], f'fill{site} NZCV equivalent')
            self.assertEqual(sc['sp'], so['sp'], f'fill{site} SP equivalent')
            self.assertEqual(sc['calls'], so['calls'], f'fill{site} call trace equivalent')
            # memory differences only from the thunk scratch area, nothing outside it
            for i, (a, b) in enumerate(zip(sc['memory'], so['memory'])):
                if a != b:
                    self.assertGreaterEqual(i, SP0 - 0x180 - DATA_BASE, f'fill{site} diff outside stack')
                    self.assertLess(i, SP0 - DATA_BASE, f'fill{site} diff outside stack')

    # ---- pv_one preview-slot positive / negative (r3 type == 1) ----
    def _pv_seed(self, typ=1, length=0x5000, cap=0x5000):
        seed = bytearray(seed_full())
        for s_off in (0x38, 0xa0, 0xc0):
            _p32(seed, S + s_off - 8, cap)
            _p32(seed, S + s_off, typ)
            _p32(seed, S + s_off + 4, (5568 << 16) | 3712)
            _p32(seed, S + s_off + 0x10, length)
            _p64(seed, S + s_off + 8, 0x1234567800000000 + s_off)
        return seed

    def test_pv_one_preview_slots_positive_type1(self):
        seed = self._pv_seed(typ=1, length=0x5000, cap=0x5000)
        _, snap = self.run_fill(seed)
        for off, s_off in ((0x100, 0x38), (0x120, 0xa0), (0x140, 0xc0)):
            self.assertEqual(self.u32(snap, S + off), 1, f'slot {off:#x} type==1')
            self.assertEqual(self.u32(snap, S + off + 4), (5568 << 16) | 3712)
            self.assertEqual(self.u64(snap, S + off + 8), 0x1234567800000000 + s_off)
            self.assertEqual(self.u32(snap, S + off + 0x10), 0x5000)
            self.assertEqual(self.u32(snap, S + off - 8), 0x5000)
        self.assertEqual(self.u64(snap, S + 0x58), E_DESC)
        self.assertEqual(self.u32(snap, S + 0x58 + 0x18), CBR_5568x3712)

    def test_pv_one_preview_slots_reject_invalid(self):
        cases = [('type0', dict(typ=0)), ('type_old', dict(typ=0x01000000)),
                 ('len0', dict(length=0)), ('overcap', dict(length=0x5001))]
        for name, kw in cases:
            seed = self._pv_seed(**kw)
            _, snap = self.run_fill(seed)
            for off in (0x100, 0x120, 0x140):
                self.assertEqual(self.u32(snap, S + off), 0, f'{name} slot {off:#x} untouched')
                self.assertEqual(self.u64(snap, S + off + 8), 0, f'{name} slot {off:#x} addr untouched')

    # ---- r5: fill is clean (no M writes; the switch lives in a2_meta) ----
    def test_enable1_fill_no_longer_touches_m28c_m29c(self):
        seed = self._pv_seed(typ=1, length=0x5000, cap=0x5000)
        _, snap = self.run_fill(seed)
        self.assertEqual(self.u32(snap, M + 0x28c), 3)
        self.assertEqual(self.u32(snap, M + 0x29c), 0)

    def test_enable1_fill_non_c15_leaves_m28c_m29c(self):
        seed = bytearray(seed_full()); _p32(seed, M + 0x29c, 2)
        info = MAP['roles']['fill']['call_sites'][0]
        call = int(info['call_va'], 0); cont = call + 8
        effects = {FILL_VA: {'name': 'fill_stock', 'set_x0': 1}}
        m = self.machine('enable1-rawonly', bytes(seed), effects); m.set_hsfc(0)  # denied mode
        regs = {0:1,1:R,2:S,3:0,4:0,19:0,20:R,24:0,25:0,26:0,27:0,28:0}
        snap = m.run(call, cont, regs)
        self.assertEqual(self.u32(snap, M + 0x28c), 3)
        self.assertEqual(self.u32(snap, M + 0x29c), 2)
        self.assertEqual(self.u64(snap, S + 0x58), 0)

    def test_enable1_fill_gate_writer_zero_leaves_m28c_m29c(self):
        seed = bytearray(seed_full()); _p32(seed, M + 0x29c, 2)
        _, snap = self.run_fill(seed, site=0, set_x0=0)  # stock writer returns 0 -> gate closed
        self.assertEqual(self.u32(snap, M + 0x28c), 3)
        self.assertEqual(self.u32(snap, M + 0x29c), 2)
        self.assertEqual(self.u64(snap, S + 0x58), 0)

    # ---- r6: fill writes M+0x2a4=2 and M+0x278=0x0e8815d000080010 only when zero ----
    def test_enable1_fill_r6_m2a4_m278_set(self):
        seed = bytearray(seed_full())
        _, snap = self.run_fill(seed)
        self.assertEqual(self.u32(snap, M + 0x2a4), 2)
        self.assertEqual(self.u64(snap, M + 0x278), 0x0E8815D000080010)

    def test_enable1_fill_r6_does_not_overwrite_nonzero(self):
        seed = bytearray(seed_full()); _p32(seed, M + 0x2a4, 7); _p64(seed, M + 0x278, 0x1234567890ABCDEF)
        _, snap = self.run_fill(seed)
        self.assertEqual(self.u32(snap, M + 0x2a4), 7)
        self.assertEqual(self.u64(snap, M + 0x278), 0x1234567890ABCDEF)

    def test_enable1_fill_r6_non_c15_no_write(self):
        seed = bytearray(seed_full())
        info = MAP['roles']['fill']['call_sites'][0]; call = int(info['call_va'],0); cont = call + 8
        effects = {FILL_VA: {'name':'fill_stock','set_x0':1}}
        for hsfc in (0, 4, 5):
            m = self.machine('enable1-rawonly', bytes(seed), effects); m.set_hsfc(hsfc)
            snap = m.run(call, cont, {0:1,1:R,2:S,3:0,4:0,19:0,20:R,24:0,25:0,26:0,27:0,28:0})
            self.assertEqual(self.u32(snap, M + 0x2a4), 0, hsfc)
            self.assertEqual(self.u64(snap, M + 0x278), 0, hsfc)

    def test_enable1_fill_r6_s58_already_filled_no_write(self):
        seed = bytearray(seed_full()); _p64(seed, S + 0x58, 0xDEADBEEF)
        _, snap = self.run_fill(seed)
        self.assertEqual(self.u32(snap, M + 0x2a4), 0)
        self.assertEqual(self.u64(snap, M + 0x278), 0)

    # ---- r6: real C1.03 helpers 0x40c7b9fc / 0x40c7ba60 parse M+0x278 as (16,8)/(5568,3712) ----
    def test_c7d5_crop_helpers_parse_M278(self):
        seed = bytearray(seed_full()); _p64(seed, M + 0x278, 0x0E8815D000080010)
        m = self.machine('enable1-rawonly', bytes(seed), {})
        s1 = m.run(0x40c7b9fc, 0x40c7ba0c, {0: M + 0x278, 1: SP0})
        x0, y0 = struct.unpack_from('<HH', s1['memory'], SP0 - DATA_BASE)
        self.assertEqual((x0, y0), (16, 8))
        m2 = self.machine('enable1-rawonly', bytes(seed), {})
        s2 = m2.run(0x40c7ba60, 0x40c7ba80, {0: M + 0x278, 1: SP0})
        w, h = struct.unpack_from('<HH', s2['memory'], SP0 - DATA_BASE)
        self.assertEqual((w, h), (5568, 3712))

if __name__ == '__main__':
    unittest.main(verbosity=2)