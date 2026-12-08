(function () {
  "use strict";
  if (window.__quizoraTofaasCardLoaded) {
    var existing = document.getElementById("quizora-tofaas-fab");
    if (existing) existing.style.display = "flex";
    return;
  }
  window.__quizoraTofaasCardLoaded = true;

  var scriptEl = document.currentScript;
  var defaultApi =
    location.hostname === "127.0.0.1" || location.hostname === "localhost"
      ? location.origin
      : "https://api.quizora.online";
  var API_BASE = (
    window.QUIZORA_TOFAAS_API ||
    (scriptEl && scriptEl.getAttribute("data-api")) ||
    defaultApi
  ).replace(/\/+$/, "");

  var css = [
    "#quizora-tofaas-fab{position:fixed;bottom:18px;right:18px;z-index:2147483647;display:flex;align-items:center;gap:8px;padding:11px 16px;border-radius:999px;border:1.5px solid rgba(129,140,248,.65);background:linear-gradient(135deg,#312e81 0%,#4f46e5 100%);color:#fff;font-family:'Cairo','Segoe UI',Tahoma,sans-serif;font-weight:900;font-size:14px;cursor:pointer;box-shadow:0 10px 28px rgba(49,46,129,.55);direction:rtl;user-select:none}",
    "#quizora-tofaas-fab:active{transform:scale(.96)}",
    "#quizora-tofaas-banner{position:fixed;bottom:72px;left:50%;transform:translateX(-50%);width:min(520px,calc(100vw - 24px));z-index:2147483647;display:none;flex-direction:column;gap:8px;padding:14px 16px;border-radius:16px;background:linear-gradient(160deg,#0f172a 0%,#1e1b4b 100%);color:#f8fafc;border:1.5px solid rgba(74,222,128,.6);box-shadow:0 18px 45px rgba(2,6,23,.7);font-family:'Cairo','Segoe UI',Tahoma,sans-serif;direction:rtl;text-align:center}",
    "#quizora-tofaas-banner.is-error{border-color:rgba(248,113,113,.65)}",
    ".qz-tf-top{display:flex;align-items:center;justify-content:space-between;font-size:12px;color:#cbd5e1}",
    ".qz-tf-close{background:rgba(255,255,255,.12);color:#fff;border:0;border-radius:7px;width:24px;height:24px;cursor:pointer;font-size:14px;line-height:1}",
    ".qz-tf-num{font-size:22px;font-weight:900;color:#4ade80}",
    "#quizora-tofaas-banner.is-error .qz-tf-num{color:#fca5a5;font-size:17px}",
    ".qz-tf-ans{font-size:13.5px;font-weight:700;background:rgba(30,41,59,.9);padding:9px 11px;border-radius:10px;max-height:110px;overflow:auto;word-break:break-word;direction:auto;text-align:start;white-space:pre-wrap}",
    ".qz-tf-meta{font-size:11px;color:#94a3b8}",
    ".qz-tf-highlight{outline:4px solid #22c55e !important;box-shadow:0 0 0 6px rgba(34,197,94,.28) !important;border-radius:12px !important}"
  ].join("");

  var style = document.createElement("style");
  style.textContent = css;
  document.head.appendChild(style);

  var fab = document.createElement("button");
  fab.id = "quizora-tofaas-fab";
  fab.type = "button";
  fab.innerHTML = "<span>⚡</span><span id='qz-fab-lbl'>احصل على الإجابة</span>";
  document.body.appendChild(fab);

  var banner = document.createElement("div");
  banner.id = "quizora-tofaas-banner";
  banner.innerHTML = [
    '<div class="qz-tf-top"><span>QUIZORA · مساعد توفاس</span><button type="button" class="qz-tf-close" id="qz-tf-close">×</button></div>',
    '<div class="qz-tf-num" id="qz-tf-num"></div>',
    '<div class="qz-tf-ans" id="qz-tf-ans"></div>',
    '<div class="qz-tf-meta" id="qz-tf-meta"></div>'
  ].join("");
  document.body.appendChild(banner);

  document.getElementById("qz-tf-close").onclick = function () {
    banner.style.display = "none";
  };

  function isVisible(el) {
    if (!el || el.closest("#quizora-tofaas-fab") || el.closest("#quizora-tofaas-banner")) return false;
    var r = el.getBoundingClientRect();
    return r.width > 0 && r.height > 0;
  }

  function cleanChoiceText(el) {
    var codeEl = el.querySelector("pre, code");
    var txt = codeEl ? codeEl.innerText : (el.innerText || el.textContent || "");
    return String(txt).replace(/\r\n/g, "\n").replace(/^[\(\[]?[1-6A-Da-dأ-د][\)\].:\-]\s*/, "").trim();
  }

  function imgToBase64(img) {
    try {
      var w = img.naturalWidth || img.width;
      var h = img.naturalHeight || img.height;
      if (!w || !h) return "";
      var canvas = document.createElement("canvas");
      canvas.width = w;
      canvas.height = h;
      var ctx = canvas.getContext("2d");
      ctx.fillStyle = "#ffffff";
      ctx.fillRect(0, 0, w, h);
      ctx.drawImage(img, 0, 0, w, h);
      return canvas.toDataURL("image/png");
    } catch (e) {
      return "";
    }
  }

  function findTofaasImageCards() {
    // البحث عن صور الأسئلة والاختيارات في واجهة TOFAAS
    var imgs = Array.prototype.slice.call(document.querySelectorAll("img")).filter(function (img) {
      if (!isVisible(img)) return false;
      var r = img.getBoundingClientRect();
      if (r.width < 90 || r.height < 35) return false;
      if (img.closest("header, nav")) return false;
      return true;
    });
    if (imgs.length < 4) return null;

    var numbered = [];
    var nonNumbered = [];

    imgs.forEach(function (img) {
      var card = img.closest("div[class*='cursor-pointer'], button, label, div.rounded-xl, div.rounded-lg, div.border");
      // الصعود لأقرب حاوية فيها رقم 1..4 فقط
      var probe = img.parentElement;
      var foundNum = null;
      var foundCard = null;
      for (var d = 0; d < 5 && probe && probe !== document.body; d++) {
        var directNum = null;
        var spans = probe.querySelectorAll("span, div, p");
        for (var i = 0; i < spans.length; i++) {
          var t = (spans[i].innerText || "").trim();
          if (/^[1-4]$/.test(t) && spans[i].children.length === 0) {
            directNum = parseInt(t, 10);
            break;
          }
        }
        var nestedImgs = probe.querySelectorAll("img").length;
        if (directNum && nestedImgs === 1) {
          foundNum = directNum;
          foundCard = probe;
          break;
        }
        probe = probe.parentElement;
      }
      if (foundNum && foundCard) {
        numbered.push({ num: foundNum, card: foundCard, img: img });
      } else {
        nonNumbered.push({ img: img, card: card || img.parentElement });
      }
    });

    if (numbered.length >= 2) {
      // إزالة التكرار لنفس الرقم وترتيب 1..4
      var byNum = {};
      numbered.forEach(function (item) {
        if (!byNum[item.num]) byNum[item.num] = item;
      });
      var ordered = [1, 2, 3, 4].map(function (n) { return byNum[n]; }).filter(Boolean);
      if (ordered.length >= 2) {
        var qImg = nonNumbered.length ? nonNumbered[0].img : null;
        return {
          questionImg: qImg,
          choiceCards: ordered.map(function (o) { return o.card; }),
          choiceImgs: ordered.map(function (o) { return o.img; })
        };
      }
    }
    return null;
  }

  function extractQuestionAndChoices() {
    document.querySelectorAll(".qz-tf-highlight").forEach(function (el) {
      el.classList.remove("qz-tf-highlight");
    });

    // 1) أولوية لنمط TOFAAS المصوّر (كروت 1..4 بداخلها صور)
    var imgMode = findTofaasImageCards();
    if (imgMode) {
      var qHeader = "";
      var hCandidates = document.querySelectorAll("h1, h2, h3, .bg-blue-900, .bg-indigo-900, [class*='header']");
      for (var i = 0; i < hCandidates.length; i++) {
        var txt = (hCandidates[i].innerText || "").trim();
        if (txt && /حدد|اختر|البرنامج|الناتج|output|program/i.test(txt) && txt.length < 150) {
          qHeader = txt;
          break;
        }
      }
      return {
        question: qHeader,
        code: "",
        choices: [],
        question_image: imgMode.questionImg ? imgToBase64(imgMode.questionImg) : "",
        choice_images: imgMode.choiceImgs.map(imgToBase64),
        choiceEls: imgMode.choiceCards
      };
    }

    // 2) النمط النصي المعتاد
    var choiceEls = [];
    var selectors = [
      "[data-choice]",
      ".choice-card",
      ".choice-item",
      ".answer-option",
      ".option-item",
      "[role='radio']",
      "label:has(input[type='radio'])",
      ".choices li",
      ".options li"
    ];
    for (var s = 0; s < selectors.length; s++) {
      try {
        var found = Array.prototype.slice.call(document.querySelectorAll(selectors[s])).filter(isVisible);
        if (found.length >= 2 && found.length <= 6) {
          choiceEls = found;
          break;
        }
      } catch (_) {}
    }

    if (choiceEls.length < 2) {
      var radios = Array.prototype.slice.call(document.querySelectorAll("input[type='radio']")).filter(isVisible);
      if (radios.length >= 2) {
        choiceEls = radios.map(function (r) {
          return r.closest("label, li, div") || r.parentElement;
        });
      }
    }

    var choices = choiceEls.map(cleanChoiceText).filter(Boolean);
    var qParts = [];
    var qBox = document.querySelector(".question-box, .exam-question, [data-question-box]");
    if (qBox && !qBox.closest("#quizora-tofaas-banner")) {
      qParts.push((qBox.innerText || "").trim());
    } else {
      var qTitle = document.querySelector(".question-text, #question-text, [data-question], h2, h3");
      if (qTitle && isVisible(qTitle)) qParts.push((qTitle.innerText || "").trim());
      var qOut = document.querySelector(".expected-output, .output-box");
      if (qOut && isVisible(qOut)) qParts.push((qOut.innerText || "").trim());
    }
    var question = qParts.filter(Boolean).join("\n");
    var codeNodes = Array.prototype.slice.call(document.querySelectorAll(".question-box pre, .exam-question pre, #q-code")).filter(isVisible);
    var code = codeNodes.map(function (c) { return (c.innerText || "").trim(); }).filter(Boolean).join("\n");

    return { question: question, code: code, choices: choices, question_image: "", choice_images: [], choiceEls: choiceEls };
  }

  var lbl = document.getElementById("qz-fab-lbl");
  var numEl = document.getElementById("qz-tf-num");
  var ansEl = document.getElementById("qz-tf-ans");
  var metaEl = document.getElementById("qz-tf-meta");

  fab.onclick = function () {
    var payload = extractQuestionAndChoices();
    var hasImgs = payload.choice_images && payload.choice_images.filter(Boolean).length >= 2;
    if (!payload.choices.length && !hasImgs) {
      banner.style.display = "flex";
      banner.classList.add("is-error");
      numEl.textContent = "لم يتم العثور على اختيارات في الصفحة";
      ansEl.textContent = "تأكد من ظهور السؤال والاختيارات الأربعة.";
      metaEl.textContent = "";
      return;
    }

    fab.disabled = true;
    lbl.textContent = "جاري قراءة وحل السؤال...";
    banner.classList.remove("is-error");

    fetch(API_BASE + "/api/tofaas/solve", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        question: payload.question,
        code: payload.code,
        choices: payload.choices,
        question_image: payload.question_image || "",
        choice_images: payload.choice_images || []
      })
    })
      .then(function (r) { return r.json(); })
      .then(function (data) {
        banner.style.display = "flex";
        if (!data || !data.ok) {
          banner.classList.add("is-error");
          numEl.textContent = "تعذر الحل";
          ansEl.textContent = (data && data.error) || "حدث خطأ أثناء التحليل";
          metaEl.textContent = "";
          return;
        }
        banner.classList.remove("is-error");
        numEl.textContent = "الإجابة رقم: " + data.choice_number;
        ansEl.textContent = data.answer_text;
        metaEl.textContent = "الدقة: " + (data.confidence || "عالية") + " · " + (data.method || "");
        var targetEl = payload.choiceEls[data.choice_number - 1];
        if (targetEl) targetEl.classList.add("qz-tf-highlight");
      })
      .catch(function () {
        banner.style.display = "flex";
        banner.classList.add("is-error");
        numEl.textContent = "تعذر الاتصال بالسيرفر";
        ansEl.textContent = "تأكد من تشغيل سيرفر QUIZORA.";
        metaEl.textContent = "";
      })
      .finally(function () {
        fab.disabled = false;
        lbl.textContent = "احصل على الإجابة";
      });
  };
})();
