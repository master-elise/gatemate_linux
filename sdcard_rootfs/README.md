# Linux with a working SD card root filesystem

Linux 6.12 on the GateMate A1 evaluation board (8 MB HyperRAM). Login reached after about 80 s, read/write ext2 root filesystem on the SD card.
A 512 KB file was still identical after a reboot. Full log: [boot-log.txt](boot-log.txt). Prebuilt image is available at `./prebuilt`

## Changes made

| # | Change | Why | Patch |
|---|---|---|---|
| 1 | HyperRAM: `burst_boundary=32`, `clk_ratio="2:1"` | Linux was corrupted in RAM after loading | patch 3 |
| 2 | nextpnr: `fpga_mode=2` (economy) | timing was computed for "speed", but the PLL is set to "economy" | patch 2 |
| 3 | `sys_clk_freq`: 24 MHz -> 15.625 MHz | in economy mode the design only reaches about 20 MHz | patch 1 |
| 4 | Kernel reduced to 2.0 MB | it overlapped the device tree and OpenSBI | patch 1 |
| 5 | Device tree at `0x40770000`, OpenSBI at `0x40780000` | they must be in the 8 MB and after the kernel | patch 1 |
| 6 | Root filesystem: static uClibc + Busybox, ext2, 16 MB of swap | speed: a 72 MB glibc one also boots, but takes over 15 min | patch 1 |

### HyperRAM bursts

CRC of the kernel in RAM, read 12 times at 15.625 MHz (one build per line):

| `clk_ratio` | Bursts | Correct CRC | Read speed |
|---|---|---|---|
| 4:1 | no limit (original) | 0 / 12 | |
| 4:1 | off | 12 / 12 | |
| 4:1 | 16 bytes | 12 / 12 | 2.7 MiB/s |
| 2:1 | 32 bytes (used here) | 12 / 12 | 5.6 MiB/s |

Most likely cause (not measured): a long burst keeps CS# low for more than about 4 us (tCSM), which blocks the RAM's refresh.

### `fpga_mode`

nextpnr also uses this option to estimate delays during placement, so it changes the result, not only the report. In a separate
rebuild without it, 3 of 4 bitstreams rebooted while Linux was starting.

## Rebuilding the image

Apply each patch with `git apply` on a **clean** checkout. Do not combine them with the patches in `solution/`: both add
`litex_vexriscv_gatemate_8mb_defconfig` and edit `make.py`.

| Patch | Repository | Tested commit |
|---|---|---|
| `patches/1-linux-on-litex-vexriscv.patch` | [linux-on-litex-vexriscv](https://github.com/litex-hub/linux-on-litex-vexriscv) | `25a4a02` |
| `patches/2-litex.patch` | [litex](https://github.com/enjoy-digital/litex) | `0795032fc` |
| `patches/3-litex-boards.patch` | [litex-boards](https://github.com/litex-hub/litex-boards) | `9a5961a6` |

```
# 1. FPGA design, in linux-on-litex-vexriscv
./make.py --board=colognechip_gatemate_evb --cpu-count=1 --rootfs mmcblk0p2 --build

# 2. SD card image, in Buildroot 2026.11 (result: linux-on-litex-vexriscv/images/sdcard.img)
make BR2_EXTERNAL=<path>/linux-on-litex-vexriscv/buildroot litex_vexriscv_gatemate_8mb_defconfig
make
```
