'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const { isOneWeekLabel, pickOneWeekNoticeButtons, dismissOneWeekNotices } = require('../extension/initial-notice-dismisser.js');

test('1주일 다시 보지 않기 문구의 공백·줄바꿈 변형을 알아봄', () => {
  assert.equal(isOneWeekLabel('1주일 보지 않기'), true);
  assert.equal(isOneWeekLabel('일주일\n동안 보지 않기'), true);
  assert.equal(isOneWeekLabel('오늘 하루 보지 않기'), false);
  assert.equal(isOneWeekLabel('확인'), false);
});

test('공지 팝업의 1주일 선택만 고르고 일반 확인·상신 버튼은 무시', () => {
  const notice = {};
  const action = {};
  const picked = pickOneWeekNoticeButtons([
    { text: '1주일 보지 않기', visible: true, disabled: false, container: notice },
    { text: '확인', visible: true, disabled: false, container: notice },
    { text: '1주일 보지 않기', visible: true, disabled: false, container: action },
  ]);
  assert.equal(picked.length, 2);
  assert.equal(picked[0].container, notice);
  assert.equal(picked[1].container, action);
});

test('보이지 않거나 비활성인 선택은 누르지 않음', () => {
  const popup = {};
  assert.deepEqual(pickOneWeekNoticeButtons([
    { text: '1주일 보지 않기', visible: false, disabled: false, container: popup },
    { text: '1주일 보지 않기', visible: true, disabled: true, container: {} },
  ]), []);
});

test('한 팝업에 같은 선택이 둘이면 모호하므로 누르지 않음', () => {
  const popup = {};
  assert.deepEqual(pickOneWeekNoticeButtons([
    { text: '1주일 보지 않기', visible: true, disabled: false, container: popup },
    { text: '1주일 보지 않기', visible: true, disabled: false, container: popup },
  ]), []);
});

test('공지 컨테이너의 선택은 한 번만 누르고 일반 확인은 그대로 둠', () => {
  const popup = { id: 'loginNoticePopup' };
  const dismissed = { clicks: 0, textContent: '1주일 보지 않기', isConnected: true, parentElement: popup, click() { this.clicks++; }, getAttribute: () => null };
  const confirm = { clicks: 0, textContent: '확인', isConnected: true, parentElement: popup, click() { this.clicks++; }, getAttribute: () => null };
  const doc = { querySelectorAll: () => [dismissed, confirm] };
  const visible = () => true;
  const seen = new WeakSet();
  assert.equal(dismissOneWeekNotices(doc, seen, visible), 1);
  assert.equal(dismissOneWeekNotices(doc, seen, visible), 0);
  assert.equal(dismissed.clicks, 1);
  assert.equal(confirm.clicks, 0);
});
