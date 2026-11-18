"""The card shortlist against brute force (2026-11-18).

usage: card_shortlist_eval.py <brute.json> <short.json> [<old.json> [<production cards.json>]]

Each file is a detect.js card output ({file: [rows]}) over the same lines (&sample=N, &motion=0). brute: every model
scored on every line (&brute=1); short: the candidate list plus the signature shortlist (&short=K); old: the candidate
list alone (&short=0). Reports: how often each finds the brute-force winner, and where the brute winner ranks in the
signature ranking (the shortlist's recall at K), over lines whose brute winner is a character.
"""
import json, sys, collections


def rows(p):
    d = json.load(open(p, encoding='utf-8'))
    return {(f, r['scenario_id']): r for f, rs in d.items() for r in rs if not r.get('skipped') and 'card' in r}


def fam(i):
    import re
    return re.sub(r'(_.*)?\d*$', '', i) if i else None


def main():
    B = rows(sys.argv[1])
    others = [(p, rows(p)) for p in sys.argv[2:]]
    print(f'{len(B)} lines; brute winners: nobody {sum(1 for r in B.values() if not r["card"])}, '
          f'characters {sum(1 for r in B.values() if r["card"])}')
    ranks = [r['sig']['rank'] for r in B.values() if r['card'] and r.get('sig')]
    for k in (1, 3, 5, 8, 12, 20, 40):
        print(f'  brute winner in signature top {k:2d}: {sum(1 for x in ranks if 0 <= x < k)}/{len(ranks)}')
    conf = [r for r in B.values() if r['card'] and r.get('sig') and r['card_score'] - (r.get('runner_up') or [None, -1])[1] >= 0.03 and r['card_score'] >= 0.6]
    for k in (5, 8, 12):
        print(f'  ... on confident brute lines ({len(conf)}): top {k}: {sum(1 for r in conf if 0 <= r["sig"]["rank"] < k)}')
    for p, O in others:
        common = [k for k in B if k in O]
        same = sum(1 for k in common if O[k]['card'] == B[k]['card'])
        samef = sum(1 for k in common if fam(O[k]['card']) == fam(B[k]['card']))
        print(f'{p}: same card as brute {same}/{len(common)}, same family {samef}/{len(common)}')
        diff = [(k, O[k], B[k]) for k in common if fam(O[k]['card']) != fam(B[k]['card'])]
        for k, o, b in diff[:25]:
            print(f'   {k[0]}:{k[1]}  this {o["card"]} {o["card_score"]}  brute {b["card"]} {b["card_score"]} '
                  f'(runner {(b.get("runner_up") or ["-", 0])[0]} {(b.get("runner_up") or ["-", 0])[1]}; sig rank {b.get("sig", {}).get("rank")})')


if __name__ == '__main__':
    main()
