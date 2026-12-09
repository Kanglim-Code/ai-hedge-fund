import os
from types import SimpleNamespace

import pytest
from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel

from src.llm.copilot_cli import CopilotCLIChatModel
from src.llm.models import ModelProvider, find_model_by_name, get_model, get_models_list
from src.utils.llm import call_llm


class Decision(BaseModel):
    signal: str
    confidence: int
    reasoning: str


def test_copilot_provider_is_listed_and_constructed(monkeypatch):
    monkeypatch.setattr('src.llm.copilot_cli.shutil.which', lambda _: 'copilot.cmd')
    models = get_models_list()
    assert {'display_name': 'GitHub Copilot CLI', 'model_name': 'copilot-cli', 'provider': 'GitHub Copilot CLI'} in models
    assert find_model_by_name('copilot-cli').provider == ModelProvider.COPILOT_CLI
    assert isinstance(get_model('copilot-cli', ModelProvider.COPILOT_CLI), CopilotCLIChatModel)


def test_copilot_cli_model_invokes_without_tools(monkeypatch):
    completed = SimpleNamespace(returncode=0, stdout='{"signal":"neutral","confidence":72,"reasoning":"test"}\n', stderr='')
    captured = {}

    def fake_run(args, **kwargs):
        captured['args'] = args
        captured['kwargs'] = kwargs
        return completed

    monkeypatch.setattr('src.llm.copilot_cli.shutil.which', lambda _: 'copilot.cmd')
    monkeypatch.setattr('src.llm.copilot_cli.subprocess.run', fake_run)
    model = CopilotCLIChatModel(model='copilot-cli', timeout_seconds=30)
    response = model.invoke([SystemMessage(content='Return JSON.'), HumanMessage(content='Analyze.')])

    assert response.content.startswith('{')
    assert '--available-tools=' in captured['args']
    assert '--disable-builtin-mcps' in captured['args']
    assert captured['kwargs']['timeout'] == 30


def test_call_llm_parses_copilot_json(monkeypatch):
    monkeypatch.setattr('src.utils.llm.get_model_info', lambda *_: find_model_by_name('copilot-cli'))
    monkeypatch.setattr('src.utils.llm.get_model', lambda *_args, **_kwargs: SimpleNamespace(
        invoke=lambda _prompt: SimpleNamespace(content='```json\n{"signal":"bullish","confidence":81,"reasoning":"momentum"}\n```')
    ))
    state = {'metadata': {'model_name': 'copilot-cli', 'model_provider': 'GitHub Copilot CLI'}}
    result = call_llm('Analyze', Decision, state=state, max_retries=1)
    assert result == Decision(signal='bullish', confidence=81, reasoning='momentum')
