from server.ranking import intent_for,order_results

def test_specific_paper_keeps_semantic_identity_across_merged_aliases():
    target={'id':'arxiv:a','aliases':['oa:a'],'criteria':[{'status':'uncertain'}]}
    generic={'id':'oa:b','criteria':[{'status':'supported'}]}
    plan={'question':'Which paper introduced this method?','intent':'known_item','criteria':[{'id':'c','text':'Introduces a method'}]}
    assert order_results([generic,target],plan,['oa:a','oa:b'])==[target,generic]
    assert order_results([generic,target],{**plan,'intent':'discovery'},['oa:a','oa:b'])==[generic,target]

def test_specific_paper_does_not_hide_explicit_counter_evidence():
    no={'id':'a','criteria':[{'status':'contradicted'}]};yes={'id':'b','criteria':[]}
    assert order_results([no,yes],{'intent':'known_item'},['a','b'])==[yes,no]
    assert intent_for({'question':'Find methods of graph explanation'})=='discovery'
    assert intent_for({'question':'Find the paper introducing dropout'})=='discovery'
    assert order_results([yes,no],{'intent':'known_item'},[])==[yes,no]
