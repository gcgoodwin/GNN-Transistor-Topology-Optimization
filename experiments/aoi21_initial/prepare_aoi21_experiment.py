#!/usr/bin/env python3
"""Create a reproducible, UNLABELED AOI21 transistor-topology pilot dataset.

No physical routing or SPICE simulation is claimed. Logic is checked with
an ideal static CMOS switch graph; CDL netlists and incidence CSVs are exported
for external physical-layout tooling.

Run: python3 prepare_aoi21_experiment.py
"""
from __future__ import annotations
import csv, itertools, json
from collections import deque
from copy import deepcopy
from pathlib import Path

ROOT = Path(__file__).resolve().parent / 'AOI21_pilot'
ORDER = ['A', 'B', 'C', 'GND', 'VDD', 'XN', 'XP', 'Y']
SEED = [
    dict(name='P1', kind='PMOS', G='A', S='VDD', D='XP'),
    dict(name='P2', kind='PMOS', G='B', S='VDD', D='XP'),
    dict(name='P3', kind='PMOS', G='C', S='XP', D='Y'),
    dict(name='N1', kind='NMOS', G='A', S='XN', D='Y'),
    dict(name='N2', kind='NMOS', G='B', S='GND', D='XN'),
    dict(name='N3', kind='NMOS', G='C', S='GND', D='Y'),
]

def swap_pmos(devices):
    # VDD -- (P1 || P2) -- XP -- P3 -- Y
    # becomes VDD -- P3 -- XP -- (P1 || P2) -- Y
    for t in devices:
        if t['name'] in ('P1', 'P2'):
            assert (t['S'], t['D']) == ('VDD', 'XP')
            t['S'], t['D'] = 'XP', 'Y'
        elif t['name'] == 'P3':
            assert (t['S'], t['D']) == ('XP', 'Y')
            t['S'], t['D'] = 'VDD', 'XP'

def swap_nmos(devices):
    # Y -- N1 -- XN -- N2 -- GND
    # becomes Y -- N2 -- XN -- N1 -- GND
    for t in devices:
        if t['name'] == 'N1':
            assert (t['S'], t['D']) == ('XN', 'Y')
            t['S'], t['D'] = 'GND', 'XN'
        elif t['name'] == 'N2':
            assert (t['S'], t['D']) == ('GND', 'XN')
            t['S'], t['D'] = 'XN', 'Y'

def has_path(edges, origin, destination):
    graph = {}
    for x,y in edges:
        graph.setdefault(x,[]).append(y)
        graph.setdefault(y,[]).append(x)
    seen={origin}
    queue=deque([origin])
    while queue:
        x=queue.popleft()
        if x==destination:
            return True
        for nxt in graph.get(x,[]):
            if nxt not in seen:
                seen.add(nxt)
                queue.append(nxt)
    return False

def verify_switch_level(devices):
    cases=[]
    for bits in itertools.product((0,1),repeat=3):
        input_values=dict(zip(('A','B','C'), bits))
        on=[t for t in devices if (input_values[t['G']] if t['kind']=='NMOS' else not input_values[t['G']])]
        edges=[(t['S'],t['D']) for t in on]
        high=has_path(edges,'Y','VDD')
        low=has_path(edges,'Y','GND')
        short=has_path(edges,'VDD','GND')
        expected=int(not ((bits[0] and bits[1]) or bits[2]))
        measured=int(high) if high != low and not short else None
        passed=measured==expected
        cases.append({'A':bits[0],'B':bits[1],'C':bits[2], 'expected_Y':expected, 'actual_Y':measured,'no_short':not short,'pass':passed})
    return cases

def write_cdl(path, cell_name, transistors):
    # Generic MOS MODEL names; substitute a chosen PDK's actual models and
    # device geometries before physical simulation or layout generation.
    lines=[f'* {cell_name}: generated topology, NOT a physical measurement',
           '* Generic symbolic device geometry. These are PLACEHOLDERS.',
           f'.SUBCKT {cell_name} A B C Y VDD GND']
    for t in transistors:
        drain,gate,source=t['D'],t['G'],t['S']
        body='VDD' if t['kind']=='PMOS' else 'GND'
        model='PMOS_MODEL' if t['kind']=='PMOS' else 'NMOS_MODEL'
        lines.append(f"M{t['name']} {drain} {gate} {source} {body} {model} L=0.15u W=1u")
    lines+=['.ENDS '+cell_name,'']
    path.write_text('\n'.join(lines))

def write_matrix(path, devices, terminal):
    with path.open('w',newline='') as f:
        wr=csv.writer(f)
        wr.writerow(['transistor']+ORDER)
        for t in devices:
            wr.writerow([t['name']]+[int(t[terminal]==n) for n in ORDER])

def main():
    ROOT.mkdir(parents=True, exist_ok=True)
    manifest=[]
    for n,(edit_xn,edit_xp) in enumerate(itertools.product((0,1),repeat=2)):
        devices=deepcopy(SEED)
        if edit_xp: swap_pmos(devices)
        if edit_xn: swap_nmos(devices)
        cases=verify_switch_level(devices)
        assert len(cases)==8 and all(x['pass'] for x in cases), (n,cases)
        key=f'AOI21_{n:02}'
        d=ROOT/key
        d.mkdir(exist_ok=True)
        (d/'netlist.json').write_text(json.dumps(devices,indent=2)+'\n')
        write_cdl(d/(key+'.cdl'),key,devices)
        for term in 'GSD': write_matrix(d/(term+'.csv'),devices,term)
        with (d/'truth_table.csv').open('w',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(cases[0]));w.writeheader();w.writerows(cases)
        manifest.append({'candidate_id':key,'swap_XP':edit_xp,'swap_XN':edit_xn,
                         'switch_logic_pass':1,'spice_verified':'NOT_RUN',
                         'pdk':'UNSELECTED','solver_status':'NOT_RUN',
                         'routability_label':'', 'area_um2':'',
                         'runtime_s':'','drc_status':'NOT_RUN',
                         'lvs_status':'NOT_RUN','notes':'Physical measurements pending'})
    with (ROOT/'labels_manifest.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(manifest[0]));w.writeheader();w.writerows(manifest)
    (ROOT/'README.txt').write_text('''AOI21 4-CANDIDATE PILOT — NO PHYSICAL LABELS YET

Generated by prepare_aoi21_experiment.py
All four candidates passed 8/8 ideal CMOS switch-level truth table cases.

CONTENTS per candidate:
  AOI21_XX.cdl   transistor SPICE/CDL subcircuit (placeholder models/sizes)
  netlist.json   parsed transistor connectivity
  G.csv/S.csv/D.csv  incidence matrices
  truth_table.csv    exhaustive Boolean switch check

IMPORTANT: The model names PMOS_MODEL/NMOS_MODEL and L/W values are
PLACEHOLDERS, not qualified PDK models or physically evaluated device sizes.
You must update the model references, sizes, body/tap choices, supply,
technology/routing grids, and pin conventions for the selected PDK/layout tool.

labels_manifest.csv INTENTIONALLY has BLANK routability and area labels.
Do not replace a timeout, unknown, or missing metric with 0.
A legal fully routed cell gets routability=1; a rigorously proven infeasible
cell may get 0 *within its precisely defined search space*. A timeout or
unsuccessful heuristic run is UNKNOWN until further checked. The area in
square micrometers is measured from an accepted legal layout, not estimated
from transistor count or the Boolean netlist.

NEXT:
  1. Test a known library cell (e.g., NAND2) in the chosen layout flow.
  2. Confirm that the flow holds each candidate's transistor connectivity fixed.
  3. Adapt one generated .cdl to the flow's exact device/PIN and PDK format.
  4. Run placement/routing + independent design checks and record actual area.
  5. Repeat identically for all four AOI21 candidates.

Switch-level pass is not SPICE verification, DRC, LVS, routability, or PPA.
''')
    print('Created:',ROOT)
    for row in manifest: print(row['candidate_id'], 'XP='+str(row['swap_XP']), 'XN='+str(row['swap_XN']), 'truth=PASS', 'R=? A=?')
    print('8/8 input patterns checked for each candidate')

if __name__=='__main__':main()
