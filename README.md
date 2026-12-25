# Linux on CologneChip Gatemate Evaluation Board

The challenge with running Linux on a 8 MB RAM evaluation board is that not only
current Linux kernels are way larger than the allocated size with the default
compilation option, but also that the bootloader (OpenSBI) is hardcoded to boot at
the 16 MB limit, see ``linux-on-litex-vexriscv/buildroot-2026.11-rc2/output/build/opensbi-1.3.1-linux-on-litex-vexriscv/platform/litex/vexriscv/objects.mk`` stating
```
FW_TEXT_START=0x40F00000
FW_JUMP_FDT_ADDR=0x40EF0000
FW_PAYLOAD_FDT_ADDR=0x40EF0000
```
which must be updated to avoid jumping beyond the available 8 MB and avoid a bus error.

So the two tasks are to configure the bootloader to not access beyond 8 MB and shrink the Linux
kernel size to fit in 8 MB RAM. The root filesystem is expected to be executed from the SD card.

But first synthesize the microcontroller core itself with its peripherals.

## VexRISC-V synthesis

Install https://www.scala-sbt.org/1.x/docs/Installing-sbt-on-Linux.html#Installing+sbt+on+Linux
to install ``sbt`` (see section Debian)

Install the Gatemate synthesis tools from https://github.com/YosysHQ/oss-cad-suite-build/releases/ and
```
export PATH=$PATH:$HOME/oss-cad-suite/bin
```

Add https://github.com/litex-hub/linux-on-litex-vexriscv to the ``litex`` install

```
cd linux-on-litex-vexriscv
./make.py --board=colognechip_gatemate_evb --cpu-count=1 --rootfs mmcblk0p2 --build
openFPGALoader --board gatemate_evb_jtag --index-chain 0 --bitstream build/colognechip_gatemate_evb/gateware/colognechip_gatemate_evb.bit
```

## Buildroot:

We have selected the latest stable Buildroot by downloading ``buildroot-2026.11-rc2``. The
previous step has created a ``defconfig`` in ``buildroot/configs``. From there:

```
export BR2_EXTERNAL=$HOME/linux-on-litex-vexriscv/buildroot
make litex_vexriscv_gatemate_8mb_defconfig
```
since the ``litex_vexriscv_gatemate_8mb_defconfig`` was added by the patch
``solution/0002-make.py-gatemate-8mb.patch`` in addition to the default ``litex_vexriscv_defconfig``
configuration.

Smaller Linux kernel size (see ``solution/kernel.config``): disable ``Load all symbols for
debugging/ksymoops`` in
```
make linux-menuconfig
General Setup -> Load all symbols for debugging/ksymoops
```
and disable all features of ``Kernel hacking`` as well as SMP support (single CPU).
Enable ``Dead code and data elimination (EXPERIMENTAL)`` in ``General setup``

Remove ``Network File Systems`` and ``Miscellaneous filesystems``, all unnecessary file systems
(i.e. all but EXT4) as well as Ethernet and wireless support. Remove IPv6 support, USB and HID.
Compile with ``-Os`` for size instead of ``-O2`` for speed. These changes are summarized in the
``solution/kernel.config`` which can be copied in the Buildroot 2026.08.2
to overwrite ``output/build/linux-6.12/.config``.

The memory layout is defined in JSON files found in the ``images/`` subdirectory of
``linux-on-litex-vexriscv`` (not Buildroot): update ``boot.json`` to shrink addresses below 8 MB.
On the hardware, this file is also found on the first partition of the SD card image.
Since ``Image`` is 6005040 bytes, we try and adapt to the 8 MB of the CologneChip
Gatemate Evluation board, by squeezing Linux and the bootloader and yet leave enough free memory
between Linux (Image) and the devicetree for the kernel to execute:
```
{
{
    "Image"       : "0x40000000",
    "rv32.dtb"    : "0x406FF000",
    "opensbi.bin" : "0x40700000"
}
```
Make sure the ``sim.py`` is loading the right JSON file: for example
```
ram_init = get_mem_data("images/boot_8mb.json", endianness="little", offset=0x40000000)

```
uses ``boot_8mb.json`` instead of the default ``boot.json``.

The default ``./sim.py --cpu-count=1`` executes Linux in the 64 MB RAM simulation environment
and states during Linux kernel boot
```
[    0.124570] Memory: 49856K/65536K available (6779K kernel code, 572K rwdata, 1046K rodata, 273K init, 242K bss, 15220K reserved, 0K cma-reserved)
```
which informs on the memory layout, showing that indeed the kernel must fit in RAM.

The boot sequence completes with loading the root filesystem and a login prompt. However, this
sequence is not representative of the 8 MB Gatemate evaluation board. We will see that the
bootloader is hardcoded to access a memory range beyond 8 MB, and hence the simulation on a 64 MB
RAM system is cheating, even though we think we are only using the first 8 MB.

## OpenSBI bootloader

Check in ``linux-on-litex-vexriscv/buildroot-2026.11-rc2`` that
```
riscv64-unknown-elf-objdump -h output/images/fw_jump.elf | grep 04
   0 .text         0001b5e0  40700000  40700000  00001000  2**3
   1 .rodata       000041b8  4071c000  4071c000  0001d000  2**3
   2 .srodata      00000004  407201b8  407201b8  000211b8  2**2
   3 .rela.dyn     00000000  40721000  40721000  00022000  2**2
   4 .data         000003c8  40740000  40740000  00022000  2**3
   5 .bss          000004d0  40741000  40741000  000223c8  2**2
```
all lie in the sub-8 MB region (0x40800000)

OpenSBI is linked at 0x40F00000 (beyond the 8 MB range) so that ``sim.py`` must reposition
the region as defined in ``ROM_BOOT_ADDRESS``

The updates are implemented in ``buildroot-2026.11-rc2/output/build/opensbi-1.3.1-linux-on-litex-vexriscv/platform/litex/vexriscv/objects.mk``
with
```
  30 #PLATFORM_RISCV_ISA = rv32ima
  31 #PLATFORM_RISCV_CODE_MODEL = medany
  32
  33 # Blobs to build
 -34 FW_TEXT_START=0x40F00000
 +34 FW_TEXT_START=0x405C0000
  35 FW_DYNAMIC=y
  36 FW_JUMP=y
  37 FW_JUMP_ADDR=0x40000000
 -38 FW_JUMP_FDT_ADDR=0x40EF0000
 +38 FW_JUMP_FDT_ADDR=0x405BC000
  39 FW_PAYLOAD=y
  40 FW_PAYLOAD_OFFSET=0x40000000
 -41 FW_PAYLOAD_FDT_ADDR=0x40EF0000
 +41 FW_PAYLOAD_FDT_ADDR=0x405BC000
```

### 8 MB Memory Layout

Finally, in order to demonstrate execution on a simulated 8 MB envionment, we must
configure ``sim.py`` to exhibit only 8 MB. The ``MT48LC4M16`` chip emulation should
be 8 MB, but since the data bus is 16 bit wide for a 32 bit wide microcontroller, two
chips are used leading to a total of 16 MB, preventing the demonstration of the execution
on a 8 MB system. In order to only expose 8 MB, we must shrink the data bus width
so that only one MT48LC4M16 is seen:
```
sim.py --sdram-module MT48LC4M16 --sdram-data-width 16 --cpu-count=1
```
with the memory layout of
```
0x40000000 Linux Image (4.12 MB)
0x406FF000 rv32.dtb (2.2 KB)
0x40700000 OpenSBI fw_jump (257 KB)
```
and as can be seen below, OpenSBI and then Linux boot on a 8 MB simulation:
```
        __   _ __      _  __
       / /  (_) /____ | |/_/
      / /__/ / __/ -_)>  <
     /____/_/\__/\__/_/|_|
   Build your hardware, easily!

 (c) Copyright 2012-2026 Enjoy-Digital
 (c) Copyright 2007-2015 M-Labs

 BIOS built on Nov 29 2026 00:38:28
 BIOS CRC passed (e7661322)

 LiteX git sha1: 5609dba7e

--================ SoC =================--
CPU:            VexRiscv SMP-LINUX @ 100MHz
BUS:            wishbone 32-bit data/32-bit addr
CSR:            32-bit data big ordering
ROM:            64.0KiB
SRAM:           8.0KiB
SDRAM:          8.0MiB 16-bit @ 100MT/s (CL-2 CWL-2)
MAIN RAM:       8.0MiB

--=========== Initialization ===========--
Initializing SDRAM @0x40000000...
Switching SDRAM to software control.
Switching SDRAM to hardware control.
--================ Boot ================--
Booting from serial...
Press Q or ESC to abort boot completely.
sL5DdSMmkekro
Timeout
Executing booted program at 0x405c0000

--============== Liftoff! ==============--

OpenSBI v1.3
   ____                    _____ ____ _____
  / __ \                  / ____|  _ \_   _|
 | |  | |_ __   ___ _ __ | (___ | |_) || |
 | |  | | '_ \ / _ \ '_ \ \___ \|  _ < | |
 | |__| | |_) |  __/ | | |____) | |_) || |_
  \____/| .__/ \___|_| |_|_____/|____/_____|
        | |
        |_|

Platform Name             : LiteX / VexRiscv-SMP
Platform Features         : medeleg
Platform HART Count       : 8
Platform IPI Device       : aclint-mswi
Platform Timer Device     : aclint-mtimer @ 100000000Hz
Platform Console Device   : litex_uart
Platform HSM Device       : ---
Platform PMU Device       : ---
Platform Reboot Device    : ---
Platform Shutdown Device  : ---
Platform Suspend Device   : ---
Platform CPPC Device      : ---
Firmware Base             : 0x405c0000
Firmware Size             : 376 KB
Firmware RW Offset        : 0x40000
Firmware RW Size          : 120 KB
Firmware Heap Offset      : 0x52000
Firmware Heap Size        : 48 KB (total), 3 KB (reserved), 8 KB (used), 36 KB (free)
Firmware Scratch Size     : 4096 B (total), 452 B (used), 3644 B (free)
Runtime SBI Version       : 1.0

Boot HART ID              : 0
Boot HART Domain          : root
Boot HART Priv Version    : unknown
Boot HART Base ISA        : rv32ima
Boot HART ISA Extensions  : zicntr
Boot HART PMP Count       : 0
Boot HART PMP Granularity : 0
Boot HART PMP Address Bits: 0
Boot HART MHPM Count      : 0
Boot HART MIDELEG         : 0x00000222
Boot HART MEDELEG         : 0x0000b109
[    0.000000] Linux version 6.12.0 (jmfriedt@mn2s-benchaba11) (riscv32-buildroot-linux-gnu-gcc.br_real (Buildroot -g25a4a02-dirty) 14.4.0, GNU ld (GNU Binutils) 2.46.1) #4 Sat Nov 28 17:18:54 EST 2026
[    0.000000] Machine model: sim
[    0.000000] SBI specification v1.0 detected
[    0.000000] SBI implementation ID=0x1 Version=0x10003
[    0.000000] SBI TIME extension detected
[    0.000000] SBI IPI extension detected
[    0.000000] SBI RFENCE extension detected
[    0.000000] earlycon: liteuart0 at I/O port 0x0 (options '')
[    0.000000] Malformed early option 'console'
[    0.000000] earlycon: liteuart0 at MMIO 0xf0001000 (options '')
[    0.000000] printk: legacy bootconsole [liteuart0] enabled
[    0.000000] INITRD: 0x41000000+0x0051c000 is not a memory region - disabling initrd
...
```

The ``Qwen3.8-27B-Uncensored-Q4_K_M.gguf`` chatbot generated patches and instructions for
reproducing are in the <a href="solution/">solution</a> subdirectory.

## Executing on hardware

However, on the Gatemate hardware,
```
        __   _ __      _  __
       / /  (_) /____ | |/_/
      / /__/ / __/ -_)>  <
     /____/_/\__/\__/_/|_|
   Build your hardware, easily!

 (c) Copyright 2012-2026 Enjoy-Digital
 (c) Copyright 2007-2015 M-Labs

 BIOS CRC passed (5a284fa9)

 LiteX git sha1: afed66238

--================ SoC =================--
CPU:            VexRiscv SMP-LINUX @ 24MHz
BUS:            wishbone 32-bit data/32-bit addr 
CSR:            32-bit data big ordering
ROM:            64.0KiB
SRAM:           6.0KiB
FLASH:          8.0MiB
MAIN RAM:       8.0MiB

HyperRAM init... 
HyperRAM Clk Ratio 4:1
HyperRAM Variable Latency: 3 CK (X1)
HyperRAM Drive Strength: 19 ohm
HyperRAM Configuration Register 0: ffe7 

--=========== Initialization ===========--
Memtest at 0x40000000 (2.0MiB)...
  Write: 0x40000000-0x40200000 2.0MiB
   Read: 0x40000000-0x40200000 2.0MiB
Memtest OK
Memspeed at 0x40000000 (Sequential, 2.0MiB)...
  Write speed: 11.3MiB/s
   Read speed: 7.0MiB/s

Initializing mx25r6435f SPI Flash @0x00800000... 
SPI Flash clk configured to 12 MHz (div: 2)
Memspeed at 0x800000 (Sequential, 4.0KiB)...
   Read speed: 980.7KiB/s 
Memspeed at 0x800000 (Random, 4.0KiB)...
   Read speed: 397.7KiB/s 

--================ Boot ================--
Booting from serial...
Press Q or ESC to abort boot completely.
sL5DdSMmkekro
             Timeout
Booting from SDCard in SD-Mode...
Booting from boot.json...
Copying Image to 0x40000000 (7283096 bytes)...
[########################################]
Copying rv32.dtb to 0x405bc000 (3213 bytes)...
[########################################]
Copying opensbi.bin to 0x405c0000 (263636 bytes)...
[########################################]
Executing booted program at 0x405c0000
     
--============== Liftoff! ==============--
     
OpenSBI v1.3
   ____                    _____ ____ _____
  / __ \                  / ____|  _ \_   _| 
 | |  | |_ __   ___ _ __ | (___ | |_) || |
 | |  | | '_ \ / _ \ '_ \ \___ \|  _ < | |
 | |__| | |_) |  __/ | | |____) | |_) || |_
  \____/| .__/ \___|_| |_|_____/|____/_____| 
        | |
        |_|
     
Platform Name             : LiteX / VexRiscv-SMP
Platform Features         : medeleg 
Platform HART Count       : 8
Platform IPI Device       : aclint-mswi
Platform Timer Device     : aclint-mtimer @ 100000000Hz
Platform Console Device   : litex_uart
Platform HSM Device       : ---
Platform PMU Device       : ---
Platform Reboot Device    : ---
Platform Shutdown Device  : ---
Platform Suspend Device   : ---
Platform CPPC Device      : ---
Firmware Base             : 0x405c0000
Firmware Size             : 376 KB
Firmware RW Offset        : 0x40000 
Firmware RW Size          : 120 KB
Firmware Heap Offset      : 0x52000 
Firmware Heap Size        : 48 KB (total), 3 KB (reserved), 8 KB (used), 36 KB (free)
Firmware Scratch Size     : 4096 B (total), 452 B (used), 3644 B (free)
Runtime SBI Version       : 1.0
     
Domain0 Name              : root
Domain0 Boot HART         : 0
Domain0 HARTs             : 0*,1*,2*,3*,4*,5*,6*,7*
Domain0 Region00          : 0xf0018000-0xf001bfff M: (I,R,W) S/U: ()
Domain0 Region01          : 0xf0010000-0xf0017fff M: (I,R,W) S/U: ()
Domain0 Region02          : 0x40740000-0x4075ffff M: (R,W) S/U: ()
Domain0 Region03          : 0x40700000-0x4073ffff M: (R,X) S/U: ()
Domain0 Region04          : 0x00000000-0xffffffff M: (R,W,X) S/U: (R,W,X)
Domain0 Next Address      : 0x40000000
Domain0 Next Arg1         : 0x40ef0000
Domain0 Next Mode         : S-mode
Domain0 SysReset          : yes
Domain0 SysSuspend        : yes
 
Boot HART ID              : 0
Boot HART Domain          : root
Boot HART Priv Version    : unknown 
Boot HART Base ISA        : rv32ima 
Boot HART ISA Extensions  : zicntr
Boot HART PMP Count       : 0
Boot HART PMP Granularity : 0
Boot HART PMP Address Bits: 0
Boot HART MHPM Count      : 0
Boot HART MIDELEG         : 0x00000222
Boot HART MEDELEG         : 0x0000b109
[    0.000000] Linux version 6.12.0 (jmfriedt@mn2s-benchaba11) (riscv32-buildroot-linux-gnu-gcc.br_6
[    0.000000] Machine model: colognechip_gatemate_evb
[    0.000000] SBI specification v1.0 detected
[    0.000000] SBI implementation ID=0x1 Version=0x10003
[    0.000000] SBI TIME extension detected
[    0.000000] SBI IPI extension detected
...
[    0.083812] pid_max: default: 32768 minimum: 301
[    0.153065] Mount-cache hash table entries: 1024 (order: 0, 4096 bytes, linear)
[    0.174622] Mountpoint-cache hash table entries: 1024 (order: 0, 4096 bytes, linear)
```
after updating the ``boot.json`` in the first SD card partition, but then reboots, hinting
at a memory access issue.

<img src="picture.jpg">

using the serial port on top pins of PMODB (``/dev/ttyUSB2``) for the RISC-V console
and an SD card reader on PMODA.

Notice the ``reserved_memory`` address range in the devicetree.

See https://github.com/litex-hub/linux-on-litex-vexriscv/issues/4 on shrinking memory requirements.

Kernel size can be further reduced from 4.3 MB to 3.66 MB by disabling:
- EXT2, EXT3 (keeping only EXT4)
- FAT/MSDOS/VFAT
- NLS (codepage translation)
- CRYPTO
- FSNOTIFY/DNOTIFY/INOTIFY
- EXPORTFS, FILE_LOCKING
- DRM/FB (video)                                             
- SPI
- Debug/kprobes/ftrace

```
python3 sim.py --sdram-module MT48LC4M16 --sdram-data-width 16 --sdcard images/sdcard.img
```
