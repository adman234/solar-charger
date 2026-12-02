# solar-charger

10 W solar panel (18 V Vmp / 22 V Voc) → 3S2P 18650 pack → USB-C PD in/out (up to 20 V) + USB-A 5 V.

## Status: Rev A schematic scaffold (not validated in KiCad yet)

`tools/generate.py` writes the whole KiCad 8 project. Edit the circuit tables in that file and re-run
`python tools/generate.py`, or open the `.kicad_sch` files in KiCad and edit by hand (then stop using the generator).

**Read before trusting it:**
- The generator was run without KiCad installed. The files are paren-balanced and every net is used at least
  twice, but they have **not been opened in KiCad**. Open the project, run *Tools → Update Symbols from Library* if
  asked, and run ERC.
- IC symbols (BQ24650, BQ77915, IP2368, TPS62933, TPS2553) are **functional placeholders**: the pin *names* are the
  intended connections, the pin *numbers* are sequential and wrong. Replace with the real KiCad/vendor symbols and
  re-check every connection against the datasheet.
- Component values come from the TI/Injoinic formulas as I remember them. Everything marked TBD or in a sheet note
  must be checked (R12 BAT_NUM, R43 ILIM, BQ24650 sense/feedback, BQ77915 options).
- The IP2368 sheet is the **interface only**. Its buck-boost power stage must be copied from the datasheet reference
  schematic.
- Footprints left blank are parts I did not want to guess (ICs, USB receptacles, inductors).

## Architecture

```
Solar → J1 → F1 → Q1 (rev-polarity) → TVS D1 → PV_IN
PV_IN → BQ24650 MPPT buck (12.6 V float, NTC on J2) → VBAT
Cells (3S2P) → BQ77915 + low-side CHG/DSG FETs → GND      (BMS)
CELL3 → F2 → master switch (J3) → VBAT
VBAT ↔ IP2368 ↔ USB-C (PD in/out)
VBAT → TPS62933 5 V → TPS2553 → USB-A (+ D+/D- Apple divider)
```

### Master switch
J3 breaks the pack positive to *everything* (charger, PD, USB). With it off, nothing drains the pack except the BMS
(µA), which stays on the cell side and keeps protecting. Wire a ≥10 A DC SPST rocker to the screw terminal.
Solar will not charge while it is off.

### Pack
B1–B6 are 18650 THT holders. Pairs (B1‖B2), (B3‖B4), (B5‖B6) in series. Nets: BAT_NEG, CELL1, CELL2, CELL3.
Use matched cells, wide traces on the cell taps, and check the holder footprint (`BatteryHolder_MPD_BH-18650-PC2`)
against the holders you actually have.

### Sheets
| File | Contents |
|---|---|
| `01_solar_input` | Screw terminal, PTC fuse, P-FET reverse protection, SMBJ24A, bulk caps |
| `02_mppt_charger` | BQ24650, MPPT divider (18 V), 12.6 V feedback, TS/NTC (JST), status LEDs |
| `03_battery_bms` | 6 cells, BQ77915, CHG/DSG FETs, sense R, pack fuse, master switch terminal, pack NTC |
| `04_usbc_pd` | USB-C, SMBJ24A, IP2368 interface, gauge LEDs, KEY button |
| `05_usba_5v` | TPS62933 5 V buck, TPS2553 limit, USB-A, D+/D- divider, power LED |

`docs/BOM.csv` lists every part, value, footprint and note.

## Next steps
1. Open in KiCad 8, fix symbols/pinouts, run ERC.
2. Complete the IP2368 power stage from its datasheet.
3. Assign missing footprints, then lay out the PCB (`solar-charger.kicad_pcb` is an empty 2-layer board).
