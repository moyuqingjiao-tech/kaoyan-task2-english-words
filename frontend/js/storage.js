/**
 * storage.js —— localStorage 持久化
 *
 * 关键点：
 * 1. 必须能区分「从来没有保存过」和「保存过，但存的是空数组」。
 *    localStorage.getItem() 在「没有这个键」时返回 null，
 *    而存了空数组时返回字符串 "[]" —— 两者严格区分，绝不混用。
 * 2. 本地数据损坏（非法 JSON / 结构不合法 / 字段校验失败）时，
 *    只报告错误，绝不修改、清除或用初始数据覆盖原始内容。
 *    是否恢复、何时恢复，完全由用户通过「导入 JSON」决定。
 */
(function (global) {
  'use strict';

  var STORAGE_KEY = 'englishLearningTest.words.v1';

  /** localStorage 是否真的可用（隐私模式 / 禁用 cookie 时可能抛异常） */
  function isAvailable() {
    try {
      var probe = '__elt_probe__';
      global.localStorage.setItem(probe, '1');
      global.localStorage.removeItem(probe);
      return true;
    } catch (e) {
      return false;
    }
  }

  /**
   * 读取本地数据的原始字符串（只读，绝不修改）。
   * 供错误面板展示损坏内容，便于用户确认原始数据仍在。
   * @returns {string|null}
   */
  function getRaw() {
    try {
      return global.localStorage.getItem(STORAGE_KEY);
    } catch (e) {
      return null;
    }
  }

  /**
   * 读取本地数据
   * @returns {{available: boolean, initialized: boolean, corrupted: boolean, records: Object[]|null, error: string|null}}
   *   available=false     localStorage 完全不可用
   *   initialized=false   从未保存过（getItem 返回 null）
   *   corrupted=true      保存过但数据损坏；records 必为 null，调用方必须进入错误状态
   *   initialized=true 且 corrupted=false  保存过且数据合法；records 可能是空数组（合法状态）
   */
  function load() {
    if (!isAvailable()) {
      return {
        available: false, initialized: false, corrupted: false, records: null,
        error: '浏览器禁用了本地存储（localStorage），数据无法保存'
      };
    }

    var raw;
    try {
      raw = global.localStorage.getItem(STORAGE_KEY);
    } catch (e) {
      return {
        available: false, initialized: false, corrupted: false, records: null,
        error: '读取本地存储失败：' + e.message
      };
    }

    // 关键分支：null = 从未保存过；任何字符串（包括 "[]"）= 保存过
    if (raw === null) {
      return { available: true, initialized: false, corrupted: false, records: null, error: null };
    }

    // 以下任何一步失败，都只报告 corrupted，绝不写回 localStorage。
    var parsed;
    try {
      parsed = JSON.parse(raw);
    } catch (e) {
      return {
        available: true, initialized: true, corrupted: true, records: null,
        error: '本地数据不是合法的 JSON 格式（JSON 解析失败）'
      };
    }

    var extracted = global.WordValidator.extractList(parsed);
    if (!extracted.ok) {
      return {
        available: true, initialized: true, corrupted: true, records: null,
        error: '本地数据结构不正确：' + extracted.errors[0]
      };
    }

    var validated = global.WordValidator.validateList(extracted.list);
    if (!validated.ok) {
      return {
        available: true, initialized: true, corrupted: true, records: null,
        error: '本地数据字段校验未通过：' + validated.errors[0]
      };
    }

    return { available: true, initialized: true, corrupted: false, records: validated.records, error: null };
  }

  /**
   * 写入本地数据。空数组也会被如实写入，不会被跳过。
   * 注意：本函数只在用户明确操作（新增/编辑/删除/导入恢复）后由 app.js 调用，
   * 初始化和错误状态都不会调用它。
   * @param {Object[]} records
   * @returns {{ok: boolean, error: string|null}}
   */
  function save(records) {
    if (!isAvailable()) {
      return { ok: false, error: '浏览器禁用了本地存储，数据无法保存' };
    }
    try {
      global.localStorage.setItem(STORAGE_KEY, JSON.stringify({ words: records }));
      return { ok: true, error: null };
    } catch (e) {
      return { ok: false, error: '写入本地存储失败：' + e.message };
    }
  }

  global.WordStorage = {
    STORAGE_KEY: STORAGE_KEY,
    isAvailable: isAvailable,
    getRaw: getRaw,
    load: load,
    save: save
  };
})(window);
