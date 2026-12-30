# Custom SIMD adder for the Gatemate RISC-V softcore

Tested with Buildroot 2026.11 (latest stable release as of December 2026).

Memory map:

<img src="registers.png">

## Synthesize the gateware

```
cd $HOME/litex/linux-on-litex-vexriscv
export PATH="$HOME/oss-cad-suite/bin:$PATH"
python3 make.py --board=colognechip_gatemate_evb --cpu-count=1 --rootfs mmcblk0p2 --build
```

## Simulate with Verilator

Assuming a <a href="https://github.com/enjoy-digital/litex/wiki/Installation">functional LiteX install</a> is available:
```
cd $HOME/litex/linux-on-litex-vexriscv
python3 sim.py --with-simd
```
stop (ESC) after the bootloader was started but before loading OpenSBI to access the command
line interface of the bootloader, providing ``mem_read`` and ``mem_write``.

## Fast boot with simplified /init

Either
```
cp init linux-on-litex-vexriscv/buildroot/board/litex_vexriscv/rootfs_overlay/init
chmod +x linux-on-litex-vexriscv/buildroot/board/litex_vexriscv/rootfs_overlay/init
```
before ``make`` in ``buildroot-2026.11`` to rebuild the rootfs with the simplified ``/init``,
or copy this ``init`` into ``buildroot-2026.11/output/target/init`` to overwrite the default
init script provided by Buildroot, and make to regenerate the root filesystem.

## Simulate with Verilator: running GNU/Linux

```
python3 sim.py --with-simd --skip-bios-boot-menu
```

## Unit test

No wishbone interconnect at ``0x80000000``, only the SIMD adder block:
```
python3 ./test_simd_adder.py
```
