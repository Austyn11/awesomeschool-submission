// 내보내기 조각의 동작. Sheets 내보내기는 API를 한 번 부르고 그 응답으로 결과를 보여 준다.
// 내보내기는 요청 안에서 끝나므로 상태를 주기적으로 조회하지 않는다.
(function () {
  "use strict";

  function setStatus(element, tone, text) {
    element.textContent = text;
    if (tone) {
      element.setAttribute("data-tone", tone);
    } else {
      element.removeAttribute("data-tone");
    }
  }

  // 완료: 행 수와 시트로 가는 링크. 값은 글자로만 넣는다.
  function showSuccess(element, job) {
    setStatus(element, "success", job.row_count + "행을 내보냈습니다. ");
    if (typeof job.result_url === "string" && job.result_url.indexOf("https://") === 0) {
      var link = document.createElement("a");
      link.href = job.result_url;
      link.target = "_blank";
      link.rel = "noopener";
      link.textContent = "시트 열기";
      element.appendChild(link);
    }
  }

  function syncPeriods(form) {
    var from = form.elements.contact_date_from.value;
    form.querySelectorAll("[data-period-start]").forEach(function (button) {
      var pressed = button.getAttribute("data-period-start") === from;
      button.setAttribute("aria-pressed", pressed ? "true" : "false");
    });
  }

  function setUp(form) {
    if (form.getAttribute("data-export-ready")) return;
    form.setAttribute("data-export-ready", "true");

    var submit = form.querySelector("[data-export-submit]");
    var status = form.querySelector("[data-export-status]");
    // 설정이 없으면 서버가 버튼을 꺼서 그린다. 그 상태는 바꾸지 않는다.
    var available = !submit.disabled;

    // 기간 버튼은 시작 날짜를 채우는 지름길이다. 따로 보내는 값이 아니다.
    form.querySelectorAll("[data-period-start]").forEach(function (button) {
      button.addEventListener("click", function () {
        form.elements.contact_date_from.value = button.getAttribute("data-period-start");
        syncPeriods(form);
      });
    });
    form.elements.contact_date_from.addEventListener("change", function () {
      syncPeriods(form);
    });

    form.addEventListener("submit", async function (event) {
      event.preventDefault();
      if (!available || submit.disabled) return;

      submit.disabled = true;
      setStatus(status, null, "내보내는 중입니다. 잠시 기다려 주세요.");

      // 무슨 일이 있어도 버튼을 다시 켠다. 켜지지 않으면 새로 고치기 전에는 다시 시도할 수 없다.
      try {
        var result = await window.api.request("POST", form.getAttribute("data-url"), {
          course: form.elements.course.value,
          status: form.elements.status.value,
          contact_date_from: form.elements.contact_date_from.value,
          contact_date_to: form.elements.contact_date_to.value,
        });

        if (result.ok && result.data && result.data.status === "succeeded") {
          showSuccess(status, result.data);
        } else {
          // 쓰기에 실패하면 응답은 201이고 기록의 상태가 실패다. 할 일을 알려 주는 message가 온다.
          // 그 밖은 400(조건, 행 수 초과), 409(진행 중, 설정 없음), 연결 실패다.
          // 응답을 받지 못했거나(연결 끊김) 서버가 처리 도중 끊겼으면(5xx) 결과를 알 수 없다.
          // 내보내기가 끝났을 수도 있으므로 시트를 확인하게 한다.
          var unknown = !result.status || result.status >= 500;
          setStatus(
            status,
            "error",
            unknown
              ? "결과를 확인하지 못했습니다. 시트를 확인한 뒤 다시 시도해 주세요."
              : window.api.message(result.data, result.status)
          );
        }
      } catch (error) {
        // 결과를 알 수 없다. 내보내기가 끝났을 수도 있으므로 시트를 확인하게 한다.
        setStatus(
          status,
          "error",
          "결과를 확인하지 못했습니다. 시트를 확인한 뒤 다시 시도해 주세요."
        );
      } finally {
        submit.disabled = false;
      }
    });
  }

  document.querySelectorAll("[data-export-form]").forEach(setUp);
})();
