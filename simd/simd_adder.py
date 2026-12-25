#!/usr/bin/env python3

# Element-wise 32-bit Integer Adder
# Memory Map (byte offsets from base 0x80000000):
#   0x000 - 0x0FC : Input array A  (N x 32-bit, word 0x00-0x3F)
#   0x100 - 0x1FC : Input array B  (N x 32-bit, word 0x40-0x7F)
#   0x200 - 0x2FC : Output array   (N x 32-bit, word 0x80-0xBF)
#   0x300         : Control register (word 0xC0, bit0=START, bit1=DONE, bit2=ERROR)
#   0x304         : Status register  (word 0xC1, bit0=BUSY + debug fields)
#   0x308         : Debug A          (word 0xC2, last A value from compute)
#   0x30C         : Debug B          (word 0xC3, last B value from compute)
#   0x310         : Debug SUM        (word 0xC4, last computed sum)
#
# - Wishbone slave interface (32-bit data, word addressing)
# - 3 internal register files (N x 32-bit): input_a, input_b, output
# - Element-wise adder: output[i] = input_a[i] + input_b[i]
# - Simple counter: increments from 0 to N-1, one add/cycle
# - Polling-based completion (no interrupts)
#
# Register Interface:
#   Write START=1 to CONTROL (0x300) to begin computation.
#   Poll CONTROL until DONE=1.
#   Check ERROR bit for status.
#
# Usage:
#   from simd_adder import SIMDAdder
#   soc.submodules.simd_adder = SIMDAdder(n_elements=32)
#   soc.bus.add_slave(
#       name   = "simd_adder",
#       slave  = soc.submodules.simd_adder.bus,
#       region = SoCRegion(origin=0x8000_0000, size=0x10000, cached=False))
#
# Linux Userspace Access (via /dev/mem):
#   Base address: 0x80000000
#   Write N input values to A[0..N-1]  (byte offset 0x000)
#   Write N input values to B[0..N-1]  (byte offset 0x100)
#   Write START=1 to control register  (byte offset 0x300)
#   Poll DONE bit                      (byte offset 0x300)
#   Read N output values from OUT      (byte offset 0x200)

import math
from migen import *
from litex.gen import *
from litex.soc.interconnect         import wishbone

class SIMDAdder(LiteXModule):
    """
    SIMD Adder Coprocessor - Element-wise 32-bit Integer Adder

    Parameters
    ----------
    n_elements : int
        Number of SIMD elements (1-64). Default: 32.

    """
    def __init__(self, n_elements=32):
        assert 1 <= n_elements <= 64, "n_elements must be 1-64"

        # nbits: number of bits needed to address n_elements: log2(n_elements), minimum 1.
        nbits = max(1, int(math.log2(n_elements))) if n_elements > 1 else 1
        self.mem_a_regs   = [Signal(32, name=f"mem_a_{i}")   for i in range(n_elements)]
        self.mem_b_regs   = [Signal(32, name=f"mem_b_{i}")   for i in range(n_elements)]
        self.mem_out_regs = [Signal(32, name=f"mem_out_{i}") for i in range(n_elements)]

        # Mux outputs for bus read access.
        self.mem_a_mux_out   = Signal(32, name="mem_a_mux_out")
        self.mem_b_mux_out   = Signal(32, name="mem_b_mux_out")
        self.mem_out_mux_out = Signal(32, name="mem_out_mux_out")

        # Control/Status.
        self.start = Signal(name="start")
        self.done  = Signal(name="done")
        self.busy  = Signal(name="busy")
        self.error = Signal(name="error")

        # Debug signals.
        self.debug_write_count    = Signal(16, name="debug_write_count")
        self.debug_compute_cycles = Signal(8,  name="debug_compute_cycles")
        self.debug_out_wr_count   = Signal(16, name="debug_out_wr_count")
        self.debug_last_a         = Signal(32, name="debug_last_a")
        self.debug_last_b         = Signal(32, name="debug_last_b")
        self.debug_last_sum       = Signal(32, name="debug_last_sum")

        self.bus = wishbone.Interface(data_width=32, addressing="word")

        # Address decode.
        # Word address bits (within the 64KB region):
        #   7:6  : section select (00=A, 01=B, 10=Out, 11=Ctrl/Stat/Debug)
        #   5:2  : element index (0..N-1) for arrays
        #   1:0  : sub-select for ctrl/stat/debug
        sel_a    = ~self.bus.adr[6] & ~self.bus.adr[7]
        sel_b    =  self.bus.adr[6] & ~self.bus.adr[7]
        sel_o    = ~self.bus.adr[6] &  self.bus.adr[7]
        sel_ctrl =  self.bus.adr[6] &  self.bus.adr[7]

        # Element index: lower nbits bits of bus address.
        elem_idx = Signal(nbits)
        self.comb += [elem_idx[i].eq(self.bus.adr[i]) for i in range(nbits)]

        # Write enable from bus.
        wr_en = self.bus.we & self.bus.stb & self.bus.cyc

        # Mux logic for bus read access.
        for i in range(n_elements):
            self.comb += If(elem_idx == i,
                [
                    self.mem_a_mux_out.eq(self.mem_a_regs[i]),
                    self.mem_b_mux_out.eq(self.mem_b_regs[i]),
                    self.mem_out_mux_out.eq(self.mem_out_regs[i]),
                ]
            )

        # Bus write to input arrays (synchronous register file writes).
        for i in range(n_elements):
            self.sync += If(wr_en & sel_a & (elem_idx == i),
                self.mem_a_regs[i].eq(self.bus.dat_w)
            )
            self.sync += If(wr_en & sel_b & (elem_idx == i),
                self.mem_b_regs[i].eq(self.bus.dat_w)
            )

        # Debug: count writes to A/B arrays.
        self.sync += If(wr_en & (sel_a | sel_b),
            self.debug_write_count.eq(self.debug_write_count + 1)
        )

        # Bus read.
        rd_data = Signal(32)
        self.comb += [
            If(sel_a, rd_data.eq(self.mem_a_mux_out),
            ).Elif(sel_b, rd_data.eq(self.mem_b_mux_out),
            ).Elif(sel_o, rd_data.eq(self.mem_out_mux_out),
            ).Elif(sel_ctrl & ~self.bus.adr[0],
                # Control register (word 0xC0, byte 0x300).
                rd_data.eq(self.start | (self.done << 1) | (self.error << 2)),
            ).Elif(sel_ctrl & self.bus.adr[0] & ~self.bus.adr[1],
                # Status register (word 0xC1, byte 0x304).
                # bit0=BUSY, bits[4:1]=compute_cycles[3:0],
                # bits[19:16]=out_wr_count[3:0], bits[27:24]=last_a[3:0].
                rd_data.eq(
                    self.busy |
                    (self.debug_compute_cycles[0] << 1) |
                    (self.debug_compute_cycles[1] << 2) |
                    (self.debug_compute_cycles[2] << 3) |
                    (self.debug_compute_cycles[3] << 4) |
                    (self.debug_out_wr_count[0] << 16) |
                    (self.debug_out_wr_count[1] << 17) |
                    (self.debug_out_wr_count[2] << 18) |
                    (self.debug_out_wr_count[3] << 19) |
                    (self.debug_last_a[0] << 24) |
                    (self.debug_last_a[1] << 25) |
                    (self.debug_last_a[2] << 26) |
                    (self.debug_last_a[3] << 27)
                ),
            ).Elif(sel_ctrl & self.bus.adr[1] & ~self.bus.adr[2],
                # Debug A (word 0xC2, byte 0x308): last A value.
                rd_data.eq(self.debug_last_a),
            ).Elif(sel_ctrl & self.bus.adr[2] & ~self.bus.adr[1],
                # Debug B (word 0xC3, byte 0x30C): last B value.
                rd_data.eq(self.debug_last_b),
            ).Elif(sel_ctrl & self.bus.adr[1] & self.bus.adr[2],
                # Debug SUM (word 0xC4, byte 0x310): last computed sum.
                rd_data.eq(self.debug_last_sum),
            ).Else(rd_data.eq(0),
            )
        ]
        self.comb += self.bus.dat_r.eq(rd_data)

        # Compute counter.
        compute_idx = Signal(nbits, name="compute_idx")
        computing   = Signal(name="computing")

        # Mux logic for compute reads.
        calc_a_dat_r = Signal(32, name="calc_a_dat_r")
        calc_b_dat_r = Signal(32, name="calc_b_dat_r")

        for i in range(n_elements):
            self.comb += If(compute_idx == i,
                [
                    calc_a_dat_r.eq(self.mem_a_regs[i]),
                    calc_b_dat_r.eq(self.mem_b_regs[i]),
                ]
            )

        # Register file write (synchronous).
        for i in range(n_elements):
            self.sync += If(computing & (compute_idx == i),
                self.mem_out_regs[i].eq(self.mem_a_regs[i] + self.mem_b_regs[i])
            )

        # Debug: track compute cycles and capture last values.
        self.sync += If(computing,
            [
                self.debug_compute_cycles.eq(self.debug_compute_cycles + 1),
                self.debug_out_wr_count.eq(self.debug_out_wr_count + 1),
                self.debug_last_a.eq(calc_a_dat_r),
                self.debug_last_b.eq(calc_b_dat_r),
                self.debug_last_sum.eq(calc_a_dat_r + calc_b_dat_r),
            ]
        )

        # Start/Compute control.
        # On START (write bit0=1 to CTRL):
        #   - Latch start, reset compute_idx, begin computing.
        # While computing:
        #   - Increment compute_idx each cycle.
        #   - Stop when compute_idx reaches n_elements-1.
        self.sync += If(wr_en & sel_ctrl, self.start.eq(self.bus.dat_w[0])
        )
        self.sync += If(self.start & ~self.busy,
            [
                self.start.eq(0),
                self.busy.eq(1),
                self.done.eq(0),
                self.error.eq(0),
                compute_idx.eq(0),
                computing.eq(1),
            ]
        ).Elif(computing,
            If(compute_idx >= n_elements - 1,
                [
                    computing.eq(0),
                    self.busy.eq(0),
                    self.done.eq(1),
                ],
            ).Else(
                compute_idx.eq(compute_idx + 1),
            ),
        )

        # Wishbone ACK (1-cycle delay to match registered slave selection
        # in the LiteX interconnect).
        ack_reg = Signal(name="ack_reg")
        self.sync += ack_reg.eq(self.bus.stb & self.bus.cyc)
        self.comb += self.bus.ack.eq(ack_reg)
        self.comb += self.bus.err.eq(0)
