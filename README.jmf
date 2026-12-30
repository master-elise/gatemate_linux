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

On the Gatemate hardware,
```
        __   _ __      _  __
       / /  (_) /____ | |/_/
      / /__/ / __/ -_)>  <
     /____/_/\__/\__/_/|_|
   Build your hardware, easily!

 (c) Copyright 2012-2026 Enjoy-Digital
 (c) Copyright 2007-2015 M-Labs

<<<<<<< HEAD
 BIOS CRC passed (5a284fa9)

 LiteX git sha1: afed66238

--================ SoC =================--
CPU:            VexRiscv SMP-LINUX @ 24MHz
BUS:            wishbone 32-bit data/32-bit addr 
=======
 BIOS CRC passed (85f6cd9b)

 LiteX git sha1: 0795032fc

--================ SoC =================--
CPU:            VexRiscv SMP-LINUX @ 15MHz
BUS:            wishbone 32-bit data/32-bit addr
>>>>>>> c1944cc36f01b0306d8c614b591b9d9dcd0a59f3
CSR:            32-bit data big ordering
ROM:            64.0KiB
SRAM:           6.0KiB
FLASH:          8.0MiB
MAIN RAM:       8.0MiB

<<<<<<< HEAD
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
=======
HyperRAM init...
HyperRAM Clk Ratio 2:1
HyperRAM Variable Latency: 3 CK (X1)
HyperRAM Drive Strength: 19 ohm
HyperRAM Configuration Register 0: ffff

--=========== Initialization ===========--
Memtest at 0x40000000 (2.0MiB)...
  Write: 0x40000000-0x40000000 0B   
...
  Read: 0x40000000-0x40200000 2.0MiB   
Memtest OK
Memspeed at 0x40000000 (Sequential, 2.0MiB)...
  Write speed: 9.1MiB/s
   Read speed: 5.6MiB/s

Initializing mx25r6435f SPI Flash @0x00800000...
SPI Flash clk configured to 7 MHz (div: 2)
Memspeed at 0x800000 (Sequential, 4.0KiB)...
   Read speed: 468.9KiB/s
Memspeed at 0x800000 (Random, 4.0KiB)...
   Read speed: 446.7KiB/s
>>>>>>> c1944cc36f01b0306d8c614b591b9d9dcd0a59f3

--================ Boot ================--
Booting from serial...
Press Q or ESC to abort boot completely.
sL5DdSMmkekro
<<<<<<< HEAD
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
=======
Timeout
Booting from SDCard in SD-Mode...
Booting from boot.json...
Copying Image to 0x40000000 (2003484 bytes)...
[                                        ][########################################
Copying rv32.dtb to 0x40770000 (3213 bytes)...
[                                        ][########################################
Copying opensbi.bin to 0x40780000 (263644 bytes)...
[                                        ][########################################
Executing booted program at 0x40780000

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
>>>>>>> c1944cc36f01b0306d8c614b591b9d9dcd0a59f3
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
<<<<<<< HEAD
Firmware Base             : 0x405c0000
Firmware Size             : 376 KB
Firmware RW Offset        : 0x40000 
Firmware RW Size          : 120 KB
Firmware Heap Offset      : 0x52000 
Firmware Heap Size        : 48 KB (total), 3 KB (reserved), 8 KB (used), 36 KB (free)
Firmware Scratch Size     : 4096 B (total), 452 B (used), 3644 B (free)
Runtime SBI Version       : 1.0
     
=======
Firmware Base             : 0x40780000
Firmware Size             : 376 KB
Firmware RW Offset        : 0x40000
Firmware RW Size          : 120 KB
Firmware Heap Offset      : 0x52000
Firmware Heap Size        : 48 KB (total), 3 KB (reserved), 8 KB (used), 36 KB (free)
Firmware Scratch Size     : 4096 B (total), 452 B (used), 3644 B (free)
Runtime SBI Version       : 1.0

>>>>>>> c1944cc36f01b0306d8c614b591b9d9dcd0a59f3
Domain0 Name              : root
Domain0 Boot HART         : 0
Domain0 HARTs             : 0*,1*,2*,3*,4*,5*,6*,7*
Domain0 Region00          : 0xf0018000-0xf001bfff M: (I,R,W) S/U: ()
Domain0 Region01          : 0xf0010000-0xf0017fff M: (I,R,W) S/U: ()
<<<<<<< HEAD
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
=======
Domain0 Region02          : 0x407c0000-0x407dffff M: (R,W) S/U: ()
Domain0 Region03          : 0x40780000-0x407bffff M: (R,X) S/U: ()
Domain0 Region04          : 0x00000000-0xffffffff M: (R,W,X) S/U: (R,W,X)
Domain0 Next Address      : 0x40000000
Domain0 Next Arg1         : 0x40770000
Domain0 Next Mode         : S-mode
Domain0 SysReset          : yes
Domain0 SysSuspend        : yes

Boot HART ID              : 0
Boot HART Domain          : root
Boot HART Priv Version    : unknown
Boot HART Base ISA        : rv32ima
>>>>>>> c1944cc36f01b0306d8c614b591b9d9dcd0a59f3
Boot HART ISA Extensions  : zicntr
Boot HART PMP Count       : 0
Boot HART PMP Granularity : 0
Boot HART PMP Address Bits: 0
Boot HART MHPM Count      : 0
Boot HART MIDELEG         : 0x00000222
Boot HART MEDELEG         : 0x0000b109
<<<<<<< HEAD
[    0.000000] Linux version 6.12.0 (jmfriedt@mn2s-benchaba11) (riscv32-buildroot-linux-gnu-gcc.br_6
=======
[    0.000000] Linux version 6.12.0 (jmfriedt@vivado) (riscv32-buildroot-linux-uclibc-gcc.br_real (Buildroot -g25a4a02-dirty) 14.4.0, GNU ld (GNU Binutils) 2.46.1) #1 Sat Dec 19 13:49:06 UTC 2026
>>>>>>> c1944cc36f01b0306d8c614b591b9d9dcd0a59f3
[    0.000000] Machine model: colognechip_gatemate_evb
[    0.000000] SBI specification v1.0 detected
[    0.000000] SBI implementation ID=0x1 Version=0x10003
[    0.000000] SBI TIME extension detected
[    0.000000] SBI IPI extension detected
<<<<<<< HEAD
...
[    0.083812] pid_max: default: 32768 minimum: 301
[    0.153065] Mount-cache hash table entries: 1024 (order: 0, 4096 bytes, linear)
[    0.174622] Mountpoint-cache hash table entries: 1024 (order: 0, 4096 bytes, linear)
```
after updating the ``boot.json`` in the first SD card partition, but then reboots, hinting
at a memory access issue.
=======
[    0.000000] SBI RFENCE extension detected
[    0.000000] earlycon: liteuart0 at I/O port 0x0 (options '')
[    0.000000] Malformed early option 'console'
[    0.000000] earlycon: liteuart0 at MMIO 0xf0001000 (options '')
[    0.000000] printk: legacy bootconsole [liteuart0] enabled
[    0.000000] OF: reserved mem: OVERLAP DETECTED!
[    0.000000] mmode_resv1@40780000 (0x40780000--0x407c0000) overlaps with opensbi@40780000 (0x40780000--0x40800000)
[    0.000000] OF: reserved mem: OVERLAP DETECTED!
[    0.000000] opensbi@40780000 (0x40780000--0x40800000) overlaps with mmode_resv0@407c0000 (0x407c0000--0x407e0000)
[    0.000000] OF: reserved mem: 0x40780000..0x407bffff (256 KiB) nomap non-reusable mmode_resv1@40780000
[    0.000000] OF: reserved mem: 0x40780000..0x407fffff (512 KiB) map non-reusable opensbi@40780000
[    0.000000] OF: reserved mem: 0x407c0000..0x407dffff (128 KiB) nomap non-reusable mmode_resv0@407c0000
[    0.000000] Zone ranges:
[    0.000000]   Normal   [mem 0x0000000040000000-0x00000000407fffff]
[    0.000000] Movable zone start for each node
[    0.000000] Early memory node ranges
[    0.000000]   node   0: [mem 0x0000000040000000-0x000000004077ffff]
[    0.000000]   node   0: [mem 0x0000000040780000-0x00000000407dffff]
[    0.000000]   node   0: [mem 0x00000000407e0000-0x00000000407fffff]
[    0.000000] Initmem setup node 0 [mem 0x0000000040000000-0x00000000407fffff]
[    0.000000] riscv: base ISA extensions aim
[    0.000000] riscv: ELF capabilities aim
[    0.000000] Kernel command line: console=liteuart earlycon=liteuart,0xf0001000 rootwait root=/dev/mmcblk0p2
[    0.000000] Dentry cache hash table entries: 1024 (order: 0, 4096 bytes, linear)
[    0.000000] Inode-cache hash table entries: 1024 (order: 0, 4096 bytes, linear)
[    0.000000] Built 1 zonelists, mobility grouping off.  Total pages: 2048
[    0.000000] mem auto-init: stack:all(zero), heap alloc:off, heap free:off
[    0.000000] SLUB: HWalign=64, Order=0-1, MinObjects=0, CPUs=1, Nodes=1
[    0.000000] NR_IRQS: 64, nr_irqs: 64, preallocated irqs: 0
[    0.000000] riscv-intc: 32 local interrupts mapped
[    0.000000] clocksource: riscv_clocksource: mask: 0xffffffffffffffff max_cycles: 0x7350b8823, max_idle_ns: 881590405314 ns
[    0.000570] sched_clock: 64 bits at 16MHz, resolution 64ns, wraps every 4398046511072ns
[    0.036999] Calibrating delay loop (skipped), value calculated using timer frequency.. 31.25 BogoMIPS (lpj=156250)
[    0.067327] pid_max: default: 4096 minimum: 301
[    0.099162] Mount-cache hash table entries: 1024 (order: 0, 4096 bytes, linear)
[    0.125496] Mountpoint-cache hash table entries: 1024 (order: 0, 4096 bytes, linear)
[    0.676416] ASID allocator using 9 bits (512 entries)
[    0.791624] Memory: 5312K/8192K available (1522K kernel code, 132K rwdata, 176K rodata, 121K init, 65K bss, 2672K reserved, 0K cma-reserved)
[    0.967014] devtmpfs: initialized
[    1.967670] clocksource: jiffies: mask: 0xffffffff max_cycles: 0xffffffff, max_idle_ns: 19112604462750000 ns
[    1.998793] futex hash table entries: 16 (order: -5, 192 bytes, linear)
[    4.011705] cpu0: Ratio of byte access time to unaligned word access is 0.01, unaligned accesses are slow
[    4.431384] platform soc: Fixed dependency cycle(s) with /soc/interrupt-controller@f0c00000
[    4.770167] platform soc: Fixed dependency cycle(s) with /soc/interrupt-controller@f0c00000
[    6.005987] clocksource: Switched to clocksource riscv_clocksource
[    7.723079] workingset: timestamp_bits=30 max_order=11 bucket_order=0
[   16.301279] riscv-plic: interrupt-controller@f0c00000: mapped 32 interrupts with 1 handlers for 2 contexts.
[   16.830167] LiteX SoC Controller driver initialized
[   17.452512] f0001000.serial: ttyLXU0 at MMIO 0x0 (irq = 1, base_baud = 0) is a liteuart
[   17.521399] printk: legacy console [liteuart0] enabled
[   17.521399] printk: legacy console [liteuart0] enabled
[   17.560308] printk: legacy bootconsole [liteuart0] disabled
[   17.560308] printk: legacy bootconsole [liteuart0] disabled
[   19.803488] litex-mmc f0003000.mmc: LiteX MMC controller initialized.
[   20.091384] clk: Disabling unused clocks
[   20.272763] Waiting for root device /dev/mmcblk0p2...
[   20.401780] mmc0: new SDHC card at address b368
[   20.804575] mmcblk0: mmc0:b368 USD   7.46 GiB
[   21.642756]  mmcblk0: p1 p2 p3
[   22.695109] VFS: Mounted root (ext2 filesystem) readonly on device 179:2.
[   22.892017] devtmpfs: mounted
[   22.975048] Freeing unused kernel image (initmem) memory: 120K
[   23.002596] Kernel memory protection not selected by kernel config.
[   23.031778] Run /sbin/init as init process
[   46.722907] Adding 16380k swap on /dev/mmcblk0p3.  Priority:-2 extents:1 across:16380k SS
Seeding 256 bits without crediting
Saving 256 bits of non-creditable seed for next boot
Starting crond: OK
Jan  1 00:01:04 crond[41]: crond (busybox 1.38.0) started, log level 8


Linux on GateMate (VexRiscv, 8 MB)
gatemate login: root
Jan  1 00:01:11 login[42]: root login on 'console'
# uname -a
Linux gatemate 6.12.0 #1 Sat Dec 19 13:49:06 UTC 2026 riscv32 GNU/Linux
# ls /
bin           lib           media         root          tmp
crond.reboot  lib32         mnt           run           usr
dev           linuxrc       opt           sbin          var
etc           lost+found    proc          sys
```
>>>>>>> c1944cc36f01b0306d8c614b591b9d9dcd0a59f3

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
