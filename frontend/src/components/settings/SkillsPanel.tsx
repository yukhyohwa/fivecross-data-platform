import {useEffect, useRef, useState} from 'react';
import {api} from '../../services/api';
import Icon from '../layout/Icon';

type Skill = {id: string; path: string};
type Library = {items: Skill[]; selected: string[]};

function messageOf(error: unknown) {
  return error instanceof Error ? error.message : '操作失败';
}

export default function SkillsPanel() {
  const [library, setLibrary] = useState<Library | null>(null);
  const [preview, setPreview] = useState<(Skill & {text: string}) | null>(null);
  const [name, setName] = useState('');
  const [file, setFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState('');
  const [error, setError] = useState('');
  const fileInput = useRef<HTMLInputElement>(null);

  useEffect(() => {
    api.get('skills').then(setLibrary).catch(error => setError(messageOf(error)));
  }, []);

  async function update(action: string, request: () => Promise<Library>) {
    setBusy(true);
    setStatus('');
    setError('');
    try {
      setLibrary(await request());
      setStatus(action);
      return true;
    } catch (error) {
      setError(messageOf(error));
      return false;
    } finally {
      setBusy(false);
    }
  }

  async function showSkill(id: string) {
    setBusy(true);
    setError('');
    try {
      setPreview(await api.get(`skills/${encodeURIComponent(id)}`));
    } catch (error) {
      setError(messageOf(error));
    } finally {
      setBusy(false);
    }
  }

  async function importSkill() {
    if (!file) return;
    const imported = await update('已导入 Skill', async () => {
      if (file.size > 32 * 1024) throw new Error('SKILL.md 最大为 32 KiB');
      const text = new TextDecoder('utf-8', {fatal: true}).decode(await file.arrayBuffer());
      return api.post('skills/import', {id: name.trim(), text});
    });
    if (imported) {
      setName('');
      setFile(null);
      if (fileInput.current) fileInput.current.value = '';
    }
  }

  const selected = library?.selected ?? [];
  const missing = selected.filter(id => !library?.items.some(item => item.id === id));

  async function toggleSkill(id: string, checked: boolean) {
    if (!library) return;
    const next = checked ? [...selected, id] : selected.filter(item => item !== id);
    setLibrary({...library, selected: next});
    const saved = await update('已保存启用状态', () => api.post('skills', {selected: next}));
    if (!saved) setLibrary(library);
  }

  return <section className="panel settings-card skills-card" aria-label="项目 Skills">
    <div className="section-title">
      <h2><Icon name="assets"/>项目 Skills</h2>
      <button disabled={busy} onClick={() => update('已刷新 Skills', () => api.get('skills'))}>刷新 Skills</button>
    </div>
    <p className="muted">启用的 SKILL.md 会随问数发送给当前配置的 AI 模型。可先查看正文，再启用。</p>
    {library && <div className="skill-list">
      {library.items.map(item => <div className="skill-row" key={item.id}>
        <label>
          <input type="checkbox" checked={selected.includes(item.id)} disabled={busy}
            onChange={event => toggleSkill(item.id, event.target.checked)}/>
          <span><strong>{item.id}</strong><small>{item.path}</small></span>
        </label>
        <button aria-label={`查看 ${item.id}`} disabled={busy} onClick={() => showSkill(item.id)}>查看</button>
      </div>)}
      {!library.items.length && <p className="muted">在 .agents/skills 下放入 Skill 目录，或导入一个 SKILL.md。</p>}
    </div>}
    {missing.length > 0 && <div className="toolbar">
      <span className="muted">文件已移除的 Skills：{missing.join('、')}</span>
      <button disabled={busy} onClick={() => update('已移除失效选择', () => api.post('skills', {selected: selected.filter(id => !missing.includes(id))}))}>移除失效选择</button>
    </div>}
    {preview && <div className="skill-preview">
      <div className="section-title"><strong>{preview.id}</strong><button onClick={() => setPreview(null)}>关闭预览</button></div>
      <pre tabIndex={0} aria-label="Skill 正文">{preview.text}</pre>
    </div>}
    <details className="skill-import">
      <summary>导入 SKILL.md</summary>
      <form onSubmit={event => {event.preventDefault(); importSkill()}}>
        <label>Skill 目录名<input placeholder="例如 revenue-check" autoComplete="off" maxLength={64}
          pattern="[a-z0-9]+(?:-[a-z0-9]+)*" value={name} disabled={busy} onChange={event => setName(event.target.value)} required/></label>
        <label>SKILL.md 文件<input ref={fileInput} type="file" accept=".md,text/markdown" disabled={busy}
          onChange={event => setFile(event.target.files?.[0] ?? null)} required/></label>
        <button className="primary" type="submit" disabled={busy || !file || !name.trim()}>导入文件</button>
      </form>
    </details>
    {status && <p role="status" className="settings-message">{status}</p>}
    {error && <p role="alert">{error}</p>}
  </section>;
}
