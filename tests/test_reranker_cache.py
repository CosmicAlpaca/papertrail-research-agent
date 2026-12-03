from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from server import agent
from server.db import Base

def test_scores_are_reused_and_model_revision_invalidates_them(tmp_path,monkeypatch):
    engine=create_engine('sqlite:///'+str(tmp_path/'scores.sqlite3'))
    Base.metadata.create_all(engine)
    monkeypatch.setattr(agent,'Session',sessionmaker(bind=engine))
    calls=[]
    class Model:
        def predict(self,pairs,**kwargs):
            calls.append(len(pairs));return [float(len(p[1])) for p in pairs]
    monkeypatch.setattr(agent,'_model',Model())
    papers=[{'title':'First research paper','abstract':'A method.'},{'title':'Second research paper','abstract':'A different method.'}]
    first=agent.neural_scores('compare methods',papers)
    second=agent.neural_scores('compare methods',papers)
    assert first==second and calls==[2]
    third=agent.neural_scores('compare methods',papers+[{'title':'A third paper','abstract':'Another result.'}])
    assert third[:2]==first and calls==[2,1]
    monkeypatch.setattr(agent.settings,'reranker_revision','different-weights')
    agent.neural_scores('compare methods',papers)
    assert calls==[2,1,2]
    engine.dispose()
