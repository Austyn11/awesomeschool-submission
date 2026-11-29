// 신청 폼의 제출. 페이지를 옮기지 않고 공개 접수 API를 부른다(docs/spec.md 6절).
//
// - 보내는 동안 버튼을 끈다.
// - 400이면 서버가 준 문구를 입력란 옆에 넣고 첫 오류 입력란으로 초점을 옮긴다.
// - 입력란 밖의 오류와 그 밖의 상태 코드는 폼 위의 알림 자리에 보여 준다.
// - 201이면 폼 자리를 접수 완료 안내로 바꾼다.
(function () {
  "use strict";

  var URL = "/api/v1/applications/";
  var FIELDS = ["name", "email", "address", "contact_date", "consented"];
  var SUBMIT_LABEL = "신청하기";
  var SENDING_LABEL = "보내는 중…";

  var container = document.querySelector("[data-application]");
  var form = container && container.querySelector("[data-application-form]");
  if (!form) return;

  var alertBox = form.querySelector("[data-form-alert]");
  var submitButton = form.querySelector("[data-submit]");
  var sending = false;

  function input(name) {
    return form.elements[name];
  }

  function errorSlot(name) {
    return document.getElementById("error-" + name);
  }

  function setFieldError(name, messages) {
    var text = messages && messages.length ? messages.join(" ") : "";
    errorSlot(name).textContent = text;
    if (text) {
      input(name).setAttribute("aria-invalid", "true");
    } else {
      input(name).removeAttribute("aria-invalid");
    }
  }

  function setAlert(text) {
    alertBox.textContent = text || "";
    alertBox.hidden = !text;
  }

  function clearErrors() {
    FIELDS.forEach(function (name) {
      setFieldError(name, null);
    });
    setAlert("");
  }

  function setSending(value) {
    sending = value;
    submitButton.disabled = value;
    submitButton.textContent = value ? SENDING_LABEL : SUBMIT_LABEL;
    form.setAttribute("aria-busy", value ? "true" : "false");
  }

  function body() {
    var data = {
      course: form.dataset.course,
      name: input("name").value,
      email: input("email").value,
      address: input("address").value,
      consented: input("consented").checked,
    };
    // 날짜를 고르지 않았으면 항목을 빼고 보낸다. 서버가 "필수 항목"으로 답한다.
    if (input("contact_date").value) data.contact_date = input("contact_date").value;
    return data;
  }

  function showErrors(result) {
    var errors = window.api.fieldErrors(result.data);
    var firstInvalid = null;
    var outside = [];

    Object.keys(errors).forEach(function (name) {
      if (FIELDS.indexOf(name) === -1) {
        // 입력란이 없는 이름(course, non_field_errors)은 폼 위에 보여 준다.
        outside = outside.concat(errors[name]);
        return;
      }
      setFieldError(name, errors[name]);
    });
    FIELDS.forEach(function (name) {
      if (!firstInvalid && errors[name]) firstInvalid = input(name);
    });

    if (outside.length) {
      setAlert(outside.join(" "));
    } else if (!firstInvalid) {
      setAlert(window.api.message(result.data, result.status));
    }

    if (firstInvalid) {
      firstInvalid.focus();
    } else {
      alertBox.focus();
    }
  }

  function koreanDate(value) {
    var parts = String(value).split("-");
    if (parts.length !== 3) return String(value);
    return parts[0] + "년 " + Number(parts[1]) + "월 " + Number(parts[2]) + "일";
  }

  function element(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text) node.textContent = text;
    return node;
  }

  function showDone(data) {
    var date = koreanDate(data.contact_date);
    var done = element("div", "application-done");
    done.setAttribute("role", "status");

    var title = element("h2", "apply-card__title", "신청이 접수되었습니다");
    title.id = "apply-title";
    title.tabIndex = -1;

    var summary = element("dl", "application-done__summary");
    [
      ["교육", form.dataset.courseTitle],
      ["연락 가능 날짜", date],
    ].forEach(function (row) {
      var group = element("div");
      group.appendChild(element("dt", "", row[0]));
      group.appendChild(element("dd", "", row[1]));
      summary.appendChild(group);
    });

    done.appendChild(title);
    done.appendChild(summary);
    done.appendChild(
      element("p", "application-done__next", date + "에 적어 주신 이메일로 교육 안내를 보내 드립니다.")
    );

    container.replaceChildren(done);
    title.focus();
  }

  // 고친 입력란의 오류는 바로 지운다.
  FIELDS.forEach(function (name) {
    var eventName = name === "consented" ? "change" : "input";
    input(name).addEventListener(eventName, function () {
      setFieldError(name, null);
    });
  });

  form.addEventListener("submit", async function (event) {
    event.preventDefault();
    if (sending) return;

    clearErrors();
    setSending(true);
    var result = await window.api.request("POST", URL, body());
    setSending(false);

    if (result.ok && result.data) {
      showDone(result.data);
    } else {
      showErrors(result);
    }
  });
})();
