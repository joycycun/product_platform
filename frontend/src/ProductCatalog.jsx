export default function ProductCatalogDirectory({ catalogs }) {
  return (
    <section class="product-directory">
      <h3>现有产品目录</h3>
      {!catalogs.length && <p>尚无已解析产品。上传可提取文字的产品资料后，解析结果会显示在这里。</p>}
      {catalogs.flatMap((catalog) =>
        (catalog.data.products || []).map((product, index) => (
          <details key={catalog.id + '-' + index}>
            <summary>
              <strong>{product.name}</strong>
              {product.model && ' · ' + product.model}
              <span class="badge">{product.components?.length || 0} 个部件 · 待核对</span>
            </summary>
            <p>
              资料来源：{catalog.project_name || '当前项目'} · {catalog.data.source_title || '产品资料'}
              {catalog.data.file_url && (
                <>
                  {' '}
                  · <a href={catalog.data.file_url}>下载原件</a>
                </>
              )}
            </p>
            <p>
              <b>产品依据：</b>
              {product.quote}
            </p>
            {(product.components || []).map((component, i) => (
              <article key={i} class="catalog-component">
                <h4>
                  {component.name}
                  {component.model && ' · ' + component.model}
                </h4>
                <p>
                  <b>部件依据：</b>
                  {component.quote}
                </p>
                <dl class="field-list">
                  {(component.attributes || []).map((attribute, j) => (
                    <div key={j}>
                      <dt>
                        {attribute.kind === 'performance' ? '性能' : '规格'} · {attribute.name}
                      </dt>
                      <dd>
                        {attribute.value}
                        <small>原文：{attribute.quote}</small>
                      </dd>
                    </div>
                  ))}
                </dl>
                {!component.attributes?.length && <p>资料没有可核对的规格或性能数值。</p>}
              </article>
            ))}
          </details>
        )),
      )}
    </section>
  );
}
