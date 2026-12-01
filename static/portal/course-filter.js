// 교육 목록의 보기 고르기. 고르는 즉시 같은 주소를 조건을 붙여 다시 연다.
// 스크립트가 없을 때를 위한 "보기" 버튼은 여기서 숨긴다.
(function () {
  "use strict";

  var form = document.querySelector("[data-course-filter]");
  if (!form) return;

  var submit = form.querySelector("[data-course-filter-submit]");
  if (submit) submit.hidden = true;

  form.elements.show.addEventListener("change", function () {
    form.submit();
  });
})();
