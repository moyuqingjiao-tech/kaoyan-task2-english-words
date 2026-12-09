/**
 * io.js —— JSON 导入导出
 *
 * 导入原则：先完整校验，通过后一次性替换。
 * 校验失败时原数据原封不动 —— 绝不允许「先清空再检查」。
 */
(function (global) {
  'use strict';

  /** 生成导出文件名，如 vocabulary-2026-12-09.json */
  function buildFileName(date) {
    var d = date || new Date();
    var pad = function (n) { return n < 10 ? '0' + n : String(n); };
    return 'vocabulary-' + d.getFullYear() + '-' + pad(d.getMonth() + 1) + '-' + pad(d.getDate()) + '.json';
  }

  /**
   * 把当前单词序列化为规范、可读的 JSON 文本
   * @param {Object[]} records
   * @returns {string}
   */
  function serialize(records) {
    return JSON.stringify({ words: records }, null, 2) + '\n';
  }

  /**
   * 触发浏览器下载
   * @param {string} text
   * @param {string} fileName
   */
  function download(text, fileName) {
    var blob = new Blob([text], { type: 'application/json;charset=utf-8' });
    var url = URL.createObjectURL(blob);
    var link = document.createElement('a');
    link.href = url;
    link.download = fileName;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    // 释放对象 URL（延迟，避免下载被中断）
    setTimeout(function () { URL.revokeObjectURL(url); }, 1000);
  }

  /**
   * 解析并校验导入文本 —— 只读操作，不接触任何现有数据
   * @param {string} text
   * @returns {{ok: boolean, records?: Object[], errors: string[]}}
   */
  function parseImport(text) {
    if (typeof text !== 'string' || text.trim() === '') {
      return { ok: false, errors: ['文件内容为空'] };
    }

    var parsed;
    try {
      parsed = JSON.parse(text);
    } catch (e) {
      return { ok: false, errors: ['JSON 格式错误：' + e.message] };
    }

    var extracted = global.WordValidator.extractList(parsed);
    if (!extracted.ok) {
      return { ok: false, errors: extracted.errors };
    }

    var validated = global.WordValidator.validateList(extracted.list);
    if (!validated.ok) {
      return { ok: false, errors: validated.errors };
    }

    return { ok: true, records: validated.records, errors: [] };
  }

  /**
   * 读取 File 对象为文本
   * @param {File} file
   * @returns {Promise<string>}
   */
  function readFile(file) {
    return new Promise(function (resolve, reject) {
      var reader = new FileReader();
      reader.onload = function () { resolve(String(reader.result)); };
      reader.onerror = function () { reject(new Error('读取文件失败')); };
      reader.readAsText(file, 'utf-8');
    });
  }

  global.WordIO = {
    buildFileName: buildFileName,
    serialize: serialize,
    download: download,
    parseImport: parseImport,
    readFile: readFile
  };
})(window);
