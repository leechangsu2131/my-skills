// 화면 JS 시험용 가짜 화면(시험이 아니라 도우미). innerHTML 을 새로 넣으면 그 안의 칸은 새 것이 된다.
'use strict';
const fs = require('fs');
const path = require('path');
const vm = require('vm');

function element(name = '') {
  const kids = new Map(), listeners = {};
  let html = '';
  return {
    name, value: '', hidden: false, disabled: false, checked: false, textContent: '', isConnected: true,
    dataset: {}, style: {}, listeners, kids, children: [],
    get innerHTML() { return html; },
    set innerHTML(v) { html = String(v); kids.forEach(k => { k.isConnected = false; }); kids.clear(); },
    classList: { add() {}, remove() {}, toggle() {}, contains: () => false },
    addEventListener(n, f) { listeners[n] = f; }, setAttribute() {}, removeAttribute() {},
    querySelector(s) { if (!kids.has(s)) kids.set(s, element(s)); return kids.get(s); }, querySelectorAll: () => [],
    insertBefore() {}, appendChild() {}, append(...x) { this.children.push(...x); }, pause() {}, focus() {}, select() {}, click() {},
  };
}

// 누른 것: closest(selector) 가 주어진 속성에만 걸리는 event
const clickOn = attr => ({ target: { closest: s => (s === `[${attr}]` ? { dataset: {}, disabled: false } : null), matches: () => false } });

function load(file, globals) {
  const context = vm.createContext({ console, Date, Math, JSON, URL, URLSearchParams, Blob, TextEncoder, ...globals });
  vm.runInContext(fs.readFileSync(path.join(__dirname, '..', 'web', file), 'utf8'), context, { filename: file });
  return context;
}

const settle = async () => { for (let i = 0; i < 30; i++) await new Promise(setImmediate); };

module.exports = { element, clickOn, load, settle };
