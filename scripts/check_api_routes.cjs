// Compare statically resolvable Vue API calls with a FastAPI OpenAPI schema.
const fs = require('node:fs');
const { parse } = require('../frontend/node_modules/@babel/parser');
const spec = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const normalize = (s) => s.split('?')[0].replace(/\{[^}]+\}/g, '*');
const routes = new Set(
  Object.entries(spec.paths).flatMap(([url, methods]) =>
    Object.keys(methods).map((m) => m.toUpperCase() + ' ' + normalize(url)),
  ),
);
const seen = new Set(),
  missing = new Set(),
  unresolved = new Set();
for (const file of fs.readdirSync('frontend/src').filter((f) => /\.jsx?$/.test(f))) {
  const source = fs.readFileSync('frontend/src/' + file, 'utf8');
  const vars = new Map();
  function variants(n) {
    switch (n.type) {
      case 'StringLiteral':
        return [n.value];
      case 'TemplateLiteral':
        return [n.quasis.map((q) => q.value.cooked).join('*')];
      case 'Identifier':
        return vars.get(n.name) || ['*'];
      case 'MemberExpression':
        if (n.property.name === 'value') return vars.get(n.object.name) || ['*'];
        break;
      case 'CallExpression':
        if (n.callee.name === 'computed') return variants(n.arguments[0].body);
        if (n.callee.name === 'path') return variants(n.arguments[0]).map((x) => '/projects/*' + x);
        break;
      case 'ConditionalExpression':
        return [...variants(n.consequent), ...variants(n.alternate)];
      case 'BinaryExpression':
        if (n.operator === '+')
          return variants(n.left).flatMap((left) => variants(n.right).map((right) => left + right));
        break;
    }
    return ['*'];
  }
  function visit(n) {
    if (!n || typeof n.type !== 'string') return;
    if (n.type === 'VariableDeclarator' && n.init && n.id.type === 'Identifier') {
      const values = variants(n.init);
      if (values.every((s) => s.startsWith('/'))) vars.set(n.id.name, values);
    }
    if (n.type === 'CallExpression') {
      const call = n.callee.name || n.callee.property?.name;
      if (call === 'request' || (file === 'App.jsx' && ['api', 'post', 'remove', 'gen'].includes(call))) {
        const [url, body, method] = n.arguments;
        const arg = source.slice(url.start, url.end);
        const verb = method
          ? variants(method)[0]
          : call === 'remove'
            ? 'DELETE'
            : body || ['post', 'gen'].includes(call)
              ? 'POST'
              : 'GET';
        if (arg === 'path(p)' || (call === 'post' && arg === 'p')) return;
        for (const raw of variants(url)) {
          if (!raw.startsWith('/') || verb === '*') {
            unresolved.add(file + ' ' + arg);
            continue;
          }
          const key =
            verb + ' /api' + (['post', 'remove', 'gen'].includes(call) ? '/projects/*' : '') + normalize(raw);
          seen.add(key);
          if (!routes.has(key)) missing.add(file + ' ' + key);
        }
      }
    }
    for (const child of Object.values(n)) Array.isArray(child) ? child.forEach(visit) : visit(child);
  }
  visit(parse(source, { sourceType: 'module', plugins: ['jsx'] }).program);
}
console.log(seen.size, 'unique request patterns;', routes.size, 'backend operations');
console.log('Unresolved', [...unresolved]);
console.log('Unmatched', [...missing]);
if (missing.size || unresolved.size) process.exitCode = 1;
