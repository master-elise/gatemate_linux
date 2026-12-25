# Custom SIMD adder for the Gatemate RISC-V softcore

## Synthesize the gateware

```
cd $HOME/litex/linux-on-litex-vexriscv
export PATH="$HOME/oss-cad-suite/bin:$PATH"
python3 make.py --board=colognechip_gatemate_evb --cpu-count=1 --rootfs mmcblk0p2 --build
```

## Simulate with Verilator

```
cd $HOME/litex/linux-on-litex-vexriscv
python3 sim.py --with-simd
```
stop (ESC) after the bootloader was started but before loading OpenSBI.

## Unit test

No wishbone interconnect at ``0x80000000``, only the SIMD adder block:
```
python3 ./test_simd_adder.py
```
