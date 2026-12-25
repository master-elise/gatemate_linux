#!/usr/bin/env python3
"""
test_simd_adder.py - Standalone migen simulation test for the SIMD Adder.

This testbench instantiates the SIMDAdder module directly (without a full
SoC) and drives it with Wishbone bus transactions.

Tests:
1. Input array write/readback (A and B).
2. START/DONE handshake.
3. Output array computation (A[i] + B[i] for all i).

Usage:
    python3 test_simd_adder.py
"""

import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, '/home/jmfriedt/litex/litex')

from migen import *
from migen.sim import Simulator
from litex.gen import *
from litex.soc.interconnect import wishbone

from simd_adder import SIMDAdder

N = 4  # Use 4 elements for quick testing
SETTLE = 10

# Word addresses (Wishbone word addressing — addr is word index, not byte).
# HDL decode: adr[7:6] = section select, adr[5:0] = element index.
#   Section 00 (A)   : word 0x000..0x03F
#   Section 01 (B)   : word 0x040..0x07F
#   Section 10 (OUT) : word 0x080..0x0BF
#   Section 11 (CTRL): word 0x0C0 (CTRL), 0x0C1 (STAT), 0x0C2-0x0C4 (DEBUG)
A_BASE   = 0x000
B_BASE   = 0x040
OUT_BASE = 0x080
CTRL_REG = 0x0C0
STAT_REG = 0x0C1
DEBUG_A  = 0x0C2
DEBUG_B  = 0x0C3
DEBUG_S  = 0x0C4

START = 1
DONE  = 2
ERROR = 4


def wb_write(top, addr, data):
    """Write to the SIMD adder via the Wishbone bus."""
    yield top.bus.stb.eq(1)
    yield top.bus.cyc.eq(1)
    yield top.bus.we.eq(1)
    yield top.bus.adr.eq(addr)
    yield top.bus.dat_w.eq(data)
    # Wait for ACK (1-cycle delay).
    for _ in range(SETTLE):
        yield
    yield top.bus.stb.eq(0)
    yield top.bus.cyc.eq(0)
    yield top.bus.we.eq(0)
    for _ in range(SETTLE):
        yield


def wb_read(top, addr):
    """Read from the SIMD adder via the Wishbone bus."""
    yield top.bus.stb.eq(1)
    yield top.bus.cyc.eq(1)
    yield top.bus.we.eq(0)
    yield top.bus.adr.eq(addr)
    # Wait for ACK + data.
    for _ in range(SETTLE):
        yield
    data = yield top.bus.dat_r
    yield top.bus.stb.eq(0)
    yield top.bus.cyc.eq(0)
    for _ in range(SETTLE):
        yield
    return data


class SoCSIMD(LiteXModule):
    """Minimal SoC wrapper for the SIMD adder."""
    def __init__(self):
        self.simd = SIMDAdder(n_elements=N)
        self.bus  = wishbone.Interface(data_width=32, addressing="word")
        self.comb += self.bus.connect(self.simd.bus)


def test_gen(top):
    # Initialize bus.
    yield top.bus.stb.eq(0)
    yield top.bus.cyc.eq(0)
    yield top.bus.we.eq(0)
    yield top.bus.ack.eq(0)
    yield top.bus.dat_r.eq(0)
    for _ in range(SETTLE):
        yield

    # Test data.
    test_a = [1000 + i for i in range(N)]
    test_b = [2000 + i for i in range(N)]

    # Step 1: Write input arrays.
    print(f"Writing input array A ({N} elements: 1000..{999 + N})...")
    for i in range(N):
        yield from wb_write(top, A_BASE + i, test_a[i])
    print(f"  A = {test_a}")

    print(f"Writing input array B ({N} elements: 2000..{1999 + N})...")
    for i in range(N):
        yield from wb_write(top, B_BASE + i, test_b[i])
    print(f"  B = {test_b}")

    # Step 2: Read back inputs.
    print("Reading back inputs to verify...")
    ok = True
    for i in range(N):
        a_read = yield from wb_read(top, A_BASE + i)
        b_read = yield from wb_read(top, B_BASE + i)
        if a_read != test_a[i]:
            print(f"  ERROR: A[{i}] = {a_read:#x}, expected {test_a[i]:#x}")
            ok = False
        if b_read != test_b[i]:
            print(f"  ERROR: B[{i}] = {b_read:#x}, expected {test_b[i]:#x}")
            ok = False
    if ok:
        print("  All input values verified OK")
    else:
        print("  INPUT READBACK FAILED")
        return False

    # Step 3: Trigger computation.
    print(f"Triggering computation (CTRL START=1 at word 0x{CTRL_REG:03x})...")
    yield from wb_write(top, CTRL_REG, START)

    # Step 4: Poll for DONE.
    print("Waiting for DONE...")
    ctrl_val = 0
    done = False
    for _ in range(1000):
        ctrl_val = yield from wb_read(top, CTRL_REG)
        if ctrl_val & DONE:
            done = True
            break
        yield
    if done:
        print(f"  DONE (ctrl=0x{ctrl_val:08x})")
    else:
        print(f"  TIMEOUT (last ctrl=0x{ctrl_val:08x})")
        return False

    if ctrl_val & ERROR:
        print(f"  ERROR bit set (ctrl=0x{ctrl_val:08x})")
        return False

    # Step 5: Read output array.
    print("Verifying output array...")
    errors = 0
    for i in range(N):
        out = yield from wb_read(top, OUT_BASE + i)
        expected = test_a[i] + test_b[i]
        if out != expected:
            errors += 1
            print(f"  MISMATCH [{i}]: {test_a[i]} + {test_b[i]} = {out:#x}, "
                  f"expected {expected:#x}")
        else:
            print(f"  OK [{i}]: {test_a[i]} + {test_b[i]} = {out:#x}")

    # Step 6: Read debug registers.
    print("Reading debug registers...")
    dbg_a   = yield from wb_read(top, DEBUG_A)
    dbg_b   = yield from wb_read(top, DEBUG_B)
    dbg_sum = yield from wb_read(top, DEBUG_S)
    stat    = yield from wb_read(top, STAT_REG)
    print(f"  STAT  = 0x{stat:08x}")
    print(f"  DBG_A = 0x{dbg_a:08x} ({dbg_a})")
    print(f"  DBG_B = 0x{dbg_b:08x} ({dbg_b})")
    print(f"  DBG_S = 0x{dbg_sum:08x} ({dbg_sum})")

    print()
    if errors == 0:
        print(f"=== SIMD ADDER SIMULATION TEST PASSED ({N} elements) ===")
        return True
    else:
        print(f"=== SIMD ADDER SIMULATION TEST FAILED: {errors}/{N} mismatches ===")
        return False


def main():
    print("=" * 60)
    print("SIMD Adder Coprocessor - Standalone Simulation Test")
    print(f"N = {N} elements")
    print("=" * 60)
    print()

    top = SoCSIMD()
    result = False
    with Simulator(top, [test_gen(top)], clocks={"sys": 10}) as sim:
        sim.run()
    return result


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
