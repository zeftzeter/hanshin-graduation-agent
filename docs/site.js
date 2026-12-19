"use strict";
const modes = {
  offline: {command: ".\\run.ps1 -Mode cases -Case B -Offline -Evidence", description: "규칙 기반 안내로 로컬 MCP·검색·그래프를 연결합니다. 실제 AI 감정 판단 시연과 구분합니다."},
  final: {command: ".\\run.ps1 -Mode final -Case B", description: "실제 AI로 중립·불안·분노 질문을 비교하고, 실행용 사본의 비교과 점수를 변경해 다시 조회합니다."},
  conversation: {command: ".\\run.ps1 -Mode conversation", description: "B의 지속 항의·담당자 요청과 D의 항의·이해·감사 대화를 실행합니다. 각 초안을 직접 검토합니다."}
};
const command = document.getElementById("run-command");
const description = document.getElementById("mode-description");
const copy = document.getElementById("copy-command");
const status = document.getElementById("copy-status");
document.querySelectorAll("[data-mode]").forEach(button => {
  button.addEventListener("click", () => {
    const selected = modes[button.dataset.mode];
    document.querySelectorAll("[data-mode]").forEach(item => {
      const active = item === button;
      item.classList.toggle("selected", active);
      item.setAttribute("aria-pressed", String(active));
    });
    command.textContent = selected.command;
    description.textContent = selected.description;
    copy.textContent = "복사";
    status.textContent = "";
  });
});
copy.addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText(command.textContent);
    copy.textContent = "완료";
    status.textContent = "실행 명령어를 복사했습니다.";
  } catch {
    copy.textContent = "직접 선택";
    status.textContent = "자동 복사가 불가능합니다. 표시된 명령어를 직접 선택해 복사해 주세요.";
  }
});
