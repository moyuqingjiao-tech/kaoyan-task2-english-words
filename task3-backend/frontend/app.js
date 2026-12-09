/* 第三关前端：所有数据操作都通过 HTTP API，页面不内置任何正式单词数据。 */
(function () {
  'use strict';

  var state = { words: [], keyword: '', editingId: null, pendingId: null };
  var dom = {};

  function $(id) { return document.getElementById(id); }

  function showMessage(type, text) {
    dom.message.className = 'message is-' + type;
    dom.message.textContent = text;
    dom.message.hidden = false;
  }
  function clearMessage() { dom.message.hidden = true; dom.message.textContent = ''; }

  /** 统一 API 请求；错误信息来自后端 detail，不展示堆栈。 */
  async function api(path, options) {
    var response;
    try {
      response = await fetch(path, options);
    } catch (e) {
      throw new Error('无法连接后端服务，请确认服务已启动（' + e.message + '）');
    }
    var text = await response.text();
    var body = null;
    if (text) {
      try { body = JSON.parse(text); } catch (e) { body = null; }
    }
    if (!response.ok) {
      var detail = body && body.detail ? body.detail : ('HTTP ' + response.status);
      throw new Error(detail);
    }
    return body;
  }

  function createCard(item) {
    var card = document.createElement('article');
    card.className = 'card';
    var head = document.createElement('div');
    head.className = 'card-head';
    var word = document.createElement('span');
    word.className = 'word';
    word.textContent = item.word;           // textContent：用户输入不会被当作 HTML 执行
    var pos = document.createElement('span');
    pos.className = 'pos';
    pos.textContent = item.part_of_speech;
    head.appendChild(word);
    head.appendChild(pos);
    var meaning = document.createElement('div');
    meaning.className = 'meaning';
    meaning.textContent = item.meaning;
    var example = document.createElement('p');
    example.className = 'example';
    example.textContent = item.example;
    var actions = document.createElement('div');
    actions.className = 'card-actions';
    var edit = document.createElement('button');
    edit.type = 'button';
    edit.textContent = '编辑';
    edit.addEventListener('click', function () { openForm(item); });
    var del = document.createElement('button');
    del.type = 'button';
    del.className = 'danger';
    del.textContent = '删除';
    del.addEventListener('click', function () { openConfirm(item); });
    actions.appendChild(edit);
    actions.appendChild(del);
    card.appendChild(head);
    card.appendChild(meaning);
    card.appendChild(example);
    card.appendChild(actions);
    return card;
  }

  function render() {
    while (dom.list.firstChild) dom.list.removeChild(dom.list.firstChild);
    state.words.forEach(function (item) { dom.list.appendChild(createCard(item)); });
    dom.count.textContent = String(state.words.length);
    if (state.words.length === 0) {
      dom.empty.hidden = false;
      dom.empty.textContent = state.keyword
        ? '没有找到匹配的单词。'
        : '数据库里还没有单词，点击「+ 新增单词」开始。';
    } else {
      dom.empty.hidden = true;
      dom.empty.textContent = '';
    }
  }

  async function loadWords(quiet) {
    var query = state.keyword ? ('?q=' + encodeURIComponent(state.keyword)) : '';
    try {
      var data = await api('/api/words' + query);
      state.words = data.words;
      render();
      if (!quiet) {
        if (!state.keyword) clearMessage();
        else showMessage('info', '搜索“' + state.keyword + '”，匹配 ' + data.count + ' 个');
      }
      return true;
    } catch (e) {
      state.words = [];
      render();
      showMessage('error', '加载数据失败：' + e.message);
      return false;
    }
  }

  function openForm(item) {
    state.editingId = item ? item.id : null;
    dom.formTitle.textContent = item ? '编辑单词' : '新增单词';
    dom.fieldWord.value = item ? item.word : '';
    dom.fieldMeaning.value = item ? item.meaning : '';
    dom.fieldPos.value = item ? item.part_of_speech : '';
    dom.fieldExample.value = item ? item.example : '';
    dom.formError.hidden = true;
    dom.formError.textContent = '';
    dom.formModal.hidden = false;
    dom.fieldWord.focus();
  }
  function closeForm() { dom.formModal.hidden = true; state.editingId = null; }

  function openConfirm(item) {
    state.pendingId = item.id;
    dom.confirmText.textContent = '确定要删除单词 “' + item.word + '”（' + item.meaning + '）吗？删除后数据库中将不再保留该记录。';
    dom.confirmModal.hidden = false;
    dom.confirmCancel.focus();
  }
  function closeConfirm() { dom.confirmModal.hidden = true; state.pendingId = null; }

  function readForm() {
    return {
      word: dom.fieldWord.value,
      meaning: dom.fieldMeaning.value,
      part_of_speech: dom.fieldPos.value,
      example: dom.fieldExample.value
    };
  }

  async function submitForm(event) {
    event.preventDefault();
    var payload = readForm();
    var isEdit = state.editingId !== null;
    var path = isEdit ? ('/api/words/' + state.editingId) : '/api/words';
    var method = isEdit ? 'PUT' : 'POST';
    try {
      await api(path, {
        method: method,
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      });
      closeForm();
      var ok = await loadWords(true);
      if (ok) showMessage('success', isEdit ? '修改已保存到数据库' : '新增成功，已写入数据库');
    } catch (e) {
      dom.formError.hidden = false;
      dom.formError.textContent = e.message;
    }
  }

  async function confirmDelete() {
    var id = state.pendingId;
    if (id === null) { closeConfirm(); return; }
    try {
      await api('/api/words/' + id, { method: 'DELETE' });
      closeConfirm();
      var ok = await loadWords(true);
      if (ok) showMessage('success', '已删除，数据库中记录已移除');
    } catch (e) {
      showMessage('error', '删除失败：' + e.message);
      closeConfirm();
    }
  }

  function bindEvents() {
    dom.search.addEventListener('input', function () {
      state.keyword = dom.search.value.trim();
      loadWords();
    });
    dom.addBtn.addEventListener('click', function () { openForm(null); });
    dom.form.addEventListener('submit', submitForm);
    dom.formCancel.addEventListener('click', closeForm);
    dom.confirmCancel.addEventListener('click', closeConfirm);
    dom.confirmOk.addEventListener('click', confirmDelete);

    // 弹窗内 Tab 焦点锁定，避免误触背景按钮
    document.addEventListener('keydown', function (event) {
      if (event.key === 'Escape') {
        if (!dom.confirmModal.hidden) { closeConfirm(); return; }
        if (!dom.formModal.hidden) { closeForm(); }
        return;
      }
      if (event.key !== 'Tab') return;
      var modal = !dom.confirmModal.hidden ? dom.confirmModal : (!dom.formModal.hidden ? dom.formModal : null);
      if (!modal) return;
      var items = modal.querySelectorAll('button, input, textarea');
      if (!items.length) return;
      var first = items[0], last = items[items.length - 1];
      if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus(); }
      else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus(); }
    });
  }

  function init() {
    dom.count = $('word-count');
    dom.search = $('search-input');
    dom.addBtn = $('add-btn');
    dom.message = $('message-bar');
    dom.list = $('word-list');
    dom.empty = $('empty-state');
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
    bindEvents();
    showMessage('info', '正在从后端 API 加载数据…');
    loadWords();
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
