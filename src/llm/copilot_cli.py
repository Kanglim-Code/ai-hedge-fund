"""LangChain-compatible local adapter for GitHub Copilot CLI."""

from __future__ import annotations

import shutil
import subprocess

from pathlib import Path
from typing import Any, List, Optional

from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from pydantic import Field


class CopilotCLIChatModel(BaseChatModel):
    """Invoke the authenticated Copilot CLI without enabling tools or file access."""

    model: str = "copilot-cli"
    timeout_seconds: int = Field(default=180, ge=10, le=600)

    @property
    def _llm_type(self) -> str:
        return "github-copilot-cli"

    @property
    def _identifying_params(self) -> dict[str, Any]:
        return {"model": self.model, "timeout_seconds": self.timeout_seconds}

    def _generate(
        self,
        messages: List[BaseMessage],
        stop: Optional[List[str]] = None,
        run_manager: Optional[CallbackManagerForLLMRun] = None,
        **kwargs: Any,
    ) -> ChatResult:
        executable = shutil.which("copilot") or shutil.which("copilot.cmd")
        if not executable:
            raise RuntimeError("GitHub Copilot CLI가 설치되지 않았습니다. npm install -g @github/copilot 을 실행하세요.")

        prompt = "\n\n".join(
            f"[{message.type.upper()}]\n{message.content}" for message in messages
        )
        if stop:
            prompt += "\n\nDo not emit any of these stop sequences: " + ", ".join(stop)

        command = [executable]
        if executable.lower().endswith((".cmd", ".bat")):
            loader = Path(executable).parent / "node_modules" / "@github" / "copilot" / "npm-loader.js"
            node = shutil.which("node")
            if node and loader.exists():
                command = [node, str(loader)]
        if len(prompt) > 24000:
            raise RuntimeError("Copilot CLI 프롬프트가 Windows 명령행 제한을 초과합니다.")
        args = command + ["-p", prompt] + [
            "--available-tools=",
            "--disable-builtin-mcps",
            "--no-custom-instructions",
            "--no-color",
            "--silent",
            "--output-format", "text",
            "--no-auto-update",
        ]
        completed = subprocess.run(
            args,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=self.timeout_seconds,
            check=False,
            shell=False,
        )
        if completed.returncode != 0:
            detail = (completed.stderr or completed.stdout or "unknown CLI error").strip()
            raise RuntimeError(f"GitHub Copilot CLI 실행 실패: {detail[-500:]}")
        content = completed.stdout.strip()
        if not content:
            raise RuntimeError("GitHub Copilot CLI가 빈 응답을 반환했습니다.")
        return ChatResult(generations=[ChatGeneration(message=AIMessage(content=content))])
