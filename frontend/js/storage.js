/**
 * storage.js —— localStorage 持久化
 *
 * 关键点：必须能区分「从来没有保存过」和「保存过，但存的是空数组」。
 * localStorage.getItem() 在「没有这个键」时返回 null，
 * 而存了空数组时返回字符串 "[]" —— 两者严格区分，绝不混用。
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
   * 读取本地数据
   * @returns {{available: boolean, initialized: boolean, records: Object[]|null, error: string|null}}
   *   available=false    localStorage 完全不可用
   *   initialized=false  从未保存过（getItem 返回 null）
   *   initialized=true   保存过；records 可能是空数组 —— 这是合法状态，不会重新导入初始数据
   */
  function load() {
    if (!isAvailable()) {
      return { available: false, initialized: false, records: null, error: '浏览器禁用了本地存储（localStorage），数据无法保存' };
    }

    var raw;
    try {
      raw = global.localStorage.getItem(STORAGE_KEY);
    } catch (e) {
      return { available: false, initialized: false, records: null, error: '读取本地存储失败：' + e.message };
    }

    // 关键分支：null = 从未保存过；任何字符串（包括 "[]"）= 保存过
    if (raw === null) {
      return { available: true, initialized: false, records: null, error: null };
    }

    var parsed;
    try {
      parsed = JSON.parse(raw);
    } catch (e) {
      return { available: true, initialized: true, records: null, error: '本地数据已损坏（不是合法 JSON），已忽略' };
    }

    var extracted = global.WordValidator.extractList(parsed);
    if (!extracted.ok) {
      return { available: true, initialized: true, records: null, error: '本地数据结构不正确，已忽略' };
    }

    var validated = global.WordValidator.validateList(extracted.list);
    if (!validated.ok) {
      return { available: true, initialized: true, records: null, error: '本地数据校验未通过：' + validated.errors[0] };
    }

    return { available: true, initialized: true, records: validated.records, error: null };
  }

  /**
   * 写入本地数据。空数组也会被如实写入，不会被跳过。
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
    load: load,
    save: save
  };
})(window);
