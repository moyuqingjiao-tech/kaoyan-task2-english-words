/* 第四关前端：所有数据经 HTTP API 读写，渲染一律 textContent，不拼 innerHTML */
(function () {
  'use strict';

  var $ = function (id) { return document.getElementById(id); };

  function el(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function showMessage(node, kind, text) {
    node.hidden = false;
    node.className = 'message ' + kind;
    node.textContent = text;
  }

  function hideMessage(node) { node.hidden = true; }

  async function api(path, options) {
    var opts = options || {};
    var res;
    try {
      res = await fetch(path, {
        method: opts.method || 'GET',
        headers: opts.body ? { 'Content-Type': 'application/json' } : undefined,
        body: opts.body ? JSON.stringify(opts.body) : undefined
      });
    } catch (err) {
      throw new Error('无法连接后端服务，请确认服务已启动（' + err.message + '）');
    }
    var data = null;
    try { data = await res.json(); } catch (e) { data = null; }
    if (!res.ok) {
      var detail = (data && data.detail) || ('HTTP ' + res.status);
      var error = new Error(detail);
      error.code = data && data.code;
      throw error;
    }
    return data;
  }

  /* ---------- 档案 ---------- */
  async function loadProfile() {
    try {
      var data = await api('/api/profile');
      renderProfile(data.profile, data.version);
    } catch (err) {
      $('word-list').textContent = '档案加载失败：' + err.message;
    }
  }

  function renderProfile(profile, version) {
    $('profile-version').textContent = '版本 v' + version;
    var words = profile.known_vocabulary || [];
    $('word-count').textContent = words.length;
    var box = $('word-list');
    box.textContent = '';
    words.forEach(function (w) { box.appendChild(el('span', 'chip', w)); });

    var rules = profile.grammar_whitelist || [];
    $('rule-count').textContent = rules.length;
    var list = $('rule-list');
    list.textContent = '';
    rules.forEach(function (r) {
      var li = el('li', null, r.rule ? r.name + '：' + r.rule : r.name);
      list.appendChild(li);
    });
  }

  /* ---------- 健康检查 ---------- */
  async function loadHealth() {
    try {
      var data = await api('/api/health');
      var llm = data.llm || {};
      $('health').textContent = '服务 ' + data.status +
        '｜模型 ' + (llm.model || '未知') +
        '｜密钥 ' + (llm.api_key_configured ? '已配置' : '未配置（使用免密钥网关）') +
        '｜档案 v' + ((data.profile && data.profile.version) || 0);
    } catch (err) {
      $('health').textContent = '服务不可用：' + err.message;
    }
  }

  /* ---------- 校验结果渲染 ---------- */
  function renderChecks(container, payload) {
    container.textContent = '';
    var vocab = payload.vocabulary || {};
    var grammar = payload.grammar || {};

    var vocabPanel = el('div', 'panel ' + (vocab.passed ? 'ok' : 'bad'));
    var vocabHead = el('div');
    vocabHead.appendChild(el('span', 'badge ' + (vocab.passed ? 'ok' : 'bad'), vocab.passed ? '词汇通过' : '词汇未通过'));
    vocabHead.appendChild(el('span', null, '检查 ' + (vocab.checked_words || 0) + ' 个词'));
    vocabPanel.appendChild(vocabHead);
    if (vocab.passed && vocab.new_words && vocab.new_words.length) {
      vocabPanel.appendChild(el('div', null, '额度内新词：' + vocab.new_words.join('、')));
    }
    if (vocab.out_of_scope && vocab.out_of_scope.length) {
      var ul = el('ul');
      vocab.out_of_scope.slice(0, 12).forEach(function (item) {
        ul.appendChild(el('li', null, item.word + '（第 ' + (item.sentence_index + 1) + ' 句，位置 ' + item.position + '）：' + item.reason));
      });
      vocabPanel.appendChild(ul);
    }
    if (vocab.manual_review && vocab.manual_review.length) {
      var mul = el('ul');
      vocab.manual_review.slice(0, 12).forEach(function (item) {
        mul.appendChild(el('li', null, item.word + '：' + item.reason));
      });
      vocabPanel.appendChild(el('div', null, '需人工确认：'));
      vocabPanel.appendChild(mul);
    }
    container.appendChild(vocabPanel);

    var gKind = grammar.status === 'passed' ? 'ok' : (grammar.status === 'manual_review' ? 'warn' : 'bad');
    var gLabel = grammar.status === 'passed' ? '语法通过' : (grammar.status === 'manual_review' ? '语法需人工复核' : '语法越界');
    var gPanel = el('div', 'panel ' + gKind);
    gPanel.appendChild(el('span', 'badge ' + gKind, gLabel));
    if (grammar.issues && grammar.issues.length) {
      var gul = el('ul');
      grammar.issues.slice(0, 10).forEach(function (item) {
        gul.appendChild(el('li', null, '第 ' + (item.sentence_index + 1) + ' 句：' + item.detail));
      });
      gPanel.appendChild(gul);
    }
    if (grammar.manual_review && grammar.manual_review.length) {
      var gul2 = el('ul');
      grammar.manual_review.slice(0, 10).forEach(function (item) {
        gul2.appendChild(el('li', null, '第 ' + (item.sentence_index + 1) + ' 句：' + item.detail));
      });
      gPanel.appendChild(gul2);
    }
    container.appendChild(gPanel);
  }

  function messageKind(status) {
    if (status === 'passed') return 'ok';
    if (status === 'manual_review') return 'warn';
    return 'bad';
  }

  /* ---------- 生成 ---------- */
  $('gen-form').addEventListener('submit', async function (event) {
    event.preventDefault();
    var btn = $('gen-btn');
    btn.disabled = true;
    btn.textContent = '生成中…';
    hideMessage($('gen-message'));
    $('gen-result').hidden = true;
    try {
      var data = await api('/api/reading/generate', {
        method: 'POST',
        body: {
          topic: $('topic').value.trim(),
          target_length: parseInt($('target-length').value, 10) || 5,
          new_word_count: parseInt($('new-word-count').value, 10) || 0
        }
      });
      showMessage($('gen-message'), messageKind(data.status), data.message);
      $('result-title').textContent = data.title;
      $('result-content').textContent = data.content;
      $('result-model').textContent = data.model;
      $('result-repairs').textContent = data.repair_attempts + ' 次';
      $('result-real').textContent = data.real_model ? '真实模型' : 'Mock（非真实模型）';
      renderChecks($('checks'), data);
      $('gen-result').hidden = false;
    } catch (err) {
      showMessage($('gen-message'), 'bad', '生成失败：' + err.message);
    } finally {
      btn.disabled = false;
      btn.textContent = '生成并校验';
    }
  });

  /* ---------- 校验 ---------- */
  $('val-form').addEventListener('submit', async function (event) {
    event.preventDefault();
    var btn = $('val-btn');
    btn.disabled = true;
    btn.textContent = '检查中…';
    hideMessage($('val-message'));
    $('val-checks').textContent = '';
    try {
      var data = await api('/api/reading/validate', {
        method: 'POST',
        body: { title: $('val-title').value.trim(), content: $('val-content').value.trim() }
      });
      showMessage($('val-message'), messageKind(data.status), data.message);
      renderChecks($('val-checks'), data);
    } catch (err) {
      showMessage($('val-message'), 'bad', '检查失败：' + err.message);
    } finally {
      btn.disabled = false;
      btn.textContent = '独立检查';
    }
  });

  /* ---------- 导入导出 ---------- */
  $('export-btn').addEventListener('click', async function () {
    try {
      var data = await api('/api/profile/export');
      $('import-box').value = JSON.stringify(data, null, 2);
      showMessage($('io-message'), 'ok', '已导出到下方文本框，可复制保存');
    } catch (err) {
      showMessage($('io-message'), 'bad', '导出失败：' + err.message);
    }
  });

  $('import-btn').addEventListener('click', async function () {
    var text = $('import-box').value.trim();
    if (!text) { showMessage($('io-message'), 'bad', '请先粘贴档案 JSON'); return; }
    var payload;
    try { payload = JSON.parse(text); } catch (e) {
      showMessage($('io-message'), 'bad', '不是合法 JSON，原档案未改动');
      return;
    }
    try {
      var data = await api('/api/profile/import', { method: 'POST', body: payload });
      renderProfile(data.profile, data.version);
      showMessage($('io-message'), 'ok', data.message);
    } catch (err) {
      showMessage($('io-message'), 'bad', '导入失败：' + err.message + '（原档案未改动）');
    }
  });

  loadHealth();
  loadProfile();
})();
