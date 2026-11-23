/* MM.editor: Markdown toolbar, write/preview tabs and «درج در متن» for the article editor (docs/08-ui-modules.md).
   The text stays plain Markdown in the textarea; everything here only edits that string. */
(function (MM) {
  "use strict";

  var TABLE = "| ویژگی | مقدار |\n| --- | --- |\n| نمونه | نمونه |\n";
  var LISTS = /^([-*+]|\d+\.)\s+/;
  var HEADINGS = /^#{1,6}\s+/;
  var LINES = {
    h2: { prefix: function () { return "## "; }, has: /^##\s+/, strip: HEADINGS },
    h3: { prefix: function () { return "### "; }, has: /^###\s+/, strip: HEADINGS },
    ul: { prefix: function () { return "- "; }, has: /^[-*+]\s+/, strip: LISTS },
    ol: { prefix: function (n) { return n + ". "; }, has: /^\d+\.\s+/, strip: LISTS },
    quote: { prefix: function () { return "> "; }, has: /^>\s?/, strip: /^>\s?/ },
  };

  function area() { return document.querySelector("textarea[data-md-target]"); }

  function put(el, text, from, to, selFrom, selTo) {
    el.value = el.value.slice(0, from) + text + el.value.slice(to);
    el.focus();
    el.setSelectionRange(selFrom, selTo);
    el.dispatchEvent(new Event("input", { bubbles: true }));
  }

  function gap(before, after) {
    var lead = !before || /\n\n$/.test(before) ? "" : /\n$/.test(before) ? "\n" : "\n\n";
    var tail = !after || /^\n\n/.test(after) ? "" : /^\n/.test(after) ? "\n" : "\n\n";
    return [lead, tail];
  }

  function wrap(el, mark, placeholder) {
    var start = el.selectionStart;
    var end = el.selectionEnd;
    var chosen = el.value.slice(start, end) || placeholder;
    put(el, mark + chosen + mark, start, end, start + mark.length, start + mark.length + chosen.length);
  }

  function lines(el, rule) {
    var value = el.value;
    var from = value.lastIndexOf("\n", el.selectionStart - 1) + 1;
    var to = value.indexOf("\n", el.selectionEnd);
    if (to === -1) to = value.length;
    var rows = value.slice(from, to).split("\n");
    var filled = rows.filter(function (row) { return row.trim() !== ""; });
    var allSet = filled.length > 0 && filled.every(function (row) { return rule.has.test(row); });
    var n = 0;
    var next = rows.map(function (row) {
      if (row.trim() === "") return row;
      n += 1;
      return allSet ? row.replace(rule.has, "") : rule.prefix(n) + row.replace(rule.strip, "");
    }).join("\n");
    put(el, next, from, to, from, from + next.length);
  }

  function link(el) {
    var start = el.selectionStart;
    var end = el.selectionEnd;
    var label = el.value.slice(start, end) || "متن لینک";
    var url = "https://";
    var urlStart = start + label.length + 3; /* after «[label](» */
    put(el, "[" + label + "](" + url + ")", start, end, urlStart, urlStart + url.length);
  }

  function table(el) {
    var pos = el.selectionEnd;
    var around = gap(el.value.slice(0, pos), el.value.slice(pos));
    put(el, around[0] + TABLE + around[1], pos, pos, pos + around[0].length + 2, pos + around[0].length + 7);
  }

  function run(name) {
    var el = area();
    if (!el) return;
    if (LINES[name]) lines(el, LINES[name]);
    else if (name === "bold") wrap(el, "**", "متن پررنگ");
    else if (name === "link") link(el);
    else if (name === "table") table(el);
  }

  function insertImage(button) {
    var el = area();
    if (!el) return;
    var item = button.closest("li");
    var field = item && item.querySelector("input[name='alt']");
    var alt = field ? field.value.replace(/[\[\]\n]/g, " ").trim() : "";
    var start = el.selectionStart;
    var end = el.selectionEnd;
    var around = gap(el.value.slice(0, start), el.value.slice(end));
    var text = around[0] + "![" + alt + "](img:" + button.getAttribute("data-md-image") + ")" + around[1];
    put(el, text, start, end, start + text.length, start + text.length);
    if (alt) MM.ui.toast("عکس در متن درج شد", { level: "success" });
    else MM.ui.toast("عکس درج شد؛ متن جایگزین آن را بنویسید", { level: "warning" });
  }

  function showPane(tab) {
    var scope = tab.closest("[data-md-editor]");
    var name = tab.getAttribute("data-md-tab");
    scope.querySelectorAll("[data-md-tab]").forEach(function (item) {
      var on = item.getAttribute("data-md-tab") === name;
      item.classList.toggle("tab-active", on);
      item.setAttribute("aria-selected", on ? "true" : "false");
    });
    scope.querySelectorAll("[data-md-pane]").forEach(function (pane) {
      pane.classList.toggle("hidden", pane.getAttribute("data-md-pane") !== name);
    });
  }

  document.addEventListener("click", function (event) {
    var target = event.target.closest ? event.target : null;
    if (!target) return;
    var action = target.closest("[data-md-action]");
    if (action) { run(action.getAttribute("data-md-action")); return; }
    var image = target.closest("[data-md-image]");
    if (image) { insertImage(image); return; }
    var tab = target.closest("[data-md-tab]");
    if (tab) showPane(tab);
  });

  /* Ctrl/Cmd + B and K; by physical key so a Persian layout works too */
  document.addEventListener("keydown", function (event) {
    var el = event.target;
    if (!el.matches || !el.matches("textarea[data-md-target]") || !(event.ctrlKey || event.metaKey)) return;
    if (event.code === "KeyB") { event.preventDefault(); run("bold"); }
    else if (event.code === "KeyK") { event.preventDefault(); run("link"); }
  });

  MM.editor = { run: run };
})(window.MM);
