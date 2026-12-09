/**
 * app.js —— 页面逻辑与渲染
 *
 * 设计要点：
 * 1. 单一数据源 state.words，任何修改都走 commit()：先写 localStorage，再重绘。
 * 2. 渲染全部使用 createElement + textContent，绝不把用户输入拼进 innerHTML（防 XSS）。
 * 3. 初始化时严格区分「从未保存过」和「已保存空数组」，后者不会重新导入初始数据。
 */
(function (global) {
  'use strict';

  var Validator = global.WordValidator;
  var Storage = global.WordStorage;
  var IO = global.WordIO;

  var INITIAL_DATA_URL = '../data/vocabulary.json';

  /** 全部单词（完整数据，不受搜索影响） */
  var state = {
    words: [],
    keyword: '',
    editingKey: null,   // 正在编辑的原单词键（新增时为 null）
    pendingDeleteKey: null,
    dataError: null     // localStorage 损坏时的错误信息；非 null 表示处于错误状态
  };

  var dom = {};

  function $(id) { return document.getElementById(id); }

  function cacheDom() {
    dom.count = $('word-count');
    dom.filterHint = $('filter-hint');
    dom.search = $('search-input');
    dom.addBtn = $('add-btn');
    dom.exportBtn = $('export-btn');
    dom.importBtn = $('import-btn');
    dom.importFile = $('import-file');
    dom.messageBar = $('message-bar');
    dom.list = $('word-list');
    dom.emptyState = $('empty-state');
    dom.dataErrorPanel = $('data-error-panel');
    dom.dataErrorReason = $('data-error-reason');
    dom.dataErrorRaw = $('data-error-raw');

    dom.formModal = $('form-modal');
    dom.formTitle = $('form-title');
    dom.form = $('word-form');
    dom.fieldWord = $('field-word');
    dom.fieldMeaning = $('field-meaning');
    dom.fieldPos = $('field-pos');
    dom.fieldExample = $('field-example');
    dom.formError = $('form-error');
    dom.formCancel = $('form-cancel');

    dom.confirmModal = $('confirm-modal');
    dom.confirmText = $('confirm-text');
    dom.confirmCancel = $('confirm-cancel');
    dom.confirmOk = $('confirm-ok');
  }

  /* ---------------- 提示条 ---------------- */

  /**
   * 显示一条全局提示。真实结果才提示：成功只在数据确实写入后给出。
   * @param {'success'|'error'|'info'} type
   * @param {string} text
   */
  function showMessage(type, text) {
    dom.messageBar.className = 'message-bar is-' + type;
    dom.messageBar.textContent = text;
    dom.messageBar.hidden = false;
  }

  function clearMessage() {
    dom.messageBar.hidden = true;
    dom.messageBar.textContent = '';
  }

  /* ---------------- 渲染 ---------------- */

  function matchesKeyword(record, keyword) {
    if (keyword === '') return true;
    var key = keyword.toLowerCase();
    return record.word.toLowerCase().indexOf(key) !== -1 ||
           record.meaning.toLowerCase().indexOf(key) !== -1;
  }

  function createCard(record) {
    var card = document.createElement('article');
    card.className = 'card';

    var head = document.createElement('div');
    head.className = 'card-head';

    var word = document.createElement('span');
    word.className = 'word';
    word.textContent = record.word;   // textContent：用户输入不会被当作 HTML 执行

    var pos = document.createElement('span');
    pos.className = 'pos';
    pos.textContent = record.partOfSpeech;

    head.appendChild(word);
    head.appendChild(pos);

    var meaning = document.createElement('div');
    meaning.className = 'meaning';
    meaning.textContent = record.meaning;

    var example = document.createElement('p');
    example.className = 'example';
    example.textContent = record.example;

    var actions = document.createElement('div');
    actions.className = 'card-actions';

    var editBtn = document.createElement('button');
    editBtn.type = 'button';
    editBtn.className = 'btn btn-small';
    editBtn.textContent = '编辑';
    editBtn.addEventListener('click', function () { openEdit(record); });

    var deleteBtn = document.createElement('button');
    deleteBtn.type = 'button';
    deleteBtn.className = 'btn btn-small btn-danger';
    deleteBtn.textContent = '删除';
    deleteBtn.addEventListener('click', function () { openDeleteConfirm(record); });

    actions.appendChild(editBtn);
    actions.appendChild(deleteBtn);

    card.appendChild(head);
    card.appendChild(meaning);
    card.appendChild(example);
    card.appendChild(actions);

    return card;
  }

  function render() {
    // 双保险：任何情况下都只把数组交给 filter，绝不让 null/undefined 导致崩溃
    var words = Array.isArray(state.words) ? state.words : [];
    var keyword = Validator.clean(state.keyword);
    var visible = words.filter(function (record) {
      return matchesKeyword(record, keyword);
    });

    // 清空列表（只移除子节点，不使用 innerHTML）
    while (dom.list.firstChild) {
      dom.list.removeChild(dom.list.firstChild);
    }
    visible.forEach(function (record) {
      dom.list.appendChild(createCard(record));
    });

    dom.count.textContent = String(words.length);

    if (keyword === '') {
      dom.filterHint.hidden = true;
      dom.filterHint.textContent = '';
    } else {
      dom.filterHint.hidden = false;
      dom.filterHint.textContent = '搜索“' + keyword + '”，匹配 ' + visible.length + ' 个';
    }

    if (state.dataError) {
      // 损坏状态：列表空白，原因与恢复入口由专门的错误面板呈现
      dom.emptyState.hidden = false;
      dom.emptyState.textContent = '本地数据异常，词库暂不可用。请按上方提示导入备份恢复。';
    } else if (words.length === 0) {
      dom.emptyState.hidden = false;
      dom.emptyState.textContent = '词库是空的。点击「+ 新增单词」添加，或用「导入 JSON」恢复数据。';
    } else if (visible.length === 0) {
      dom.emptyState.hidden = false;
      dom.emptyState.textContent = '没有找到与“' + keyword + '”匹配的单词。';
    } else {
      dom.emptyState.hidden = true;
      dom.emptyState.textContent = '';
    }
  }

  /* ---------------- 数据损坏错误状态 ---------------- */

  /**
   * 进入数据损坏状态：显示醒目错误面板，说明原始数据未被清除，
   * 并给出唯一恢复方式（导入备份 JSON）。此状态不写 localStorage。
   */
  function enterDataError(reason) {
    state.dataError = reason || '本地数据异常';
    state.words = [];

    dom.dataErrorReason.textContent = state.dataError;

    // 只读展示原始内容，用 textContent 防止损坏数据里的 HTML 被执行
    var raw = Storage.getRaw();
    dom.dataErrorRaw.textContent = raw === null ? '（无法读取原始内容）' : raw;

    dom.dataErrorPanel.hidden = false;
    render();
    showMessage('error', '本地数据异常：' + state.dataError + '。原始数据未被清除，请导入备份恢复。');
  }

  /** 恢复成功后退出错误状态，恢复正常操作 */
  function exitDataError() {
    state.dataError = null;
    dom.dataErrorPanel.hidden = true;
    dom.dataErrorReason.textContent = '';
    dom.dataErrorRaw.textContent = '';
  }

  /* ---------------- 提交数据变更 ---------------- */

  /**
   * 统一的写入入口：先落 localStorage，成功后才更新内存数据并重绘。
   * 写入失败时内存数据保持不变，页面不会显示虚假的成功。
   * @param {Object[]} nextWords
   * @param {string} successText
   */
  function commit(nextWords, successText) {
    var result = Storage.save(nextWords);
    if (!result.ok) {
      showMessage('error', result.error);
      return false;
    }
    state.words = nextWords;
    render();
    showMessage('success', successText);
    return true;
  }

  /* ---------------- 新增 / 编辑 ---------------- */

  function openForm(title, record) {
    dom.formTitle.textContent = title;
    dom.fieldWord.value = record ? record.word : '';
    dom.fieldMeaning.value = record ? record.meaning : '';
    dom.fieldPos.value = record ? record.partOfSpeech : '';
    dom.fieldExample.value = record ? record.example : '';
    dom.formError.hidden = true;
    dom.formError.textContent = '';
    dom.formModal.hidden = false;
    dom.fieldWord.focus();
  }

  function openAdd() {
    // 损坏状态下禁止新增：否则 commit 会用空词库覆盖用户尚未决定如何处理的原始数据
    if (state.dataError) {
      showMessage('error', '本地数据异常，暂不能新增。请先导入备份恢复，或清除本机数据后重新开始。');
      return;
    }
    state.editingKey = null;
    openForm('新增单词', null);
  }

  function openEdit(record) {
    state.editingKey = Validator.wordKey(record.word);
    openForm('编辑单词', record);
  }

  function closeForm() {
    dom.formModal.hidden = true;
    state.editingKey = null;
  }

  function readForm() {
    return {
      word: dom.fieldWord.value,
      meaning: dom.fieldMeaning.value,
      partOfSpeech: dom.fieldPos.value,
      example: dom.fieldExample.value
    };
  }

  function showFormError(text) {
    dom.formError.textContent = text;
    dom.formError.hidden = false;
  }

  /**
   * 提交新增或编辑。校验未通过时弹窗保持打开，原数据不受影响。
   * @param {Event} event
   */
  function handleFormSubmit(event) {
    event.preventDefault();

    var raw = readForm();
    var checked = Validator.validateRecord(raw);
    if (!checked.ok) {
      showFormError(checked.errors.join('；'));
      return;
    }
    var record = checked.record;   // 字段已去首尾空格
    var key = Validator.wordKey(record.word);

    // 重复检查：编辑时要排除「自己原来那个单词」
    var conflict = state.words.some(function (item) {
      return Validator.wordKey(item.word) === key &&
             Validator.wordKey(item.word) !== state.editingKey;
    });
    if (conflict) {
      showFormError('英文单词 “' + record.word + '” 已存在，不能重复（不区分大小写）');
      return;
    }

    if (state.editingKey === null) {
      // 新增
      var withNew = state.words.concat([record]);
      if (commit(withNew, '已新增单词 “' + record.word + '”，当前共 ' + withNew.length + ' 个')) {
        closeForm();
      }
    } else {
      // 编辑：替换原记录；英文若未改动，保持原顺序与大小写写法由用户输入决定
      var updated = state.words.map(function (item) {
        return Validator.wordKey(item.word) === state.editingKey ? record : item;
      });
      if (commit(updated, '已保存对 “' + record.word + '” 的修改')) {
        closeForm();
      }
    }
  }

  /* ---------------- 删除 ---------------- */

  function openDeleteConfirm(record) {
    state.pendingDeleteKey = Validator.wordKey(record.word);
    dom.confirmText.textContent = '确定要删除单词 “' + record.word + '”（' + record.meaning + '）吗？删除后无法恢复。';
    dom.confirmModal.hidden = false;
    dom.confirmCancel.focus();
  }

  function closeDeleteConfirm() {
    dom.confirmModal.hidden = true;
    state.pendingDeleteKey = null;
  }

  function handleDeleteConfirmed() {
    if (state.pendingDeleteKey === null) {
      closeDeleteConfirm();
      return;
    }
    var target = state.words.filter(function (item) {
      return Validator.wordKey(item.word) === state.pendingDeleteKey;
    })[0];
    if (!target) {
      closeDeleteConfirm();
      return;
    }
    var remaining = state.words.filter(function (item) {
      return Validator.wordKey(item.word) !== state.pendingDeleteKey;
    });
    var ok = commit(remaining, '已删除单词 “' + target.word + '”，当前共 ' + remaining.length + ' 个');
    if (ok) {
      closeDeleteConfirm();
    }
  }

  /* ---------------- 搜索 ---------------- */

  function handleSearchInput() {
    state.keyword = dom.search.value;
    render();
  }

  /* ---------------- 导出 ---------------- */

  function handleExport() {
    var text = IO.serialize(state.words);
    var fileName = IO.buildFileName(new Date());
    try {
      IO.download(text, fileName);
      showMessage('success', '已导出 ' + state.words.length + ' 个单词到 ' + fileName);
    } catch (e) {
      showMessage('error', '导出失败：' + e.message);
    }
  }

  /* ---------------- 导入 ---------------- */

  /**
   * 导入流程：读取 → 完整校验 → 通过后一次性替换。
   * 任何一步失败都直接返回，不修改 state.words，也不写 localStorage。
   * @param {File} file
   */
  function handleImportFile(file) {
    if (!file) return;

    IO.readFile(file).then(function (text) {
      var parsed = IO.parseImport(text);

      if (!parsed.ok) {
        var shown = parsed.errors.slice(0, 3).join('；');
        if (parsed.errors.length > 3) {
          shown += '（共 ' + parsed.errors.length + ' 处问题）';
        }
        showMessage('error', '导入失败，原数据未改动。' + shown);
        return;
      }

      // 只有全部校验通过，才替换数据。
      // 若当前处于损坏状态，这次合法导入就是用户选择的恢复方式：
      // commit 会先把新数据写入 localStorage（覆盖损坏内容），再恢复正常界面。
      var wasCorrupted = !!state.dataError;
      if (commit(parsed.records,
          wasCorrupted
            ? '已从备份恢复 ' + parsed.records.length + ' 个单词，损坏数据已被替换'
            : '已成功导入 ' + parsed.records.length + ' 个单词（来自 ' + file.name + '）')) {
        if (wasCorrupted) {
          exitDataError();
          render();   // 以正常状态重绘，移除损坏提示
        }
      }
    }).catch(function (error) {
      showMessage('error', '导入失败，原数据未改动。' + error.message);
    }).then(function () {
      // 允许重复选择同一个文件
      dom.importFile.value = '';
    });
  }

  /* ---------------- 初始化 ---------------- */

  /**
   * 首次使用时从 data/vocabulary.json 导入初始数据，并立刻写入 localStorage。
   * 只有在「从未保存过」时才走这里；保存过空数组的情况不会重新导入。
   * @returns {Promise}
   */
  function loadInitialData() {
    return fetch(INITIAL_DATA_URL)
      .then(function (response) {
        if (!response.ok) throw new Error('HTTP ' + response.status);
        return response.text();
      })
      .then(function (text) {
        var parsed = IO.parseImport(text);
        if (!parsed.ok) {
          throw new Error('初始数据文件不合法：' + parsed.errors.join('；'));
        }
        return parsed.records;
      });
  }

  function init() {
    cacheDom();
    bindEvents();

    var stored = Storage.load();

    if (!stored.available) {
      render();
      showMessage('error', stored.error || '本地存储不可用');
      return;
    }

    // 严格区分三种情况：
    // 1. 从未保存过（initialized=false，records 本来就是 null）→ 走下方首次导入
    // 2. 已保存且合法（initialized=true，records 是数组，含空数组）→ 走下方恢复
    // 3. corrupted=true，或「声称已保存却拿不到数组」→ 错误状态，绝不覆盖原始数据
    if (stored.corrupted || (stored.initialized && !Array.isArray(stored.records))) {
      // 数据损坏（或任何非预期地拿不到数组）：进入错误状态。
      // 关键点：不重新导入初始词库、不写 localStorage、不清除原始数据。
      enterDataError(stored.error || '本地数据结构不正确');
      return;
    }

    if (stored.initialized) {
      // 已经保存过，且数据合法：直接用本地数据（包括空数组）
      state.words = stored.records;
      render();
      showMessage('info', '已从本机保存的数据恢复，共 ' + state.words.length + ' 个单词');
      return;
    }

    // 从未保存过：首次导入初始数据
    showMessage('info', '首次使用，正在导入初始词库…');
    loadInitialData().then(function (records) {
      var saved = Storage.save(records);
      state.words = records;
      render();
      if (saved.ok) {
        showMessage('success', '首次打开，已从 data/vocabulary.json 导入 ' + records.length + ' 个单词并保存到本机');
      } else {
        showMessage('error', '初始数据已加载，但保存到本机失败：' + saved.error);
      }
    }).catch(function (error) {
      state.words = [];
      render();
      showMessage('error',
        '无法读取初始词库（' + error.message + '）。请通过本地服务器打开本页：在项目根目录运行 ' +
        'python -m http.server 8000，然后访问 http://localhost:8000/frontend/index.html');
    });
  }

  function bindEvents() {
    dom.search.addEventListener('input', handleSearchInput);

    dom.addBtn.addEventListener('click', openAdd);
    dom.form.addEventListener('submit', handleFormSubmit);
    dom.formCancel.addEventListener('click', closeForm);

    dom.confirmCancel.addEventListener('click', closeDeleteConfirm);
    dom.confirmOk.addEventListener('click', handleDeleteConfirmed);

    dom.exportBtn.addEventListener('click', handleExport);
    dom.importBtn.addEventListener('click', function () {
      dom.importFile.value = '';
      dom.importFile.click();
    });
    dom.importFile.addEventListener('change', function () {
      var file = dom.importFile.files && dom.importFile.files[0];
      handleImportFile(file);
    });

    // 点击遮罩关闭弹窗
    dom.formModal.addEventListener('click', function (event) {
      if (event.target === dom.formModal) closeForm();
    });
    dom.confirmModal.addEventListener('click', function (event) {
      if (event.target === dom.confirmModal) closeDeleteConfirm();
    });

    // Esc 关闭弹窗；Tab 焦点锁定在当前弹窗内，避免跑到背景按钮上误触
    document.addEventListener('keydown', function (event) {
      if (event.key === 'Escape') {
        if (!dom.confirmModal.hidden) { closeDeleteConfirm(); return; }
        if (!dom.formModal.hidden) { closeForm(); return; }
        return;
      }

      if (event.key !== 'Tab') return;

      var activeModal = !dom.confirmModal.hidden ? dom.confirmModal
                      : (!dom.formModal.hidden ? dom.formModal : null);
      if (!activeModal) return;

      var focusables = activeModal.querySelectorAll('button, input, textarea');
      if (focusables.length === 0) return;

      var first = focusables[0];
      var last = focusables[focusables.length - 1];

      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    });
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }

  // 暴露只读调试句柄，方便在浏览器控制台核对状态
  global.__wordApp = {
    getWords: function () { return state.words.slice(); },
    hasDataError: function () { return !!state.dataError; },
    clearMessage: clearMessage
  };
})(window);
