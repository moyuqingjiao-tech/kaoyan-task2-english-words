/**
 * 逻辑层单元检查（Node 运行，不依赖浏览器）
 * 用法：node _deliverables/logic-check.js
 * 只覆盖 validator / storage / io 的纯逻辑，不替代浏览器实测。
 */
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const root = path.join(__dirname, '..', 'frontend', 'js');
const source = ['validator.js', 'storage.js', 'io.js']
  .map((f) => fs.readFileSync(path.join(root, f), 'utf8'))
  .join('\n');

// 造一个最小的 window / localStorage 沙箱
const store = new Map();
const sandbox = {
  window: null,
  localStorage: {
    getItem: (k) => (store.has(k) ? store.get(k) : null),
    setItem: (k, v) => store.set(k, String(v)),
    removeItem: (k) => store.delete(k)
  },
  Blob: class {},
  URL: { createObjectURL: () => '', revokeObjectURL: () => {} },
  document: { createElement: () => ({ style: {} }), body: { appendChild() {}, removeChild() {} } },
  FileReader: class {},
  setTimeout: () => {}
};
sandbox.window = sandbox;
vm.createContext(sandbox);
vm.runInContext(source, sandbox);

const V = sandbox.WordValidator;
const S = sandbox.WordStorage;
const I = sandbox.WordIO;

let pass = 0;
let fail = 0;
function check(name, cond) {
  if (cond) { pass++; console.log('PASS  ' + name); }
  else { fail++; console.log('FAIL  ' + name); }
}

/* ---------- validator ---------- */
check('clean 去除首尾空格', V.clean('  apple  ') === 'apple');
check('wordKey 忽略大小写', V.wordKey(' ORANGE ') === 'orange');

const okRec = V.validateRecord({ word: ' orange ', meaning: ' 橙子 ', partOfSpeech: ' 名词 ', example: ' I like oranges. ' });
check('单条校验通过并去空格',
  okRec.ok && okRec.record.word === 'orange' && okRec.record.meaning === '橙子' &&
  okRec.record.partOfSpeech === '名词' && okRec.record.example === 'I like oranges.');

check('空字段被拒绝', !V.validateRecord({ word: 'a', meaning: '  ', partOfSpeech: 'n.', example: 'x' }).ok);
check('缺字段被拒绝', !V.validateRecord({ word: 'a', meaning: 'b', partOfSpeech: 'n.' }).ok);
check('非字符串字段被拒绝', !V.validateRecord({ word: 1, meaning: 'b', partOfSpeech: 'n.', example: 'x' }).ok);
check('非对象被拒绝', !V.validateRecord('apple').ok);

check('列表重复（大小写不同）被拒绝',
  !V.validateList([
    { word: 'apple', meaning: '苹果', partOfSpeech: 'n.', example: 'a' },
    { word: 'APPLE', meaning: '苹果2', partOfSpeech: 'n.', example: 'b' }
  ]).ok);

check('列表含一条非法则整体拒绝', (() => {
  const r = V.validateList([
    { word: 'apple', meaning: '苹果', partOfSpeech: 'n.', example: 'a' },
    { word: 'book', meaning: '', partOfSpeech: 'n.', example: 'b' }
  ]);
  return !r.ok && r.records === undefined;
})());

check('extractList 支持 {words:[]}', V.extractList({ words: [] }).ok);
check('extractList 支持裸数组', V.extractList([]).ok);
check('extractList 拒绝其他结构', !V.extractList({ list: [] }).ok);

/* ---------- storage：区分 null 与 "[]" ---------- */
check('未保存过 → initialized=false', S.load().initialized === false && S.load().records === null);

const five = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'data', 'vocabulary.json'), 'utf8')).words;
S.save(five);
check('保存后 initialized=true 且 5 条', (() => { const r = S.load(); return r.initialized && r.records.length === 5; })());

S.save([]);
const empty = S.load();
check('保存空数组 → initialized 仍为 true 且 records 为空数组',
  empty.initialized === true && Array.isArray(empty.records) && empty.records.length === 0);

store.set(S.STORAGE_KEY, '{not json');
check('损坏数据被识别为 corrupted=true', (() => {
  const r = S.load();
  return r.initialized && r.corrupted === true && r.records === null && !!r.error;
})());
check('读取损坏数据时原始内容未被改动', S.getRaw() === '{not json');
check('正常数据 corrupted=false', (() => {
  S.save(five);
  const r = S.load();
  return r.corrupted === false && Array.isArray(r.records);
})());

store.set(S.STORAGE_KEY, JSON.stringify({ words: [{ word: 'a', meaning: '', partOfSpeech: 'n.', example: 'x' }] }));
const badRaw = S.getRaw();
check('字段不全的本地数据被识别为 corrupted=true', (() => {
  const r = S.load();
  return r.corrupted === true && r.records === null && !!r.error;
})());
check('字段不全时原始内容未被改动', S.getRaw() === badRaw);

store.set(S.STORAGE_KEY, JSON.stringify({ foo: 1 }));
check('结构不合法的本地数据被识别为 corrupted=true', S.load().corrupted === true);

store.set(S.STORAGE_KEY, '[]');
check('裸数组结构合法（非损坏）', S.load().corrupted === false && S.load().records.length === 0);

/* ---------- app.js 初始化三态判断（回归断言） ---------- */
const appSrc = fs.readFileSync(path.join(root, 'app.js'), 'utf8');
const guard = appSrc.match(/if \((stored\.corrupted[^\n]*)\) \{/);
if (!guard) {
  check('能读取 app.js 初始化损坏判断条件', false);
} else {
  const expr = guard[1];
  const decide = (stored) => vm.runInNewContext('(' + expr + ')', { stored, Array });
  check('未保存过（initialized=false, records=null）不进入损坏状态',
    decide({ corrupted: false, initialized: false, records: null }) === false);
  check('已保存合法数据（含空数组）不进入损坏状态',
    decide({ corrupted: false, initialized: true, records: [] }) === false &&
    decide({ corrupted: false, initialized: true, records: five }) === false);
  check('corrupted=true 仍进入损坏状态（保护能力未删除）',
    decide({ corrupted: true, initialized: true, records: null }) === true);
  check('已保存却拿不到数组仍进入损坏状态（防御性保留）',
    decide({ corrupted: false, initialized: true, records: null }) === true);
}

/* ---------- io ---------- */
check('serialize 输出可读 JSON 且含完整字段', (() => {
  const text = I.serialize(five);
  const obj = JSON.parse(text);
  return text.indexOf('\n  ') !== -1 && obj.words.length === 5 &&
    ['word', 'meaning', 'partOfSpeech', 'example'].every((k) => k in obj.words[0]);
})());

check('导出后再解析能完整恢复', I.parseImport(I.serialize(five)).records.length === 5);

check('非法 JSON 文本被拒绝', !I.parseImport('{ "words": [ ').ok);
check('空文件被拒绝', !I.parseImport('   ').ok);
check('结构不对被拒绝', !I.parseImport('{"list":[]}').ok);
check('含重复单词的 JSON 被拒绝', (() => {
  const r = I.parseImport(JSON.stringify({ words: [
    { word: 'cat', meaning: '猫', partOfSpeech: 'n.', example: 'a' },
    { word: 'Cat', meaning: '猫', partOfSpeech: 'n.', example: 'b' }
  ] }));
  return !r.ok && r.errors.length > 0;
})());
check('含空字段的 JSON 被拒绝', !I.parseImport(JSON.stringify({ words: [
  { word: 'cat', meaning: '', partOfSpeech: 'n.', example: 'a' }
] })).ok);
check('合法空数组可被解析', I.parseImport('{"words": []}').ok);

check('文件名格式', /^vocabulary-\d{4}-\d{2}-\d{2}\.json$/.test(I.buildFileName(new Date(2026, 11, 9))));

console.log('\n结果：' + pass + ' 通过，' + fail + ' 失败');
process.exit(fail === 0 ? 0 : 1);
