"""Check packaged row counts, statuses and regenerated netlist hashes; no solver execution."""
import csv, hashlib, json
from pathlib import Path
from collections import Counter
ROOT = Path(__file__).resolve().parents[1]
def rows(path):
    with (ROOT / path).open(newline='') as f:
        return list(csv.DictReader(f))
def main():
    a=rows('datasets/processed/archived_56_solver_labels.csv')
    b=rows('datasets/processed/expansion_124_console_labels.csv')
    assert len(a)==56 and len(b)==124
    assert Counter(r['solver_feasible'] for r in a)=={'1':56}
    assert Counter(r['solver_feasible'] for r in b)=={'1':121,'':3}
    original={}
    d=json.loads((ROOT/'datasets/raw/followup_40.json').read_text())
    for v in d['families'].values():
        original.update({c['candidate']:c for c in v['candidates']})
    index=rows('datasets/regenerated/index.csv')
    assert Counter(r['dataset'] for r in index)=={'followup_40':40,'expansion_124':124}
    for r in index:
        p=ROOT/'datasets/regenerated'/r['dataset']/r['family']/(r['candidate']+'.cdl')
        assert hashlib.sha256(p.read_bytes()).hexdigest()==r['sha256'],p
        if r['dataset']=='followup_40':
            c=original[r['candidate']]
            assert c['cdl']['sha256']==r['sha256'] and c['fixed_pin_topology_id']==r['fixed_pin_topology_id']
    print('PASS: 56 archived labels, 124 console rows, 164 regenerated inputs; 40 original CDL hash matches.')
    print('Expansion identity-to-label mapping remains unverified; full 192-candidate dataset is not bundled.')
if __name__=='__main__':main()
