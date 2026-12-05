"""Separate specific-paper identification from topical evidence screening."""
def intent_for(plan):
    # Automatic wording-based switching regressed on the frozen extension.
    # Keep semantic anchoring as an explicit user-controlled search goal.
    return 'known_item' if plan.get('intent')=='known_item' else 'discovery'

def order_results(papers,plan,semantic_ids):
    def conflict(p):return any(c['status']=='contradicted' for c in p.get('criteria',[]))
    if intent_for(plan)=='known_item' and semantic_ids:
        positions={id:i for i,id in enumerate(semantic_ids)}
        def key(pair):
            i,p=pair
            anchor=min((positions[a] for a in [p['id'],*p.get('aliases',[])] if a in positions),default=len(positions)+i)
            return (conflict(p),anchor,i)
        return [p for _,p in sorted(enumerate(papers),key=key)]
    if not plan.get('criteria'):return list(papers)
    def group(p):
        if conflict(p):return 2
        rows=p.get('criteria',[])
        return 0 if rows and all(c['status']=='supported' for c in rows) else 1
    return sorted(papers,key=group)
