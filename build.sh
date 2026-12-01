#!/bin/sh
# Rebuild everything from design.py
set -e
cd "$(dirname "$0")"
python3 gen_lib.py
python3 gen_sch.py
python3 gen_pcb.py
cp kicad/trx.kicad_pcb kicad/trx_placed.kicad_pcb
cp kicad/trx.kicad_pro kicad/trx_placed.kicad_pro
python3 fix_rules.py kicad/trx_placed.kicad_pcb
python3 rf_route.py
python3 fix_rules.py kicad/trx.kicad_pcb
python3 finish.py
# rename PCB nets to the schematic's names (local nets are named per sheet)
python3 sync_pcb_nets.py kicad/trx.kicad_pcb kicad/trx_placed.kicad_pcb
# connectivity check: schematic netlist == design.py
kicad-cli sch export netlist --format kicadxml -o /tmp/trx_net.xml kicad/trx.kicad_sch
python3 check_netlist.py /tmp/trx_net.xml
