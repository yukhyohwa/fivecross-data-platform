"""Regression: application entry points never construct the legacy engine."""
import asyncio
import importlib
import sys
from unittest.mock import Mock

import pandas as pd
import pytest

from backend import deps
from backend.services import games, schema, agent_tools
from analysis.db import run_raw_sql


@pytest.fixture
def no_legacy(monkeypatch):
    monkeypatch.setattr(deps.config, 'build_engine', Mock(side_effect=AssertionError('legacy engine touched')))
    monkeypatch.setattr(deps, '_engine', None)
    fetch = Mock(return_value=pd.DataFrame({'ok': [1]}))
    monkeypatch.setattr('integrations.fivecross_client.fetch', fetch)
    return fetch


def test_get_engine_is_non_null_and_requires_explicit_project(no_legacy):
    engine = deps.get_engine()
    assert engine is not None
    with pytest.raises(ValueError, match='project_key'):
        run_raw_sql(engine, 'SELECT 1')
    assert run_raw_sql(engine, 'SELECT 1', project_key='jump_assemble_tw').iloc[0, 0] == 1
    no_legacy.assert_called_once_with('SELECT 1', engine='ta', region='global')


def test_sentinel_project_identification_is_registry_only(no_legacy):
    from backend.services.agent_deep import resolve_cross_game
    game, _, denied = resolve_cross_game(None, [{'role': 'user', 'content': 'jump 台湾 最近3月收入'}], {}, family_grace=True)
    assert not denied
    assert game['key'] == 'jump_assemble_tw'
    assert games.project_key_for_db(game['db']) == game['key']
    assert game['db'] in schema.list_databases(deps.get_engine())
    no_legacy.assert_not_called()


def test_agent_mcp_and_sql_entry_points(no_legacy):
    from backend.ide_app.services.mcp import tools_game
    from backend.routers.sql_admin import SqlRun, run_sql
    game = games.resolve('jump_assemble_tw')
    result = agent_tools.query_database({'engine': deps.get_engine(), 'game': game, 'user': {}}, 'SELECT 1')
    assert result
    assert not asyncio.run(tools_game.query_database(game=game['key'], sql='SELECT 1')).get('isError')
    assert run_sql(SqlRun(sql='SELECT 1'), user={}, game=game)['ok']
    assert no_legacy.call_count == 3
    assert all(c.kwargs == {'engine': 'ta', 'region': 'global'} for c in no_legacy.call_args_list)


def test_local_backup_stays_off_cloud(no_legacy):
    with pytest.raises(RuntimeError, match='本地备份'):
        run_raw_sql(deps.get_engine(), 'SELECT 1', project_key='saint_seiya_tw_backup')
    no_legacy.assert_not_called()


def test_client_root_cannot_be_overridden(monkeypatch):
    from integrations import fivecross_client as client
    monkeypatch.setenv('FIVECROSS_DATA_CLIENT_ROOT', 'Z:/external-client')
    importlib.reload(client)
    assert client.CLIENT_ROOT == client.PLATFORM_ROOT / 'vendor' / 'fivecross_data_client'
    assert client._python() == sys.executable


def test_real_schema_uses_selected_physical_source(no_legacy):
    no_legacy.return_value = pd.DataFrame({'column_name': ['payload'], 'data_type': ['row']})
    cols = schema.list_columns(deps.get_engine(), 'pf_jump_assemble_tw', 'ta.v_event_23')
    assert cols == [{'name': 'payload', 'type': 'row', 'comment': ''}]
    assert "table_schema = 'ta'" in no_legacy.call_args.args[0]
    assert "table_name = 'v_event_23'" in no_legacy.call_args.args[0]
    assert no_legacy.call_args.kwargs == {'engine': 'ta', 'region': 'global'}


def test_wrong_region_and_local_backup_cannot_bypass_router(no_legacy):
    with pytest.raises(ValueError, match='不一致'):
        run_raw_sql(deps.get_engine(), 'SELECT * FROM ta.v_event_4', project_key='jump_assemble_tw')
    with pytest.raises(RuntimeError, match='本地备份'):
        run_raw_sql(Mock(), 'SELECT 1', project_key='saint_seiya_tw_backup')
    no_legacy.assert_not_called()


def test_export_descriptor_is_read_and_stale_or_missing_is_rejected(tmp_path, monkeypatch):
    import time
    from integrations import fivecross_client_bridge as bridge
    monkeypatch.setattr(bridge, 'CLIENT_ROOT', tmp_path)
    output = tmp_path / 'data' / 'output'
    output.mkdir(parents=True)
    path = output / 'probe.csv'
    path.write_text('routing_probe\n1\n', encoding='utf-8')
    result = [{'type': 'file', 'file_path': str(path)}]
    assert bridge.materialize_result(result, time.time()).to_dict('records') == [{'routing_probe': 1}]
    with pytest.raises(RuntimeError, match='stale'):
        bridge.materialize_result(result, time.time() + 10)
    with pytest.raises(RuntimeError, match='no verified'):
        bridge.materialize_result([], time.time())


def test_sentinel_http_and_agent_stream_never_build_legacy(no_legacy, monkeypatch):
    import json
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from backend.routers import chat, agent
    monkeypatch.setattr(chat, 'ensure_llm_ready', lambda *a, **k: None)
    monkeypatch.setattr(chat, 'resolve_model_for_task', lambda *a, **k: 'mock-model')
    monkeypatch.setattr(chat.conversation, 'decide', lambda *a, **k: {'intent': 'query'})
    monkeypatch.setattr(agent._llm_svc, 'ensure_llm_ready', lambda *a, **k: None)
    def agent_run(ctx, messages, **kwargs):
        assert ctx['game']['key'] == 'jump_assemble_tw'
        agent_tools.query_database(ctx, 'SELECT 1')
        yield {'type': 'final', 'success': True}
    monkeypatch.setattr(agent.agent_deep, 'run_agent_stream', agent_run)
    app = FastAPI()
    app.include_router(chat.router)
    app.include_router(agent.router)
    app.dependency_overrides[deps.get_current_user] = lambda: {}
    client = TestClient(app)
    response = client.post('/api/agent/chat/stream', headers={'X-Game': '__any__'}, json={'message': 'jump 台湾 最近3月收入'})
    assert response.status_code == 200
    events = [json.loads(x[6:]) for x in response.text.splitlines() if x.startswith('data: ')]
    assert any(e.get('primary') == 'jump_assemble_tw' for e in events)
    assert events[-1]['success'] is True
    # Exercise the chat binding seam without replacing the actual router handle.
    bound = chat._sentinel_bind('jump 台湾 最近3月收入', chat.ChatRequest(message='jump 台湾 最近3月收入'), deps.get_engine(), {})
    assert bound[0] == 'run' and bound[2]['key'] == 'jump_assemble_tw'
