from pydantic import BaseModel, Field, ConfigDict, field_validator
from typing import Literal
class Strict(BaseModel):
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
class Login(Strict):
    name:str=Field(min_length=2,max_length=80)
    password:str=Field(min_length=1,max_length=200)
class Project(Strict):
    product_line:Literal['PA','PBX']
    name:str=Field(min_length=2,max_length=120)
    direction:str=Field(min_length=3,max_length=2000)
    constraints:str=Field(default='',max_length=4000)
    technical_keywords:list[str]=Field(default_factory=list,max_length=30)
    component_keywords:list[str]=Field(default_factory=list,max_length=30)
    product_id:str=''
    product_name:str=Field(default='',max_length=120)
    product_model:str=Field(default='',max_length=120)
    target_scenario:str=Field(default='',max_length=2000)
    owner:str=Field(default='',max_length=120)
    project_type:Literal['new','iteration']='new'
    source_version_id:str=''
    target_market:str=Field(default='',max_length=300)
    plan_start:str=''
    plan_end:str=''
    source_work_item_ids:list[str]=Field(default_factory=list,max_length=100)
class ProductCreate(Strict):
    product_line:Literal['PA','PBX']
    name:str=Field(min_length=2,max_length=120)
    model:str=Field(default='',max_length=120)
    status:Literal['developing','on_sale','discontinued']='on_sale'
    owner:str=Field(min_length=1,max_length=120)
    target_scenario:str=Field(default='',max_length=2000)
    target_market:str=Field(default='',max_length=300)
class HistoricalVersion(Strict):
    hardware_version:str=Field(default='',max_length=120)
    firmware_version:str=Field(default='',max_length=120)
    released_at:str=''
    change_note:str=Field(default='历史资料登记，待核对',max_length=2000)
class ProductFeedback(Strict):
    version_id:str=''
    source:str=Field(min_length=1,max_length=500)
    quote:str=Field(min_length=3,max_length=8000)
    issue:str=Field(default='',max_length=2000)
class ProductFileReview(Strict):
    discipline:Literal['产品','研发','结构','测试']
    conclusion:Literal['通过','退回']
    comment:str=Field(min_length=2,max_length=3000)
class TranslationRequest(Strict):
    texts:list[str]=Field(min_length=1,max_length=12)
class TranslationResult(Strict):
    translations:list[str]=Field(min_length=1,max_length=12)
class ApprovalDocument(Strict):
    content:str=Field(min_length=1,max_length=200000)
    candidate_id:str=''
    base_id:str=''
    mode:Literal['live','demo']

class StageEvent(Strict):
    prd:ApprovalDocument|None=None
    stage:Literal['requirements','positioning','scope','solution_prd','development','prototype','testing','release_readiness','release']
    track:Literal['main','software','hardware','structure']='main'
    status:Literal['not_started','in_progress','pending_review','blocked','returned','completed']
    owner:str=Field(min_length=1,max_length=120)
    plan_start:str|None=None
    plan_end:str|None=None
    actual_done:str|None=None
    blocker:str=''
    reason:str=Field(min_length=2,max_length=2000)
    output_ids:list[str]=Field(default_factory=list,max_length=100)
    decision:Literal['','scope_approval','technical_feasibility','prd_approval','verification','release_approval','support_ready','marketing_ready','sales_ready']=''
class ReleaseCreate(Strict):
    hardware_version:str=Field(default='',max_length=120)
    firmware_version:str=Field(default='',max_length=120)
    released_at:str
    previous_id:str=''
    change_note:str=Field(min_length=2,max_length=2000)
    structure_version:str=Field(default='',max_length=120)
    release_scope:Literal['','internal','external']=''
    target_market:str=Field(default='',max_length=300)
    plan_release_at:str=''
    final_file_ids:list[str]=Field(default_factory=list,max_length=100)
class Profile(Strict):
    industry:str=''
    scenario:str=''
    region:str=''
    scale:str=''
    buyer:str=''
    needs:str=''
    budget:str=''
    exclusions:str=''
class Competitor(Strict):
    brand:str=Field(min_length=1,max_length=100)
    model:str=Field(min_length=1,max_length=200)
    url:str=Field(default='',max_length=2000)
    summary:str=Field(default='',max_length=12000)
    provenance:Literal['manual','demo']='manual'
class Fact(Strict):
    text:str=Field(min_length=1,max_length=2000)
    quote:str=Field(default='',max_length=2000)
    source_id:str=''
    status:Literal['pending','verified']='pending'
class Baseline(Strict):
    competitor_id:str
    reason:str=Field(min_length=2,max_length=2000)
    facts:list[Fact]=Field(default_factory=list,max_length=50)
    unknowns:list[str]=Field(default_factory=lambda:['内部结构与未公开尺寸待核实'])
class Feedback(Strict):
    quote:str=Field(min_length=3,max_length=8000)
    source:str=Field(min_length=1,max_length=500)
    customer_key:str=''
    scenario:str=''
    provenance:Literal['manual','demo','model']='manual'
    product_name:str=Field(default='',max_length=200)
    design_reference:str=Field(default='',max_length=2000)
    source_record_id:str=''
class FeedbackFinding(Strict):
    quote:str=Field(min_length=3,max_length=2000)
    scenario:str=Field(default='',max_length=1000)
    design_reference:str=Field(default='',max_length=2000)
class FeedbackExtraction(Strict):
    findings:list[FeedbackFinding]=Field(default_factory=list,max_length=30)
class Allocation(Strict):
    software:str=Field(min_length=2,max_length=4000)
    hardware:str=Field(min_length=2,max_length=4000)
    interface:str=Field(min_length=2,max_length=4000)
    acceptance:str=Field(min_length=2,max_length=4000)
class Need(Strict):
    title:str=Field(min_length=2,max_length=300)
    description:str=Field(min_length=2,max_length=4000)
    feedback_ids:list[str]=Field(default_factory=list,max_length=100)
    allocation:Allocation
    status:Literal['pending','confirmed','deferred','rejected']='pending'
    scenario:str=Field(default='',max_length=1000)
    priority:Literal['','low','medium','high','critical']=''
    target_version:str=Field(default='',max_length=120)
    acceptance_method:str=Field(default='',max_length=2000)
    decision_reason:str=Field(default='',max_length=2000)
    owner:str=Field(default='',max_length=120)
    dependencies:str=Field(default='',max_length=2000)
    change_impact:str=Field(default='',max_length=2000)
    change_decision:str=Field(default='',max_length=2000)
class Feature(Strict):
    name:str
    need_ids:list[str]=Field(min_length=1)
    relationship:Literal['保留','修改','删除','新增']
    premier_behavior:str
    our_behavior:str
    rationale:str
    risks:str
class ComponentRecommendation(Strict):
    feature_index:int=Field(ge=0)
    catalog_id:str
    product_index:int=Field(ge=0)
    component_index:int=Field(ge=0)
    reason:str=Field(min_length=2,max_length=2000)
    fit:Literal['candidate','gap']='candidate'
    gaps:str=Field(default='',max_length=2000)
class Proposal(Strict):
    name:str
    features:list[Feature]=Field(min_length=1,max_length=30)
    component_recommendations:list[ComponentRecommendation]=Field(default_factory=list,max_length=60)
    document:str=Field(default='',max_length=200000)
class CatalogAttribute(Strict):
    name:str=Field(min_length=1,max_length=200)
    value:str=Field(min_length=1,max_length=500)
    kind:Literal['specification','performance']
    quote:str=Field(min_length=2,max_length=1000)
class CatalogComponent(Strict):
    name:str=Field(min_length=2,max_length=200)
    model:str=Field(default='',max_length=200)
    quote:str=Field(min_length=2,max_length=1000)
    attributes:list[CatalogAttribute]=Field(default_factory=list,max_length=40)
class CatalogProduct(Strict):
    name:str=Field(min_length=2,max_length=300)
    model:str=Field(default='',max_length=200)
    quote:str=Field(min_length=2,max_length=1000)
    components:list[CatalogComponent]=Field(default_factory=list,max_length=60)
class CatalogExtraction(Strict):
    products:list[CatalogProduct]=Field(default_factory=list,max_length=20)
class Proposals(Strict):
    proposals:list[Proposal]=Field(min_length=1,max_length=1)
class NeedResult(Strict):
    needs:list[Need]=Field(min_length=1,max_length=30)
class Generation(Strict):
    mode:Literal['live','demo']='live'
    query:str=Field(default='',max_length=500)
class Match(Strict):
    event_id:str=Field(min_length=3,max_length=100)
    project_id:str
    profile_version:str
    source_system:str=Field(min_length=1,max_length=100)
    external_customer_id:str=Field(min_length=1,max_length=100)
    customer_name:str=Field(min_length=1,max_length=200)
    industry:str=''
    region:str=''
    owner:str=''
    reasons:list[str]=Field(default_factory=list,max_length=20)
    hard_conditions:list[str]=Field(default_factory=list,max_length=20)
    preferences:list[str]=Field(default_factory=list,max_length=20)
    crm_url:str=''
    updated_at:str
    action:Literal['upsert','withdraw']='upsert'
    @field_validator('updated_at')
    @classmethod
    def date(cls,v):
        from datetime import datetime
        d=datetime.fromisoformat(v.replace('Z','+00:00'))
        if not d.tzinfo:raise ValueError('时间须包含时区')
        return d.isoformat()
class ProductTone(Strict):
    baseline_id:str
    generation_mode:Literal['live','demo']='live'
    target_users:str=Field(min_length=2,max_length=2000)
    core_value:str=Field(min_length=2,max_length=2000)
    positioning:str=Field(min_length=2,max_length=2000)
    design_principles:str=Field(min_length=2,max_length=2000)
    differentiation:str=Field(min_length=2,max_length=2000)
    constraints:str=Field(min_length=2,max_length=4000)
    out_of_scope:str=Field(min_length=2,max_length=2000)
    rationale:str=Field(min_length=2,max_length=4000)
    confirmed:bool=False
class PremierFact(Strict):
    text:str=Field(min_length=2,max_length=2000)
    quote:str=Field(min_length=2,max_length=2000)
class PremierAnalysis(Strict):
    premier_summary:str=Field(min_length=2,max_length=4000)
    target_users:str=Field(min_length=2,max_length=2000)
    core_value:str=Field(min_length=2,max_length=2000)
    positioning:str=Field(min_length=2,max_length=2000)
    design_principles:str=Field(min_length=2,max_length=2000)
    differentiation:str=Field(min_length=2,max_length=2000)
    constraints:str=Field(min_length=2,max_length=4000)
    out_of_scope:str=Field(min_length=2,max_length=2000)
    rationale:str=Field(min_length=2,max_length=4000)
    facts:list[PremierFact]=Field(default_factory=list,max_length=12)
    unknowns:list[str]=Field(default_factory=list,max_length=20)
class Knowledge(Strict):
    title:str=Field(min_length=2,max_length=300)
    content:str=Field(min_length=2,max_length=60000)
    source_system:str=Field(min_length=1,max_length=100)
    external_id:str=Field(min_length=1,max_length=200)
    source_version:str=Field(min_length=1,max_length=100)
    locator:str=Field(default='',max_length=2000)
class FileMetadata(Strict):
    purpose:Literal['knowledge','design','test','release']='knowledge'
    task_id:str=''
    previous_id:str=''
    note:str=Field(default='首次上传',min_length=2,max_length=2000)
    need_ids:list[str]=Field(default_factory=list,max_length=100)
    proposal_id:str=''
    hardware_feature_indexes:list[int]=Field(default_factory=list,max_length=100)
    prd_id:str=''
    preview_of_id:str=''
class AssistantRequest(Generation):
    tool:Literal['question','research','prd','files']='question'
class AssistantAnswer(Strict):
    answer:str=Field(min_length=1,max_length=16000)
    citations:list[str]=Field(default_factory=list,max_length=40)
