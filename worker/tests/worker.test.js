import test from "node:test";
import assert from "node:assert/strict";
import { isChallenge, isVimmOffline, parseDownloadForm } from "../src/index.js";

const ITEM = "https://vimm.net/vault/148091";

test("detects the official Vault offline notice", () => {
  assert.equal(
    isVimmOffline("<p>Downloads in The Vault will continue to be offline while work is finished.</p>"),
    true
  );
});

test("does not treat a normal homepage as an outage", () => {
  assert.equal(isVimmOffline("<p>Welcome to the PlayStation 3 Vault.</p>"), false);
});

test("a later restoration update overrides the older offline notice", () => {
  const homepage = [
    "<p>Downloads in The Vault will continue to be offline while work is finished.</p>",
    "<p>Update: The Vault has been scrubbed and all files are back online.</p>"
  ].join("");
  assert.equal(isVimmOffline(homepage), false);
});

test("a newer offline update overrides an older restoration update", () => {
  const homepage = [
    "<p>Update: The Vault has been scrubbed and all files are back online.</p>",
    "<p>Update: Downloads in The Vault are temporarily offline again.</p>"
  ].join("");
  assert.equal(isVimmOffline(homepage), true);
});

test("detects an explicit Cloudflare challenge page", () => {
  assert.equal(isChallenge("<title>Just a moment...</title><div id='cf-chl-widget'></div>"), true);
});

test("extracts Vimm's real POST form fields", () => {
  const html = [
    '<form id="dl-form" action="//dl3.vimm.net/" method="POST">',
    '<input type="hidden" name="mediaId" value="146281">',
    '<input type="hidden" name="token" value="fresh-token-value">',
    '<button type="submit">Download</button>',
    '</form>'
  ].join("");
  const parsed = parseDownloadForm(html, ITEM);
  assert.equal(parsed.ok, true);
  assert.equal(parsed.action, "https://dl3.vimm.net/");
  assert.deepEqual(parsed.fields, [
    ["mediaId", "146281"],
    ["token", "fresh-token-value"]
  ]);
});

test("keeps HTML-encoded hidden fields intact", () => {
  const html = '<form id="dl-form" method="post" action="https://dl3.vimm.net/">' +
    '<input type="hidden" name="mediaId" value="123">' +
    '<input type="hidden" name="token" value="abc&amp;def==">' +
    '</form>';
  const parsed = parseDownloadForm(html, ITEM);
  assert.equal(parsed.ok, true);
  assert.equal(parsed.fields[1][1], "abc&def==");
});

test("rejects a form that posts to a non-Vimm host", () => {
  const html = '<form id="dl-form" method="post" action="https://evil.example/">' +
    '<input type="hidden" name="mediaId" value="123">' +
    '<input type="hidden" name="token" value="abc">' +
    '</form>';
  assert.deepEqual(parseDownloadForm(html, ITEM), {
    ok: false,
    reason: "untrusted-action"
  });
});

test("rejects forms that do not contain both official required fields", () => {
  const html = '<form id="dl-form" method="post" action="//dl3.vimm.net/">' +
    '<input type="hidden" name="mediaId" value="123">' +
    '</form>';
  assert.deepEqual(parseDownloadForm(html, ITEM), {
    ok: false,
    reason: "missing-required-fields"
  });
});

test("refuses any form that asks for a CAPTCHA token", () => {
  const html = '<form id="dl-form" method="post" action="//dl3.vimm.net/">' +
    '<input type="hidden" name="mediaId" value="123">' +
    '<input type="hidden" name="token" value="abc">' +
    '<input type="hidden" name="cf-turnstile-response" value="">' +
    '</form>';
  assert.deepEqual(parseDownloadForm(html, ITEM), {
    ok: false,
    reason: "human-verification-required"
  });
});

test("rejects duplicate form field names", () => {
  const html = '<form id="dl-form" method="post" action="//dl3.vimm.net/">' +
    '<input type="hidden" name="mediaId" value="123">' +
    '<input type="hidden" name="mediaId" value="456">' +
    '<input type="hidden" name="token" value="abc">' +
    '</form>';
  assert.deepEqual(parseDownloadForm(html, ITEM), {
    ok: false,
    reason: "duplicate-field"
  });
});
