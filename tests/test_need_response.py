import json
import pytest
from backend import adapters
from backend.schemas import NeedResult


def need(title):
    return {'title':title,'description':'面向走廊广播的需求说明','feedback_ids':[],
            'status':'pending','allocation':{'software':'定义设备状态和配置','hardware':'核对扬声器及供电',
                                           'interface':'定义事件和故障回执','acceptance':'验证广播与异常恢复'}}


def fake_model(monkeypatch,responses):
    calls=[]
    class Response:
        def __init__(self,content):self.content=content
        def raise_for_status(self):pass
        def json(self):return {'choices':[{'message':{'content':json.dumps(self.content,ensure_ascii=False)}}]}
    class Client:
        def __init__(self,**kwargs):pass
        def __enter__(self):return self
        def __exit__(self,*args):pass
        def post(self,url,headers,json):
            calls.append(json)
            return Response(responses[len(calls)-1])
    monkeypatch.setattr(adapters,'config',lambda:{'model':'ready','model_data_allowed':True})
    monkeypatch.setattr(adapters.httpx,'Client',Client)
    monkeypatch.setenv('MODEL_BASE_URL','https://model.example.test')
    monkeypatch.setenv('MODEL_API_KEY','synthetic-key')
    monkeypatch.setenv('MODEL_NAME','synthetic-model')
    return calls


def test_need_generation_ignores_only_empty_model_placeholder(monkeypatch):
    blank={'title':'','description':'','feedback_ids':[],'status':'pending',
           'allocation':{'software':'','hardware':'','interface':'','acceptance':''}}
    calls=fake_model(monkeypatch,[{'needs':[need(f'广播需求 {i}') for i in range(10)]+[blank]}])
    result=adapters.model_json('生成需求',{},NeedResult)
    assert len(result['needs'])==10 and all(item['title'] for item in result['needs'])
    assert len(calls)==1


def test_need_generation_repairs_partial_item_without_silently_dropping_it(monkeypatch):
    incomplete=need('异常恢复');incomplete['allocation']['hardware']=''
    calls=fake_model(monkeypatch,[{'needs':[need('走廊广播'),incomplete]},
                                 {'needs':[need('走廊广播'),need('异常恢复')]}])
    result=adapters.model_json('生成需求',{},NeedResult)
    assert [item['title'] for item in result['needs']]==['走廊广播','异常恢复']
    assert len(calls)==2 and '不要输出空白占位项' in calls[1]['messages'][-1]['content']


def test_need_generation_reports_repeated_invalid_output_concisely(monkeypatch):
    bad=need('异常恢复');bad['allocation']['hardware']=''
    fake_model(monkeypatch,[{'needs':[bad]},{'needs':[bad]}])
    with pytest.raises(ValueError,match='模型连续返回不完整的需求草稿'):
        adapters.model_json('生成需求',{},NeedResult)
