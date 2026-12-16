"""Optimize small sets of divisible placements with overlapping spending limits."""
from fractions import Fraction
from itertools import combinations
from math import comb
from decimal import Decimal


def cents(value):
    x = Decimal(str(value))*100
    if x != x.to_integral_value():
        raise ValueError('Amount must be in whole cents')
    return int(x)


def intersection(rows):
    # Solve the binding constraints at one vertex exactly in cents.
    matrix = [list(map(Fraction, coefficients))+[Fraction(rhs)] for coefficients,rhs in rows]
    for col in range(len(matrix)):
        pivot = next((i for i in range(col,len(matrix)) if matrix[i][col]),None)
        if pivot is None:
            return None
        matrix[col],matrix[pivot] = matrix[pivot],matrix[col]
        matrix[col] = [v/matrix[col][col] for v in matrix[col]]
        for i,line in enumerate(matrix):
            if i!=col:
                matrix[i] = [x-line[col]*y for x,y in zip(line,matrix[col])]
    return tuple(row[-1] for row in matrix)


def optimize(t):
    active = [c for c in t['options'] if not c['rejected'] and c['score']>0]
    if not active:
        return []
    n = len(active)
    rows = []
    def add(indices,amount):
        rows.append((tuple(int(i in indices) for i in range(n)),cents(amount)))
    add(range(n),t['rollout_ceiling'])
    for i,c in enumerate(active):
        add([i],c['cap'])
        rows.append((tuple(-int(i==j) for j in range(n)),0))
    for sid in sorted({c['scope'] for c in active}):
        cap = next(d['scope']['max_spend_usd'] for d in t['deliveries'] if d['scope_id']==sid)
        if cap is not None:
            add([i for i,c in enumerate(active) if c['scope']==sid],cap)
    for rule in t['specification']['rules']:
        if rule['kind']=='cap':
            add([i for i,c in enumerate(active) if set(c['metric']['delivery_ids']) &
                 set(rule['delivery_ids'])],rule['value'])
    def feasible(point):
        return all(sum(a*b for a,b in zip(coef,point))<=rhs for coef,rhs in rows)
    block = ['booking_usd' in c['metric'] for c in active]
    if any(block):
        if not all(block):
            raise ValueError('Mixed fixed and divisible inventory requires explicit terms')
        points = [tuple(cents(c['metric']['booking_usd']) if i==j else 0 for i in range(n))
                  for j,c in enumerate(active)]
        weights = [c['score']/max(1,cents(c['metric']['booking_usd'])) for c in active]
    else:
        if comb(len(rows),n)>50000:
            raise ValueError('Too many vertices for exact small-case solver')
        points = (intersection(subset) for subset in combinations(rows,n))
        weights = [c['score'] for c in active]
    best = max((p for p in points if p and feasible(p)),
               key=lambda p:sum(a*b for a,b in zip(p,weights)),default=(0,)*n)
    if any(int(x)!=x for x in best):
        raise ValueError('Fractional cent in allocation. Integer solver required.')
    return [dict(ad_variant_id=c['ad'],scope=dict(scope_id=c['scope']),allocation_usd=int(x)/100)
            for c,x in zip(active,best) if x]
