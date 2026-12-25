# Gatemate 8 MB — Linux on LiteX/VexRiscv

Boot a minimal Linux kernel on an 8 MB SDRAM system (MT48LC4M16, 16-bit)
matching the CologneChip Gatemate evaluation board.

## Verified Working State

**Simulation output (last ~10 lines before waiting for root):**
```
[    0.516950] LiteX SoC Controller driver initialized
[    0.532495] f0001000.serial: ttyLXU0 at MMIO 0x0 (irq = 1, base_baud = 0) is a liteuart
[    0.534253] printk: legacy console [liteuart0] enabled
[    0.535230] printk: legacy bootconsole [liteuart0] disabled
[    0.575662] i2c_dev: i2c /dev entries driver
[    0.909680] clk: Disabling unused clocks
[    0.915039] Waiting for root device /dev/ram0...
```

Linux boots to console, all drivers initialize, then waits for root.
On real hardware, the rootfs comes from SD card (`/dev/mmcblk0p2`).

## 8 MB Memory Layout

```
0x40000000 ┌─────────────────────────────────────┐
           │  Linux Image (3.66 MB)              │
0x403A764C ├─────────────────────────────────────┤
           │  (free - kernel heap/page tables)   │
0x406FF000 ├─────────────────────────────────────┤
           │  rv32.dtb (2.2 KB)                  │
0x40700000 ├─────────────────────────────────────┤
           │  OpenSBI fw_jump (~257 KB)          │
           │  (entry point: 0x40700000)          │
0x40800000 └─────────────────────────────────────┘
```

**Critical constraint**: OpenSBI must be at 0x40700000 (or 0x40600000).
Addresses like 0x403A9000, 0x40400000, 0x405C0000 cause a **Bus error**
during kernel init (the kernel's memory allocator needs the space between
the Image and the reserved region to be free).

## File Contents

| File | Purpose |
|------|---------|
| `0001-sim.py-8mb-sdram-support.patch` | Patches `sim.py`: adds `--without-sdram`, `--main-ram-size`, `--sdcard`, SDRAM/in-RAM mode, OpenSBI repositioning, `SERIAL_BOOT_DISABLE` |
| `0002-make.py-gatemate-8mb.patch` | Patches `make.py`: adds `--with-main-ram`, `--main-ram-size`, `--no-compile-software`, Gatemate defconfig selection, OpenSBI repositioning for hardware |
| `opensbi_objects.mk` | OpenSBI `platform/litex/vexriscv/objects.mk` with `FW_TEXT_START=0x40700000`, `FW_JUMP_FDT_ADDR=0x406FF000`, `FW_PAYLOAD=n`, `PLATFORM_RISCV_XLEN=32` |
| `boot_8mb.json` | Boot address map: Image@0x40000000, dtb@0x406FF000, opensbi@0x40700000 |
| `litex_vexriscv_gatemate_8mb_defconfig` | Buildroot defconfig: RV32, kernel 6.12, OpenSBI from litex-hub fork |
| `kernel-defconfig` | Kernel defconfig: minimal config with LiteX drivers, no SMP/NET/USB |
| `kernel.config` | Full resolved kernel `.config` (the exact config that produced the 3.66 MB Image) |

## Reproduction Steps

### Prerequisites
- `verilator` (5.032+)
- `meson` on PATH (e.g. `~/.local/bin/meson`)
- Buildroot 2026.11-rc2 (or compatible)
- Linux kernel 6.12 source (fetched by Buildroot)
- OpenSBI `litex-hub/opensbi` tag `1.3.1-linux-on-litex-vexriscv` (fetched by Buildroot)
- RISC-V cross compiler: `riscv64-unknown-elf-gcc` (for OpenSBI)
- `dtc` (device tree compiler)

### 1. Apply patches to the repo

```bash
cd linux-on-litex-vexriscv

# sim.py — SDRAM mode, in-RAM mode, OpenSBI repositioning
git apply 0001-sim.py-8mb-sdram-support.patch

# make.py — Gatemate board options
git apply 0002-make.py-gatemate-8mb.patch
```

### 2. Add the Buildroot defconfig and kernel config

```bash
cp litex_vexriscv_gatemate_8mb_defconfig buildroot/configs/
cp kernel-defconfig buildroot/board/litex_vexriscv/linux-gatemate-8mb-defconfig
cp boot_8mb.json images/boot_8mb.json
```

### 3. Apply the OpenSBI configuration (inside the buildroot tree)

After Buildroot fetches OpenSBI, replace `platform/litex/vexriscv/objects.mk`:

```bash
cd buildroot-2026.11-rc2/output/build/opensbi-1.3.1-linux-on-litex-vexriscv
# Replace the objects.mk with the one from solution_final:
cp /path/to/solution_final/opensbi_objects.mk platform/litex/vexriscv/objects.mk
```

Or apply manually — the key changes from default:
- `FW_TEXT_START=0x40F00000` → `FW_TEXT_START=0x40700000`
- `FW_JUMP_FDT_ADDR=0x40EF0000` → `FW_JUMP_FDT_ADDR=0x406FF000`
- `FW_PAYLOAD=y` → `FW_PAYLOAD=n`
- `#PLATFORM_RISCV_XLEN = 32` → pass `PLATFORM_RISCV_XLEN=32` on the make command

### 4. Build the kernel (via Buildroot)

```bash
cd buildroot-2026.11-rc2
make litex_vexriscv_gatemate_8mb_defconfig
make
```

Verify the Image is ~3.7 MB and ELF32:
```bash
ls -la output/images/Image          # should be ~3,831,372 bytes
./output/host/riscv32-buildroot-linux-gnu/bin/readelf -h output/build/linux-6.12/vmlinux | grep Class
# should say ELF32
```

### 5. Build OpenSBI (RV32)

**CRITICAL**: OpenSBI must be compiled for RV32. Without `PLATFORM_RISCV_XLEN=32`,
it defaults to RV64 and will NOT work on the RV32 VexRiscv CPU.

```bash
cd buildroot-2026.11-rc2/output/build/opensbi-1.3.1-linux-on-litex-vexriscv
rm -rf build/   # MUST do full clean, not just "make clean"
make PLATFORM=litex/vexriscv \
     FW_JUMP_ADDR=0x40000000 \
     FW_JUMP_FDTADDR=0x406FF000 \
     CROSS_COMPILE=riscv64-unknown-elf- \
     FW_PAYLOAD=n \
     PLATFORM_RISCV_XLEN=32 \
     -j$(nproc)

# Copy to the images directory
cp build/platform/litex/vexriscv/firmware/fw_jump.bin \
   /path/to/linux-on-litex-vexriscv/buildroot-2026.11-rc2/output/images/fw_jump.bin
```

### 6. Copy images into the simulation tree

```bash
cd linux-on-litex-vexriscv
cp buildroot-2026.11-rc2/output/images/Image images/Image
# images/opensbi.bin is a symlink to fw_jump.bin — verify it points correctly
ls -la images/opensbi.bin images/Image
```

### 7. Run the simulation

```bash
env PATH="$HOME/.local/bin:$PATH" python3 sim.py \
    --sdram-module MT48LC4M16 \
    --sdram-data-width 16
```

Expected output:
- LiteX BIOS banner, SDRAM init (8 MB, 16-bit)
- `Executing booted program at 0x40700000`
- `Liftoff!`
- `OpenSBI v1.3` with domain info, `Next Address: 0x40000000`
- `Linux version 6.12.0 ...`
- `Memory: 3476K/8192K available`
- Drivers init (liteuart, pps_core, FPGA manager, PLIC, SoC controller)
- `Waiting for root device /dev/ram0...` (expected — no initrd)

### 8. Build for real hardware (Gatemate EVB)

```bash
env PATH="$HOME/.local/bin:$PATH" python3 make.py \
    --board colognechip_gatemate_evb \
    --with-main-ram \
    --main-ram-size 8388608 \
    --rootfs mmcblk0p2
```

For real hardware, the rootfs must come from SD card partition 2 (`/dev/mmcblk0p2`).
The DTB is generated with `root=/dev/mmcblk0p2` and `initrd=disabled`.

## Key Design Decisions & Lessons Learned

### 1. OpenSBI is NOT position-independent
`fw_jump.bin` must be loaded at the exact `FW_TEXT_START` address.
The entry point and all absolute references are baked in at link time.
Changing the address requires a full rebuild (`rm -rf build/ && make`).

### 2. OpenSBI must be compiled for RV32
The default OpenSBI build uses RV64 (xlen=64). The VexRiscv SMP CPU in this
configuration is RV32 (`rv32ima`). **Must pass `PLATFORM_RISCV_XLEN=32`** to
the make command. Without this, OpenSBI boots but produces no output (silent
failure).

### 3. FW_PAYLOAD and FW_JUMP are mutually exclusive
The default `objects.mk` has both `FW_PAYLOAD=y` and `FW_JUMP=y`.
This causes OpenSBI to try loading a payload instead of jumping to the kernel.
**Must set `FW_PAYLOAD=n`**.

### 4. SERIAL_BOOT_DISABLE is required
The LiteX BIOS tries serial boot (priority 0) before ROM boot (priority 20).
Without `SERIAL_BOOT_DISABLE`, the BIOS hangs waiting for serial input and
never reaches the ROM boot address.

### 5. OpenSBI address constraint
OpenSBI only works at certain addresses. **0x40700000 and 0x40600000 work.**
Addresses like 0x403A9000, 0x40400000, 0x405C0000 cause a **Bus error**
during kernel initialization (after "Mountpoint-cache hash table entries").
The kernel's memory allocator needs contiguous free space between the Image
end and the first reserved region.

### 6. Kernel size reduction
The defconfig disables SMP, NET, USB, INPUT, KALLSYMS, DEBUG_KERNEL, MODULES,
and enables `CC_OPTIMIZE_FOR_SIZE` (-Os) and `LD_DEAD_CODE_DATA_ELIMINATION`
to bring the Image from ~11 MB to ~3.66 MB.

### 7. SDRAM_TEST_DISABLE
The BIOS memtest overwrites the first 2 MB of SDRAM (where the kernel Image
lives), so `SDRAM_TEST_DISABLE` must remain enabled.

### 8. Rootfs cannot fit as initrd in 8 MB
Even a minimal rootfs (2.36 MB) + kernel (3.66 MB) + OpenSBI (0.25 MB) + DTB
exceeds the available space when accounting for the kernel's runtime memory
needs. On real hardware, the rootfs must come from SD card.

## Debugging Notes

### Bus error at "Mountpoint-cache hash table entries"
**Cause**: OpenSBI at 0x405C0000 was too close to the kernel Image end
(0x403A764C). The kernel's memory allocator (SLUB) needs contiguous free
pages between the Image and the first reserved region. With OpenSBI at
0x405C0000, the gap was only ~2.1 MB, which was insufficient.

**Fix**: Move OpenSBI to 0x40700000, creating a ~2.5 MB gap. This gives the
kernel enough space for its allocator, page tables, and early allocations.

### No OpenSBI output after "Liftoff!"
**Cause**: OpenSBI was compiled for RV64 (xlen=64) instead of RV32.
The VexRiscv CPU is RV32, so RV64 instructions cause immediate bus errors.

**Fix**: Rebuild OpenSBI with `PLATFORM_RISCV_XLEN=32`.

### OpenSBI doesn't jump to kernel
**Cause**: `FW_PAYLOAD=y` was set in `objects.mk`, causing OpenSBI to try
loading a payload instead of jumping to the kernel address.

**Fix**: Set `FW_PAYLOAD=n` in `objects.mk` and rebuild.

### BIOS hangs at "Booting from serial..."
**Cause**: Serial boot has priority 0 (higher than ROM boot priority 20).
The BIOS waits for serial input before trying ROM boot.

**Fix**: Add `self.add_constant("SERIAL_BOOT_DISABLE")` in `sim.py`.

### MMC command timeouts (CMD8, CMD55)
**Status**: Unresolved in simulation. The SDEmulator integration compiles
and links correctly, but the SD card commands time out. This is a secondary
issue — the primary boot path (kernel + OpenSBI) works. On real hardware,
the MMC driver timeout was increased from 20000 to 200000 µs as a diagnostic.

## Kernel Size Optimization Details

Starting from the default LiteX kernel config (~11 MB Image), the following
optimizations were applied to reach 3.66 MB:

1. **`CONFIG_CC_OPTIMIZE_FOR_SIZE=y`** (-Os instead of -O2)
2. **`CONFIG_LD_DEAD_CODE_DATA_ELIMINATION=y`** (strip unused sections)
3. **Disabled SMP** (single core)
4. **Disabled NET, USB, INPUT, MTD**
5. **Disabled EXT3, FAT, NLS, CRYPTO, FSNOTIFY, EXPORTFS**
6. **Disabled DRM, FB, SPI_SPIDEV**
7. **Disabled DEBUG features, KPROBES, FTRACE**
8. **`CONFIG_PANIC_TIMEOUT=0`** (reboot on panic — for real hardware debugging)

## Verification Checklist

- [x] OpenSBI boots and shows full output (v1.3, domain info, HART info)
- [x] OpenSBI jumps to kernel at 0x40000000
- [x] Linux kernel boots (version 6.12.0, ELF32/RV32)
- [x] Memory detected: 8192K total, 3476K available
- [x] All LiteX drivers initialize (UART, GPIO, PWM, I2C, PLIC, SoC controller)
- [x] Console enabled (liteuart)
- [x] No bus errors, no panics
- [x] Kernel reaches "Waiting for root device" (expected without initrd)
- [x] DTB correctly parsed (memory, reserved-memory, opensbi node)
- [x] OpenSBI at 0x40700000 (within 8 MB boundary)
