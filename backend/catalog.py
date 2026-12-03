"""Validate traceable product facts extracted from company material."""
import json, re
from . import schemas as s, adapters

def source_chunks(text,limit=14000):
    start=0
    while start<len(text):
        end=min(start+limit,len(text))
        if end<len(text):
            split=text.rfind('\n',start+limit//2,end)
            if split>start:end=split+1
        yield text[start:end]
        start=end

def extract_products(text):
    groups=[]
    for chunk in source_chunks(text):
        extracted=adapters.model_json(
            '从公司已有产品资料中提取明确写出的产品、部件，以及每个部件的规格和性能。一个文件可包含多个产品。'
            '产品、部件和每项属性都必须给出逐字原文引句 quote。没有写明的型号、数值、单位、性能或部件不要猜测。'
            '仅归入能由原文确认属于该产品的部件；不能把建议、竞品或未证实信息当作公司现有部件。',
            {'source_text':chunk},s.CatalogExtraction)
        groups.append(validated_products(chunk,extracted))
    return merge_products(groups)

def validated_products(source_text,result):
    parsed=s.CatalogExtraction.model_validate(result)
    for product in parsed.products:
        if product.quote not in source_text:raise ValueError('产品引句不在上传文件原文中')
        for component in product.components:
            if component.quote not in source_text:raise ValueError('部件引句不在上传文件原文中')
            for attribute in component.attributes:
                if attribute.quote not in source_text:raise ValueError('规格或性能引句不在上传文件原文中')
    return parsed.model_dump()['products']

def merge_products(groups):
    merged={}
    for products in groups:
        for product in products:
            key=(product['name'].strip().casefold(),product['model'].strip().casefold())
            target=merged.setdefault(key,product|{'components':[]})
            for component in product['components']:
                ckey=(component['name'].strip().casefold(),component['model'].strip().casefold())
                existing=next((c for c in target['components'] if (c['name'].strip().casefold(),c['model'].strip().casefold())==ckey),None)
                if existing:
                    known={(a['name'],a['value']) for a in existing['attributes']}
                    existing['attributes'] += [a for a in component['attributes'] if (a['name'],a['value']) not in known]
                else:target['components'].append(component)
    return list(merged.values())

def validated_recommendations(proposal,catalogs):
    available={row['id']:row for row in catalogs}
    snapshots=[]
    for rec in proposal.get('component_recommendations',[]):
        if rec['feature_index']>=len(proposal['features']):raise ValueError('部件推荐引用了不存在的功能')
        source=available.get(rec['catalog_id'])
        if not source:raise ValueError('部件推荐引用了无权限或不存在的公司产品')
        products=source['data']['products']
        if rec['product_index']>=len(products):raise ValueError('部件推荐引用了不存在的产品')
        product=products[rec['product_index']]
        if rec['component_index']>=len(product['components']):raise ValueError('部件推荐引用了不存在的部件')
        component=product['components'][rec['component_index']]
        snapshots.append(rec|{'product_name':product['name'],'product_model':product['model'],
                              'component_name':component['name'],'component_model':component['model'],
                              'attributes':component['attributes'],'source_quote':component['quote'],
                              'source_project_id':source['project_id'],'source_product_id':source.get('product_id','')})
    return snapshots

def recommendation_context(catalogs,requirements,max_chars=60000):
    def terms(value):
        words=set(re.findall(r'[a-z0-9-]{2,}',value.casefold()))
        for span in re.findall(r'[\u3400-\u9fff]+',value):
            words.update(span[i:i+2] for i in range(len(span)-1))
        return words
    wanted=terms(requirements)
    candidates=[]
    for row in catalogs:
        for product_index,product in enumerate(row['data'].get('products',[])):
            item={'catalog_id':row['id'],'product_index':product_index,'product_name':product['name'],
                  'product_model':product['model'],'components':[
                      {'component_index':i,'name':c['name'],'model':c['model'],
                       'attributes':[{'name':a['name'],'value':a['value'],'kind':a['kind']} for a in c['attributes']]}
                      for i,c in enumerate(product['components'])]}
            haystack=json.dumps(item,ensure_ascii=False)
            candidates.append((len(wanted & terms(haystack)),item))
    candidates.sort(key=lambda pair:pair[0],reverse=True)
    selected=[];size=0
    for _,item in candidates:
        length=len(json.dumps(item,ensure_ascii=False))
        if size+length>max_chars:continue
        selected.append(item);size+=length
        if len(selected)>=30:break
    return selected
