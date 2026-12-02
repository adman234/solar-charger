#!/usr/bin/env python3
"""Generates the KiCad 8 project for the solar-charger board.

Run from the repo root:  python tools/generate.py
Writes: *.kicad_pro, *.kicad_sch (root + 5 sheets), *.kicad_pcb (empty),
        lib/solar-charger.kicad_sym, sym-lib-table, docs/BOM.csv

Every connection is made with global net labels placed on pin end-points, so
the circuit is defined purely by the NETS tables below.  IC symbols are
FUNCTIONAL PLACEHOLDERS: pin names are right, pin NUMBERS are sequential and
must be replaced with the real datasheet pinout before layout.
"""
import csv
import os
import re
import uuid
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJECT = "solar-charger"
NS = uuid.UUID("5c0a1a2e-0000-4000-8000-5011a2c4a2e0")
FONT = "(effects (font (size 1.27 1.27)))"
FONT_HIDE = "(effects (font (size 1.27 1.27)) hide)"


def uid(*key):
    return str(uuid.uuid5(NS, "/".join(map(str, key))))


def g(v):
    """snap to 2.54 grid"""
    return round(round(v / 2.54) * 2.54, 2)


def f(v):
    s = ("%.2f" % v).rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


# --------------------------------------------------------------------------
# symbols
# --------------------------------------------------------------------------
STROKE = "(stroke (width 0.254) (type default))"
NOFILL = "(fill (type none))"
BG = "(fill (type background))"


def poly(pts, fill=NOFILL):
    p = " ".join("(xy %s %s)" % (f(x), f(y)) for x, y in pts)
    return "(polyline (pts %s) %s %s)" % (p, STROKE, fill)


TWO_PIN = {
    # name: (prefix, graphics, (top pin name, bottom pin name))
    "R": ("R", ["(rectangle (start -1.016 -2.54) (end 1.016 2.54) %s %s)" % (STROKE, NOFILL)], ("1", "2")),
    "L": ("L", ["(rectangle (start -1.016 -2.54) (end 1.016 2.54) %s %s)" % (STROKE, BG)], ("1", "2")),
    "F": ("F", ["(rectangle (start -1.016 -2.54) (end 1.016 2.54) %s %s)" % (STROKE, NOFILL),
                poly([(0, 2.54), (0, -2.54)])], ("1", "2")),
    "SW": ("SW", ["(circle (center 0 1.27) (radius 0.254) %s %s)" % (STROKE, NOFILL),
                  poly([(0, -1.27), (1.27, 1.0)]), poly([(0, 2.54), (0, 1.52)]),
                  poly([(0, -1.27), (0, -2.54)])], ("1", "2")),
    "C": ("C", [poly([(-2.032, 0.762), (2.032, 0.762)]), poly([(-2.032, -0.762), (2.032, -0.762)]),
                poly([(0, 2.54), (0, 0.762)]), poly([(0, -0.762), (0, -2.54)])], ("1", "2")),
    # diode: nets are (anode, cathode); pin 2 = A (top), pin 1 = K (bottom)
    "D": ("D", [poly([(-1.27, 1.27), (1.27, 1.27), (0, -1.27), (-1.27, 1.27)], BG),
                poly([(-1.27, -1.27), (1.27, -1.27)]),
                poly([(0, 2.54), (0, 1.27)]), poly([(0, -1.27), (0, -2.54)])], ("2", "1")),
    # cell: nets are (+, -)
    "BT": ("BT", [poly([(-1.778, 0.762), (1.778, 0.762)]), poly([(-0.762, -0.762), (0.762, -0.762)]),
                  poly([(0, 2.54), (0, 0.762)]), poly([(0, -0.762), (0, -2.54)])], ("1", "2")),
}

# generic IC / connector boxes: name -> (prefix, left pins, right pins)  pins = (number, name)
BOX = {
    "TB2": ("J", [("1", "1"), ("2", "2")], []),
    "JST2": ("J", [("1", "1"), ("2", "2")], []),
    "Q_NMOS": ("Q", [("1", "G")], [("3", "D"), ("2", "S")]),          # SOT-23 numbering
    "Q_PMOS": ("Q", [("1", "G")], [("3", "D"), ("2", "S")]),
    "Q_NMOS_DPAK": ("Q", [("1", "G")], [("2", "D"), ("3", "S")]),     # TO-252 numbering
    "BQ24650": ("U", [("1", "VCC"), ("2", "CE"), ("3", "TS"), ("4", "MPPSET"), ("5", "VFB"), ("6", "SRP"), ("7", "SRN")],
                [("8", "STAT1"), ("9", "STAT2"), ("10", "VREF"), ("11", "REGN"), ("12", "BTST"), ("13", "HIDRV"),
                 ("14", "PH"), ("15", "LODRV"), ("16", "GND")]),
    "BQ77915": ("U", [("1", "VDD"), ("2", "VC5"), ("3", "VC4"), ("4", "VC3"), ("5", "VC2"), ("6", "VC1"), ("7", "VC0")],
                [("8", "CHG"), ("9", "DSG"), ("10", "SRP"), ("11", "SRN"), ("12", "VSS")]),
    "IP2368": ("U", [("1", "VBUS"), ("2", "CC1"), ("3", "CC2"), ("4", "DP"), ("5", "DM"), ("6", "BAT_NUM"), ("7", "NTC"), ("8", "KEY")],
               [("9", "VBAT"), ("10", "LED1"), ("11", "LED2"), ("12", "LED3"), ("13", "LED4"), ("14", "GND")]),
    "USB_C": ("J", [("1", "VBUS"), ("2", "CC1"), ("3", "CC2")], [("4", "GND"), ("5", "SHIELD")]),
    "USB_A": ("J", [("1", "VBUS"), ("2", "D-"), ("3", "D+")], [("4", "GND"), ("5", "SHIELD")]),
    "TPS62933": ("U", [("1", "VIN"), ("2", "EN"), ("3", "SS"), ("4", "MODE")],
                 [("5", "SW"), ("6", "BOOT"), ("7", "FB"), ("8", "GND")]),
    "TPS2553": ("U", [("1", "IN"), ("2", "EN"), ("3", "ILIM")], [("4", "OUT"), ("5", "FAULT"), ("6", "GND")]),
}


def two_pin_lib(name):
    prefix, gfx, (top, bot) = TWO_PIN[name]
    pins = ("(pin passive line (at 0 3.81 270) (length 1.27) (name \"%s\" %s) (number \"%s\" %s))\n"
            "(pin passive line (at 0 -3.81 90) (length 1.27) (name \"%s\" %s) (number \"%s\" %s))"
            % (top, FONT, top, FONT, bot, FONT, bot, FONT))
    return _lib(name, prefix, "\n".join(gfx), pins, hide_names=True)


def box_geom(name):
    prefix, left, right = BOX[name]
    rows = max(len(left), len(right), 1)
    H = 2 * -(-(rows + 1) // 2) * 2.54
    lw = max([len(n) for _, n in left] + [0])
    rw = max([len(n) for _, n in right] + [0])
    w = 5.08 * -(-((lw + rw) * 1.0 + 6) // 5.08)
    return prefix, left, right, H, w


def box_lib(name):
    prefix, left, right, H, w = box_geom(name)
    gfx = "(rectangle (start %s %s) (end %s %s) %s %s)" % (f(-w / 2), f(H / 2), f(w / 2), f(-H / 2), STROKE, BG)
    pins = []
    for i, (num, pn) in enumerate(left):
        y = H / 2 - 2.54 * (i + 1)
        pins.append("(pin passive line (at %s %s 0) (length 2.54) (name \"%s\" %s) (number \"%s\" %s))"
                    % (f(-(w / 2 + 2.54)), f(y), pn, FONT, num, FONT))
    for i, (num, pn) in enumerate(right):
        y = H / 2 - 2.54 * (i + 1)
        pins.append("(pin passive line (at %s %s 180) (length 2.54) (name \"%s\" %s) (number \"%s\" %s))"
                    % (f(w / 2 + 2.54), f(y), pn, FONT, num, FONT))
    return _lib(name, prefix, gfx, "\n".join(pins), hide_names=False)


def _lib(name, prefix, gfx, pins, hide_names):
    pn = "(pin_numbers hide) (pin_names (offset 0) hide)" if hide_names else "(pin_names (offset 1.016))"
    return ("(symbol \"%s\" %s (exclude_from_sim no) (in_bom yes) (on_board yes)\n"
            "(property \"Reference\" \"%s\" (at 0 0 0) %s)\n"
            "(property \"Value\" \"%s\" (at 0 0 0) %s)\n"
            "(property \"Footprint\" \"\" (at 0 0 0) %s)\n"
            "(property \"Datasheet\" \"~\" (at 0 0 0) %s)\n"
            "(property \"Description\" \"\" (at 0 0 0) %s)\n"
            "(symbol \"%s_0_1\" %s)\n"
            "(symbol \"%s_1_1\" %s))"
            % (name, pn, prefix, FONT, name, FONT, FONT_HIDE, FONT_HIDE, FONT_HIDE, name, gfx, name, pins))


def lib_text(name):
    return two_pin_lib(name) if name in TWO_PIN else box_lib(name)


# --------------------------------------------------------------------------
# circuit definition
# --------------------------------------------------------------------------
SHEETS = []   # (file, title, notes, [parts])
BOM = []


class Sheet:
    def __init__(self, fname, title, notes):
        self.fname, self.title, self.notes = fname, title, notes
        self.parts = []
        SHEETS.append(self)

    def two(self, ref, lib, value, fp, nets, note=""):
        self.parts.append(dict(ref=ref, lib=lib, value=value, fp=fp, nets=list(nets), note=note))

    def box(self, ref, lib, value, fp, nets, note=""):
        self.parts.append(dict(ref=ref, lib=lib, value=value, fp=fp, nets=dict(nets), note=note))


R0603 = "Resistor_SMD:R_0603_1608Metric"
C0603 = "Capacitor_SMD:C_0603_1608Metric"
C1206 = "Capacitor_SMD:C_1206_3216Metric"
LED = "LED_SMD:LED_0603_1608Metric"
SOT23 = "Package_TO_SOT_SMD:SOT-23"
DPAK = "Package_TO_SOT_SMD:TO-252-2"
SMB = "Diode_SMD:D_SMB"
SOD123 = "Diode_SMD:D_SOD-123"
TERM = "TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS-3-2-5.08_1x02_P5.08mm_Horizontal"
JST = "Connector_JST:JST_PH_B2B-PH-K_1x02_P2.00mm_Vertical"
VERIFY = "VERIFY pinout/footprint against datasheet"

# ---- 1. solar input --------------------------------------------------------
s1 = Sheet("01_solar_input.kicad_sch", "Solar input: terminals, fuse, reverse protection, TVS",
           "Panel 18V Vmp / 22V Voc / 10W (about 0.6A).  PV- is system GND.\n"
           "Order: screw terminal -> PTC fuse -> P-FET reverse-polarity switch -> TVS + bulk caps -> PV_IN.\n"
           "Q1 conducts only when polarity is correct; D2 clamps Vgs to 10V (Voc is 22V).  TVS sits AFTER Q1\n"
           "so a reversed panel is blocked by Q1 instead of being shorted through the TVS.")
s1.box("J1", "TB2", "SOLAR IN (5.08mm screw terminal)", TERM, {"1": "PV_RAW", "2": "GND"},
       "Use 7.62mm pitch if you want bigger terminals")
s1.two("F1", "F", "PTC 1.1A hold / 2.2A trip", "Fuse:Fuse_1812_4532Metric", ("PV_RAW", "PV_FUSED"))
s1.box("Q1", "Q_PMOS", "AO3401A (-30V P-FET)", SOT23, {"G": "PV_G", "D": "PV_FUSED", "S": "PV_IN"})
s1.two("R1", "R", "100k", R0603, ("PV_G", "GND"))
s1.two("D2", "D", "BZT52C10 (10V zener)", SOD123, ("PV_G", "PV_IN"))
s1.two("D1", "D", "SMBJ24A (TVS)", SMB, ("GND", "PV_IN"))
s1.two("C1", "C", "10uF 35V", C1206, ("PV_IN", "GND"))
s1.two("C2", "C", "10uF 35V", C1206, ("PV_IN", "GND"))
s1.two("C3", "C", "100nF 50V", C0603, ("PV_IN", "GND"))

# ---- 2. MPPT charger --------------------------------------------------------
s2 = Sheet("02_mppt_charger.kicad_sch", "BQ24650 MPPT charger (3S Li-ion, 12.6V float)",
           "Synchronous buck, input-voltage regulation = MPPT.  Values below are from the TI reference-design formulas;\n"
           "CHECK every one against the BQ24650 datasheet before ordering.\n"
           "MPPT: VMPP = 1.2V x (1 + R2/R3) = 1.2 x (1 + 1.40M/100k) = 18.0V (panel Vmp).\n"
           "Float: VBAT = 2.1V x (1 + R4/R5) = 2.1 x (1 + 499k/100k) = 12.58V (3 x 4.19V).\n"
           "Charge current: 40mV / RSNS(20mohm) = 2A max (panel only supplies ~0.5A, so it just follows the panel).\n"
           "TS: 10k NTC (103AT) on J2 with the 5.23k/30.1k network; board still works with J2 empty.\n"
           "D5: bootstrap diode from REGN to BTST - delete if the IC has it built in.")
s2.box("U1", "BQ24650", "BQ24650", "Package_DFN_QFN:QFN-16-1EP_3x3mm_P0.5mm_EP1.7x1.7mm",
       {"VCC": "PV_IN", "CE": "CE", "TS": "TS", "MPPSET": "MPPSET", "VFB": "VFB", "SRP": "CHG_SRP", "SRN": "VBAT",
        "STAT1": "STAT1", "STAT2": "STAT2", "VREF": "VREF", "REGN": "REGN", "BTST": "BTST", "HIDRV": "HIDRV",
        "PH": "PH", "LODRV": "LODRV", "GND": "GND"}, VERIFY + " (pin numbers are placeholders)")
s2.box("Q2", "Q_NMOS", "AO3400A (high side)", SOT23, {"G": "HIDRV", "D": "PV_IN", "S": "PH"})
s2.box("Q3", "Q_NMOS", "AO3400A (low side)", SOT23, {"G": "LODRV", "D": "PH", "S": "GND"})
s2.two("L1", "L", "10uH >=3A sat", "", ("PH", "CHG_SRP"), "pick footprint with the inductor you buy")
s2.two("RSNS", "R", "20mohm 1% 1W", "Resistor_SMD:R_2512_6332Metric", ("CHG_SRP", "VBAT"))
s2.two("C4", "C", "10uF 35V", C1206, ("PV_IN", "GND"))
s2.two("C5", "C", "10uF 35V", C1206, ("PV_IN", "GND"))
s2.two("C6", "C", "22uF 16V", C1206, ("VBAT", "GND"))
s2.two("C7", "C", "22uF 16V", C1206, ("VBAT", "GND"))
s2.two("C8", "C", "1uF", C0603, ("VREF", "GND"))
s2.two("C9", "C", "1uF 16V", C0603, ("REGN", "GND"))
s2.two("C10", "C", "47nF", C0603, ("BTST", "PH"))
s2.two("D5", "D", "Schottky (B0520)", SOD123, ("REGN", "BTST"))
s2.two("R2", "R", "1.40M 1%", R0603, ("PV_IN", "MPPSET"))
s2.two("R3", "R", "100k 1%", R0603, ("MPPSET", "GND"))
s2.two("C11", "C", "100nF", C0603, ("MPPSET", "GND"))
s2.two("R4", "R", "499k 0.1%", R0603, ("VBAT", "VFB"))
s2.two("R5", "R", "100k 0.1%", R0603, ("VFB", "GND"))
s2.two("R6", "R", "5.23k 1%", R0603, ("VREF", "TS"))
s2.two("R7", "R", "30.1k 1%", R0603, ("TS", "GND"))
s2.box("J2", "JST2", "NTC 10k (wire, near cells)", JST, {"1": "TS", "2": "GND"})
s2.two("R10", "R", "100k", R0603, ("VREF", "CE"))
s2.two("R8", "R", "1k", R0603, ("VREF", "STAT1_A"))
s2.two("D3", "D", "LED green (STAT1)", LED, ("STAT1_A", "STAT1"))
s2.two("R9", "R", "1k", R0603, ("VREF", "STAT2_A"))
s2.two("D4", "D", "LED red (STAT2)", LED, ("STAT2_A", "STAT2"))

# ---- 3. battery + BMS --------------------------------------------------------
s3 = Sheet("03_battery_bms.kicad_sch", "3S2P 18650 pack, BQ77915 protection, fuse, master switch",
           "6 x 18650 THT holders: B1/B2, B3/B4, B5/B6 are the three parallel pairs; pairs are in series.\n"
           "Cell taps: BAT_NEG(0V)  CELL1(4.2V)  CELL2(8.4V)  CELL3(12.6V).  Use wide traces on CELL1-3 and BAT_NEG.\n"
           "BMS is LOW-SIDE: BAT_NEG -> RSNS -> Q4 (discharge FET) -> Q5 (charge FET) -> GND.  GND is the system ground\n"
           "(solar PV-, charger, PD, USB).  Pack positive goes pack -> F2 -> master switch (J3) -> VBAT rail.\n"
           "MASTER SWITCH (J3) opens the pack positive to EVERYTHING (charger, PD, USB) = hard off for storage.\n"
           "The BMS stays powered from the cells (uA) and keeps protecting.  Use a >=10A DC rated SPST rocker.\n"
           "BQ77915: unused VC4/VC5 shorted to VC3 for 3S (check datasheet table).  Set OV/UV/OC options per datasheet.\n"
           "Q4/Q5: 30V, >=30A, Rds(on) <8mohm (e.g. AOD4184 style).  Balancing: see BQ77915 datasheet for the cell-balance option.")
cells = [("B1", "CELL1", "BAT_NEG"), ("B2", "CELL1", "BAT_NEG"), ("B3", "CELL2", "CELL1"),
         ("B4", "CELL2", "CELL1"), ("B5", "CELL3", "CELL2"), ("B6", "CELL3", "CELL2")]
for ref, plus, minus in cells:
    s3.two(ref, "BT", "18650 3.7V", "Battery:BatteryHolder_MPD_BH-18650-PC2", (plus, minus),
           "confirm footprint matches your holder")
s3.box("U2", "BQ77915", "BQ77915", "", {"VDD": "BMS_VDD", "VC5": "VC3", "VC4": "VC3", "VC3": "VC3", "VC2": "VC2",
                                         "VC1": "VC1", "VC0": "VC0", "CHG": "CHG_G", "DSG": "DSG_G",
                                         "SRP": "SNS_BOT", "SRN": "BAT_NEG", "VSS": "BAT_NEG"},
       VERIFY + " (pin numbers are placeholders)")
for n, (net, tap) in enumerate([("VC3", "CELL3"), ("VC2", "CELL2"), ("VC1", "CELL1"), ("VC0", "BAT_NEG")]):
    s3.two("R%d" % (20 + n), "R", "100R", R0603, (tap, net))
for n, (a, b) in enumerate([("VC3", "VC2"), ("VC2", "VC1"), ("VC1", "VC0")]):
    s3.two("C%d" % (20 + n), "C", "100nF", C0603, (a, b))
s3.two("R24", "R", "100R", R0603, ("CELL3", "BMS_VDD"))
s3.two("C23", "C", "1uF", C0603, ("BMS_VDD", "BAT_NEG"))
s3.two("RS2", "R", "5mohm 1% 2W (sense)", "Resistor_SMD:R_2512_6332Metric", ("BAT_NEG", "SNS_BOT"))
s3.box("Q4", "Q_NMOS_DPAK", "N-FET 30V 30A (DSG)", DPAK, {"G": "DSG_G", "D": "FET_MID", "S": "SNS_BOT"})
s3.box("Q5", "Q_NMOS_DPAK", "N-FET 30V 30A (CHG)", DPAK, {"G": "CHG_G", "D": "FET_MID", "S": "GND"})
s3.two("R25", "R", "10k", R0603, ("DSG_G", "SNS_BOT"))
s3.two("R26", "R", "10k", R0603, ("CHG_G", "GND"))
s3.two("F2", "F", "10A fuse (blade/SMD)", "Fuse:Fuse_2920_7451Metric", ("CELL3", "PACK_F"),
       "swap footprint for a blade-fuse holder if preferred")
s3.box("J3", "TB2", "MASTER SWITCH (SPST >=10A DC)", TERM, {"1": "PACK_F", "2": "VBAT"})
s3.box("J4", "JST2", "pack NTC (optional, to PD IC)", JST, {"1": "PD_NTC", "2": "GND"})

# ---- 4. USB-C PD ---------------------------------------------------------------
s4 = Sheet("04_usbc_pd.kicad_sch", "USB-C PD in/out (IP2368), up to 20V",
           "IP2368 = bidirectional PD 100W: charges the pack from a PD source AND sources 5/9/12/15/20V to a device.\n"
           "3S is selected with the BAT_NUM resistor (R12) - value from the datasheet table.\n"
           "THIS SHEET IS THE INTERFACE ONLY.  The buck-boost power stage (inductor, power FETs, sense resistor, VBUS\n"
           "FETs, bootstrap/decoupling) must be copied from the IP2368 datasheet reference schematic; it is NOT drawn here.\n"
           "20V is supported by the chip; at 20V/3A (60W) the pack sees ~5.5A, fine for 3S2P of decent cells.\n"
           "Pack charge target must match the solar charger: 12.6V.  Both may charge at the same time.\n"
           "LED1-4 = battery gauge.  KEY = tactile button (wake / show charge).  Fit R13 only if J4 NTC is not used.")
s4.box("J5", "USB_C", "USB-C receptacle (16-pin)", "", {"VBUS": "USBC_VBUS", "CC1": "CC1", "CC2": "CC2",
                                                         "GND": "GND", "SHIELD": "GND"}, "choose footprint to match part")
s4.two("D6", "D", "SMBJ24A (TVS)", SMB, ("GND", "USBC_VBUS"))
s4.box("U3", "IP2368", "IP2368", "", {"VBUS": "USBC_VBUS", "CC1": "CC1", "CC2": "CC2", "BAT_NUM": "BAT_NUM",
                                       "NTC": "PD_NTC", "KEY": "KEY", "VBAT": "VBAT", "LED1": "LED1", "LED2": "LED2",
                                       "LED3": "LED3", "LED4": "LED4", "GND": "GND"},
       VERIFY + " (pin numbers are placeholders; power-stage pins missing)")
s4.two("R12", "R", "TBD: 3S value per datasheet", R0603, ("BAT_NUM", "GND"))
s4.two("R13", "R", "10k (only if no NTC)", R0603, ("PD_NTC", "GND"))
for n in range(1, 5):
    s4.two("R%d" % (30 + n), "R", "1k", R0603, ("LED%d" % n, "LED%d_A" % n))
    s4.two("D%d" % (20 + n), "D", "LED", LED, ("LED%d_A" % n, "GND"))
s4.two("SW1", "SW", "KEY button", "", ("KEY", "GND"), "tactile SMD switch")
s4.two("C30", "C", "100uF 25V", "Capacitor_SMD:CP_Elec_6.3x7.7", ("USBC_VBUS", "GND"))
s4.two("C31", "C", "22uF 25V", C1206, ("VBAT", "GND"))
s4.two("C32", "C", "22uF 25V", C1206, ("VBAT", "GND"))

# ---- 5. USB-A 5V ------------------------------------------------------------------
s5 = Sheet("05_usba_5v.kicad_sch", "5V 3A buck (TPS62933), TPS2553 current limit, USB-A + charge-detect divider",
           "VBAT (9-12.6V under load) -> TPS62933 buck -> 5.0V rail -> TPS2553 switch (limit set by R_ILIM) -> USB-A.\n"
           "5V: VOUT = 0.8V x (1 + 52.3k/10k) = 4.98V.   Coil 4.7uH, >=4.5A saturation (check datasheet equation).\n"
           "R_ILIM: choose from the TPS2553 datasheet table for ~2.4A.  FAULT# is open-drain (pulled up).\n"
           "D+/D- dividers: 5V x 49.9k/(43.2k+49.9k) = 2.68V on both lines = Apple 2.4A signature.\n"
           "For plain BC1.2 (Android) fit R18 (0R, D+ shorted to D-) and delete R14-R17.  USB-C PD covers everything else.")
s5.box("U4", "TPS62933", "TPS62933", "", {"VIN": "VBAT", "EN": "BUCK_EN", "SS": "BUCK_SS", "MODE": "GND",
                                           "SW": "BUCK_SW", "BOOT": "BUCK_BST", "FB": "BUCK_FB", "GND": "GND"},
       VERIFY + " (pin numbers are placeholders)")
s5.two("R40", "R", "100k", R0603, ("VBAT", "BUCK_EN"))
s5.two("C40", "C", "10nF", C0603, ("BUCK_SS", "GND"))
s5.two("C41", "C", "100nF", C0603, ("BUCK_BST", "BUCK_SW"))
s5.two("L2", "L", "4.7uH >=4.5A sat", "", ("BUCK_SW", "V5_BUCK"), "pick footprint with the inductor you buy")
s5.two("C42", "C", "10uF 25V", C1206, ("VBAT", "GND"))
s5.two("C43", "C", "10uF 25V", C1206, ("VBAT", "GND"))
s5.two("C44", "C", "22uF 10V", C1206, ("V5_BUCK", "GND"))
s5.two("C45", "C", "22uF 10V", C1206, ("V5_BUCK", "GND"))
s5.two("R41", "R", "52.3k 1%", R0603, ("V5_BUCK", "BUCK_FB"))
s5.two("R42", "R", "10k 1%", R0603, ("BUCK_FB", "GND"))
s5.box("U5", "TPS2553", "TPS2553", "Package_TO_SOT_SMD:SOT-23-6",
       {"IN": "V5_BUCK", "EN": "V5_BUCK", "ILIM": "ILIM", "OUT": "V5_USB", "FAULT": "FAULT_N", "GND": "GND"},
       VERIFY + " (pin numbers are placeholders)")
s5.two("R43", "R", "TBD per datasheet (~2.4A)", R0603, ("ILIM", "GND"))
s5.two("R44", "R", "100k", R0603, ("V5_BUCK", "FAULT_N"))
s5.two("C46", "C", "10uF 16V", C1206, ("V5_BUCK", "GND"))
s5.two("C47", "C", "100uF 10V", "Capacitor_SMD:CP_Elec_6.3x7.7", ("V5_USB", "GND"))
s5.box("J6", "USB_A", "USB-A receptacle", "", {"VBUS": "V5_USB", "D-": "USB_DM", "D+": "USB_DP", "GND": "GND",
                                                "SHIELD": "GND"}, "choose footprint to match part")
s5.two("R14", "R", "43.2k 1%", R0603, ("V5_USB", "USB_DP"))
s5.two("R15", "R", "49.9k 1%", R0603, ("USB_DP", "GND"))
s5.two("R16", "R", "43.2k 1%", R0603, ("V5_USB", "USB_DM"))
s5.two("R17", "R", "49.9k 1%", R0603, ("USB_DM", "GND"))
s5.two("R18", "R", "0R DNP (BC1.2 short)", R0603, ("USB_DP", "USB_DM"))
s5.two("R19", "R", "1k", R0603, ("V5_USB", "PWR_LED_A"))
s5.two("D11", "D", "LED 5V present", LED, ("PWR_LED_A", "GND"))


# --------------------------------------------------------------------------
# emit schematic
# --------------------------------------------------------------------------
ROOT_UUID = uid("root")
PAGE_W = 540


def label(sheet, x, y, angle, net, k):
    just = {0: "left", 180: "right", 90: "left", 270: "right"}[angle]
    return ("(global_label \"%s\" (shape passive) (at %s %s %d) (fields_autoplaced yes) %s\n"
            "(uuid \"%s\")\n"
            "(property \"Intersheet References\" \"${INTERSHEET_REFS}\" (at 0 0 0) (effects (font (size 1.27 1.27)) hide)))"
            % (net, f(x), f(y), angle, "(effects (font (size 1.27 1.27)) (justify %s))" % just,
               uid(sheet.fname, "lbl", k)))


def emit_part(sheet, idx, p, cx, cy):
    lib = p["lib"]
    out = []
    path = "/%s/%s" % (ROOT_UUID, uid("sheet", sheet.fname))
    pins_xml = []
    if lib in TWO_PIN:
        top, bot = TWO_PIN[lib][2]
        top_net, bot_net = p["nets"]
        for (pn, net, py, ang) in ((top, top_net, 3.81, 90), (bot, bot_net, -3.81, 270)):
            pins_xml.append('(pin "%s" (uuid "%s"))' % (pn, uid(sheet.fname, p["ref"], pn)))
            out.append(label(sheet, cx, cy - py, ang, net, "%s.%s" % (p["ref"], pn)))
        refpos = (cx + 3.2, cy - 1.5)
        valpos = (cx + 3.2, cy + 1.5)
        just = "(justify left)"
    else:
        prefix, left, right, H, w = box_geom(lib)
        for i, (num, pn) in enumerate(left):
            y = H / 2 - 2.54 * (i + 1)
            net = p["nets"].get(pn)
            pins_xml.append('(pin "%s" (uuid "%s"))' % (num, uid(sheet.fname, p["ref"], num)))
            if net:
                out.append(label(sheet, cx - (w / 2 + 2.54), cy - y, 180, net, "%s.%s" % (p["ref"], num)))
        for i, (num, pn) in enumerate(right):
            y = H / 2 - 2.54 * (i + 1)
            net = p["nets"].get(pn)
            pins_xml.append('(pin "%s" (uuid "%s"))' % (num, uid(sheet.fname, p["ref"], num)))
            if net:
                out.append(label(sheet, cx + (w / 2 + 2.54), cy - y, 0, net, "%s.%s" % (p["ref"], num)))
        refpos = (cx - w / 2, cy - H / 2 - 3.5)
        valpos = (cx - w / 2, cy - H / 2 - 1.5)
        just = "(justify left)"
    sym = ('(symbol (lib_id "%s:%s") (at %s %s 0) (unit 1) (exclude_from_sim no) (in_bom yes) (on_board yes) (dnp no)\n'
           '(uuid "%s")\n'
           '(property "Reference" "%s" (at %s %s 0) (effects (font (size 1.27 1.27)) %s))\n'
           '(property "Value" "%s" (at %s %s 0) (effects (font (size 1.27 1.27)) %s))\n'
           '(property "Footprint" "%s" (at %s %s 0) %s)\n'
           '(property "Datasheet" "~" (at %s %s 0) %s)\n'
           '%s\n'
           '(instances (project "%s" (path "%s" (reference "%s") (unit 1)))))'
           % (PROJECT, lib, f(cx), f(cy), uid(sheet.fname, p["ref"]), p["ref"], f(refpos[0]), f(refpos[1]), just,
              p["value"].replace('"', "'"), f(valpos[0]), f(valpos[1]), just,
              p["fp"], f(cx), f(cy), FONT_HIDE, f(cx), f(cy), FONT_HIDE, "\n".join(pins_xml),
              PROJECT, path, p["ref"]))
    return sym, out


def cell_size(p):
    if p["lib"] in TWO_PIN:
        return 38.1, 48.26
    prefix, left, right, H, w = box_geom(p["lib"])
    lab = max([len(str(n)) for n in p["nets"].values()] + [4]) * 1.5
    return w + 2 * (2.54 + lab) + 4, H + 14


def build_sheet(sheet, page):
    used = []
    body = []
    x, y, rowh = 25.4, 70.0, 0
    # notes
    notes = sheet.notes.replace("\\", "\\\\").replace('"', "'").replace("\n", "\\n")
    body.append('(text "%s" (exclude_from_sim no) (at 25.4 25.4 0) (effects (font (size 1.8 1.8)) (justify left top))\n(uuid "%s"))'
                % (notes, uid(sheet.fname, "notes")))
    ordered = sorted(sheet.parts, key=lambda p: (p["lib"] in TWO_PIN, ))
    for idx, p in enumerate(ordered):
        cw, ch = cell_size(p)
        if x + cw > PAGE_W:
            x, y, rowh = 25.4, y + rowh, 0
        cx = g(x + cw / 2 - (0 if p["lib"] in TWO_PIN else 0))
        if p["lib"] in TWO_PIN:
            cx = g(x + 10.16)
        cy = g(y + ch / 2)
        sym, labs = emit_part(sheet, idx, p, cx, cy)
        body.append(sym)
        body.extend(labs)
        if p["lib"] not in used:
            used.append(p["lib"])
        x += cw
        rowh = max(rowh, ch)
    libs = "\n".join(lib_text(n).replace('(symbol "%s"' % n, '(symbol "%s:%s"' % (PROJECT, n), 1) for n in used)
    return ('(kicad_sch (version 20231120) (generator "solar-charger-generate") (generator_version "8.0")\n'
            '(uuid "%s")\n(paper "A2")\n'
            '(title_block (title "%s") (date "2026-11-17") (rev "A"))\n'
            '(lib_symbols\n%s\n)\n%s\n'
            '(sheet_instances (path "/" (page "%d")))\n)\n'
            % (uid("file", sheet.fname), sheet.title, libs, "\n".join(body), page))


def build_root():
    body = []
    body.append('(text "Solar 10W -> 3S2P 18650 power bank\\nPV 18V Vmp / 22V Voc  |  BQ24650 MPPT  |  BQ77915 BMS  |  IP2368 USB-C PD  |  TPS62933 USB-A 5V\\n\\n'
                'Rev A scaffold. IC symbols are functional placeholders (see README).\\nAll sheets connect through global net labels, so there are no sheet pins."'
                ' (exclude_from_sim no) (at 25.4 25.4 0) (effects (font (size 2.5 2.5)) (justify left top))\n(uuid "%s"))' % uid("root", "title"))
    for i, s in enumerate(SHEETS):
        x, y = 25.4 + (i % 2) * 120.65, 76.2 + (i // 2) * 40.64
        body.append(
            '(sheet (at %s %s) (size 101.6 25.4) (fields_autoplaced yes) (stroke (width 0.1524) (type solid)) '
            '(fill (color 0 0 0 0.0000)) (uuid "%s")\n'
            '(property "Sheetname" "%s" (at %s %s 0) (effects (font (size 1.27 1.27)) (justify left bottom)))\n'
            '(property "Sheetfile" "%s" (at %s %s 0) (effects (font (size 1.27 1.27)) (justify left top)))\n'
            '(instances (project "%s" (path "/%s" (page "%d")))))'
            % (f(x), f(y), uid("sheet", s.fname), s.fname.split("_", 1)[1].replace(".kicad_sch", "").replace("_", " "),
               f(x), f(y - 0.7), s.fname, f(x), f(y + 26.1), PROJECT, ROOT_UUID, i + 2))
    return ('(kicad_sch (version 20231120) (generator "solar-charger-generate") (generator_version "8.0")\n'
            '(uuid "%s")\n(paper "A3")\n(title_block (title "Solar charger / power bank") (date "2026-11-17") (rev "A"))\n'
            '(lib_symbols)\n%s\n(sheet_instances (path "/" (page "1")))\n)\n' % (ROOT_UUID, "\n".join(body)))


PCB = """(kicad_pcb (version 20240108) (generator "pcbnew") (generator_version "8.0")
  (general (thickness 1.6) (legacy_teardrops no))
  (paper "A4")
  (layers
    (0 "F.Cu" signal) (31 "B.Cu" signal)
    (32 "B.Adhes" user "B.Adhesive") (33 "F.Adhes" user "F.Adhesive")
    (34 "B.Paste" user) (35 "F.Paste" user)
    (36 "B.SilkS" user "B.Silkscreen") (37 "F.SilkS" user "F.Silkscreen")
    (38 "B.Mask" user) (39 "F.Mask" user)
    (40 "Dwgs.User" user "User.Drawings") (41 "Cmts.User" user "User.Comments")
    (42 "Eco1.User" user "User.Eco1") (43 "Eco2.User" user "User.Eco2")
    (44 "Edge.Cuts" user) (45 "Margin" user)
    (46 "B.CrtYd" user "B.Courtyard") (47 "F.CrtYd" user "F.Courtyard")
    (48 "B.Fab" user) (49 "F.Fab" user))
  (setup (pad_to_mask_clearance 0))
  (net 0 "")
)
"""

PRO = """{
  "board": { "design_settings": { "defaults": {}, "rules": {} } },
  "meta": { "filename": "solar-charger.kicad_pro", "version": 1 },
  "net_settings": { "classes": [ { "name": "Default", "clearance": 0.2, "track_width": 0.25 } ], "meta": { "version": 3 } },
  "schematic": { "legacy_lib_dir": "", "legacy_lib_list": [] },
  "sheets": [],
  "text_variables": {}
}
"""

SYM_TABLE = ('(sym_lib_table\n  (version 7)\n  (lib (name "%s")(type "KiCad")(uri "${KIPRJMOD}/lib/%s.kicad_sym")(options "")(descr "Project placeholder symbols"))\n)\n'
             % (PROJECT, PROJECT))


def write(path, text):
    full = os.path.join(ROOT, path)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def balanced(text):
    depth, instr, esc = 0, False, False
    for ch in text:
        if instr:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                instr = False
        elif ch == '"':
            instr = True
        elif ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth < 0:
                return False
    return depth == 0 and not instr


def main():
    write(PROJECT + ".kicad_pro", PRO)
    write(PROJECT + ".kicad_pcb", PCB)
    write("sym-lib-table", SYM_TABLE)
    all_libs = sorted(set(list(TWO_PIN) + list(BOX)))
    write("lib/%s.kicad_sym" % PROJECT,
          '(kicad_symbol_lib (version 20231120) (generator "solar-charger-generate") (generator_version "8.0")\n%s\n)\n'
          % "\n".join(lib_text(n) for n in all_libs))
    root = build_root()
    write(PROJECT + ".kicad_sch", root)
    ok = balanced(root)
    nets = Counter()
    for i, s in enumerate(SHEETS):
        text = build_sheet(s, i + 2)
        write(s.fname, text)
        ok &= balanced(text)
    for s in SHEETS:
        for p in s.parts:
            vals = p["nets"] if isinstance(p["nets"], list) else p["nets"].values()
            for n in vals:
                nets[n] += 1
    os.makedirs(os.path.join(ROOT, "docs"), exist_ok=True)
    with open(os.path.join(ROOT, "docs", "BOM.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["Ref", "Value", "Symbol", "Footprint", "Sheet", "Note"])
        def key(p):
            m = re.match(r"([A-Za-z]+)(\d*)", p[1]["ref"])
            return (m.group(1), int(m.group(2) or 0), p[1]["ref"])
        rows = [(s, p) for s in SHEETS for p in s.parts]
        for s, p in sorted(rows, key=key):
            w.writerow([p["ref"], p["value"], p["lib"], p["fp"], s.fname, p["note"]])
    print("balanced parens:", ok)
    print("nets with only one pin (check these):", sorted(n for n, c in nets.items() if c == 1))
    print("parts:", sum(len(s.parts) for s in SHEETS))


if __name__ == "__main__":
    main()
