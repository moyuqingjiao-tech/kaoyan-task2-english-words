/**
 * validator.js —— 数据校验（纯函数，不依赖 DOM）
 *
 * 所有进入系统的数据（新增、编辑、导入、localStorage 读取）都必须经过这里，
 * 保证系统内部只存放「结构合法、字段非空、英文不重复」的数据。
 */
(function (global) {
  'use strict';

  /** 必填字段 */
  var REQUIRED_FIELDS = ['word', 'meaning', 'partOfSpeech', 'example'];

  /** 字段中文名，用于错误提示 */
  var FIELD_LABELS = {
    word: '英文单词',
    meaning: '中文释义',
    partOfSpeech: '词性',
    example: '英文例句'
  };

  /**
   * 去除首尾空白；非字符串一律视为空字符串
   * @param {*} value
   * @returns {string}
   */
  function clean(value) {
    return typeof value === 'string' ? value.trim() : '';
  }

  /**
   * 英文单词唯一键：去首尾空格 + 转小写
   * @param {string} word
   * @returns {string}
   */
  function wordKey(word) {
    return clean(word).toLowerCase();
  }

  /**
   * 校验并规范化单条记录
   * @param {*} raw 原始对象
   * @returns {{ok: boolean, record?: Object, errors: string[]}}
   */
  function validateRecord(raw) {
    var errors = [];

    if (!raw || typeof raw !== 'object' || Array.isArray(raw)) {
      return { ok: false, errors: ['记录必须是对象'] };
    }

    var record = {};
    for (var i = 0; i < REQUIRED_FIELDS.length; i++) {
      var field = REQUIRED_FIELDS[i];
      var label = FIELD_LABELS[field];

      if (!(field in raw)) {
        errors.push('缺少字段 ' + field + '（' + label + '）');
        continue;
      }
      if (typeof raw[field] !== 'string') {
        errors.push('字段 ' + field + '（' + label + '）必须是字符串');
        continue;
      }

      var value = clean(raw[field]);
      if (value === '') {
        errors.push('字段 ' + field + '（' + label + '）不能为空');
        continue;
      }
      record[field] = value;
    }

    if (errors.length > 0) {
      return { ok: false, errors: errors };
    }
    return { ok: true, record: record, errors: [] };
  }

  /**
   * 校验整个单词数组（导入 / 初始数据 / localStorage 恢复共用）
   * 任何一条不合法，整个数组都判定为非法 —— 绝不「部分导入」。
   *
   * @param {*} rawList
   * @returns {{ok: boolean, records?: Object[], errors: string[]}}
   */
  function validateList(rawList) {
    var errors = [];

    if (!Array.isArray(rawList)) {
      return { ok: false, errors: ['单词列表必须是数组'] };
    }

    var records = [];
    var seen = Object.create(null);

    for (var i = 0; i < rawList.length; i++) {
      var result = validateRecord(rawList[i]);
      var position = '第 ' + (i + 1) + ' 条';

      if (!result.ok) {
        for (var j = 0; j < result.errors.length; j++) {
          errors.push(position + '：' + result.errors[j]);
        }
        continue;
      }

      var key = wordKey(result.record.word);
      if (seen[key]) {
        errors.push(position + '：英文单词 "' + result.record.word + '" 与 ' + seen[key] + ' 重复（不区分大小写）');
        continue;
      }

      seen[key] = position;
      records.push(result.record);
    }

    if (errors.length > 0) {
      return { ok: false, errors: errors };
    }
    return { ok: true, records: records, errors: [] };
  }

  /**
   * 从导入文件的 JSON 结构中取出单词数组
   * 支持两种写法：{"words": [...]} 或直接 [...]
   *
   * @param {*} parsed
   * @returns {{ok: boolean, list?: Array, errors: string[]}}
   */
  function extractList(parsed) {
    if (Array.isArray(parsed)) {
      return { ok: true, list: parsed, errors: [] };
    }
    if (parsed && typeof parsed === 'object' && Array.isArray(parsed.words)) {
      return { ok: true, list: parsed.words, errors: [] };
    }
    return {
      ok: false,
      errors: ['JSON 结构不正确：应为 {"words": [...]} 或直接是数组']
    };
  }

  global.WordValidator = {
    REQUIRED_FIELDS: REQUIRED_FIELDS,
    FIELD_LABELS: FIELD_LABELS,
    clean: clean,
    wordKey: wordKey,
    validateRecord: validateRecord,
    validateList: validateList,
    extractList: extractList
  };
})(window);
