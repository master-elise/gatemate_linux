# Gatemate 8 MB — Linux on LiteX/VexRiscv

Boot a minimal Linux kernel on an 8 MB SDRAM system (2x MT48LC4M16, 16-bit)
matching the CologneChip Gatemate evaluation board.

## 8 MB Memory Layout

```
0x40000000 ┌─────────────────────────────────────┐
           │  Linux Image (4.2 MB)               │
0x405BC000 ├─────────────────────────────────────┤
           │  rv32.dtb (2.2 KB)                  │
0x405C0000 ├─────────────────────────────────────┤
           │  OpenSBI fw_jump (~258 KB)          │
           │  (entry point: 0x405C0000)          │
0x40800000 └─────────────────────────────────────┘
```

## File Contents

| File | Purpose |
|------|---------|
| `0001-sim.py-8mb-sdram-support.patch` | Patches `sim.py`: adds `--without-sdram`, `--main-ram-size`, SDRAM/in-RAM mode selection, OpenSBI repositioning logic for small RAM |
| `0002-make.py-gatemate-8mb.patch` | Patches `make.py`: adds `--with-main-ram`, `--main-ram-size`, `--no-compile-software`, Gatemate defconfig selection |
| `0003-opensbi-gatemate-8mb-addr.patch` | Patches OpenSBI `objects.mk`: changes `FW_TEXT_START` from 0x40F00000 → 0x405C0000 and FDT addresses to fit within 8 MB |
| `litex_vexriscv_gatemate_8mb_defconfig` | Buildroot defconfig: RV32, kernel 6.12 with Gatemate 8 MB config, OpenSBI from litex-hub fork |
| `kernel-defconfig` | Kernel defconfig: minimal config with LiteX drivers (UART, GPIO, PWM, I2C, SPI, MMC), no SMP, no NET, no USB |
| `boot_8mb.json` | Boot address map: Image@0x40000000, dtb@0x405bc000, opensbi@0x405c0000 |

## Reproduction Steps

### Prerequisites
- `verilator` (5.032+)
- `meson` on PATH (e.g. `~/.local/bin/meson`)
- Buildroot 2026.11-rc2 (or compatible)
- Linux kernel 6.12 source (fetched by Buildroot)
- OpenSBI `litex-hub/opensbi` tag `1.3.1-linux-on-litex-vexriscv` (fetched by Buildroot)

### 1. Apply patches to the repo

```bash
cd linux-on-litex-vexriscv

# sim.py — SDRAM mode, in-RAM mode, OpenSBI repositioning
git apply 0001-sim.py-8mb-sdram-support.patch

# make.py — Gatemate board options
git apply 0002-make.py-gatemate-8mb.patch
```

### 2. Add the buildroot defconfig and kernel config

```bash
cp litex_vexriscv_gatemate_8mb_defconfig buildroot/configs/
cp kernel-defconfig buildroot/board/litex_vexriscv/linux-gatemate-8mb-defconfig
cp boot_8mb.json images/boot_8mb.json
```

### 3. Apply the OpenSBI address patch (inside the buildroot tree)

After Buildroot fetches OpenSBI, patch `platform/litex/vexriscv/objects.mk`:

```bash
cd buildroot-2026.11-rc2/output/build/opensbi-1.3.1-linux-on-litex-vexriscv
git apply ../../patches/opensbi/1.3.1-linux-on-litex-vexriscv/0003-opensbi-gatemate-8mb-addr.patch
```

Or apply manually:
- `FW_TEXT_START=0x40F00000` → `FW_TEXT_START=0x405C0000`
- `FW_JUMP_FDT_ADDR=0x40EF0000` → `FW_JUMP_FDT_ADDR=0x405BC000`
- `FW_PAYLOAD_FDT_ADDR=0x40EF0000` → `FW_PAYLOAD_FDT_ADDR=0x405BC000`

### 4. Build the kernel (via Buildroot)

```bash
cd buildroot-2026.11-rc2
make litex_vexriscv_gatemate_8mb_defconfig
make
```

Verify the Image is < 6 MB and ELF32:
```bash
ls -la output/images/Image
readelf -h output/build/linux-6.12/vmlinux | grep Class   # should say ELF32
```

### 5. Copy images into the simulation tree

```bash
cd ..
cp buildroot-2026.11-rc2/output/images/Image images/Image
cp buildroot-2026.11-rc2/output/images/fw_jump.bin buildroot-2026.11-rc2/output/images/fw_jump.bin
# images/opensbi.bin is a symlink to fw_jump.bin — verify it points correctly
```

### 6. Run the simulation

```bash
env PATH="$HOME/.local/bin:$PATH" python3 sim.py \
    --sdram-module MT48LC4M16 \
    --sdram-data-width 16
```

Expected output:
- OpenSBI banner (Platform: LiteX / VexRiscv-SMP, HART Count: 1)
- Linux kernel banner (Linux version 6.12)
- `memory: 8.0MiB` (or similar, confirming 8 MB SDRAM)
- `run-parts: executing /etc/init.d/rcS ...`
- `Welcome to Buildroot`

## Key Design Decisions

1. **OpenSBI is NOT position-independent**: `fw_jump.bin` must be loaded at the exact
   `FW_TEXT_START` address. The entry point and all absolute references are baked in
   at link time.

2. **BIOS cannot decompress gzip**: LiteX BIOS has no inflate support, so the
   uncompressed `Image` must fit within 8 MB minus OpenSBI + dtb.

3. **Kernel size reduction**: The defconfig disables SMP, NET, USB, INPUT, KALLSYMS,
   DEBUG_KERNEL, MODULES, and enables `CC_OPTIMIZE_FOR_SIZE` (-Os) and
   `LD_DEAD_CODE_DATA_ELIMINATION` to bring the Image from ~11 MB to ~4.2 MB.

4. **RV32 is mandatory**: VexRiscv SMP in this configuration is RV32. The kernel
   must be built with `CONFIG_ARCH_RV32I=y` (ELF32), not RV64.

5. **MT48LC4M16 @ 16-bit = 8 MB**: Single chip matches the Gatemate's per-chip
   SDRAM configuration. The LiteDRAM wishbone bridge handles the 16→32 bit width
   conversion automatically.

## Additional Files

| File | Purpose |
|------|---------|
| `kernel.config` | Full resolved kernel `.config` (2652 lines) — the exact config used for the successful 4.2 MB Image build. Use this directly if you don't want to rely on `olddefconfig` expansion. |

## Boot Command (verified working)

```bash
cd linux-on-litex-vexriscv
env PATH="$HOME/.local/bin:$PATH" python3 sim.py \
    --sdram-module MT48LC4M16 \
    --sdram-data-width 16
```

This uses 1 SDRAM chip (MT48LC4M16 = 8 MB at 16-bit), no SMP (default CPU count = 1).
